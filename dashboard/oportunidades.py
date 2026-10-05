# -*- coding: utf-8 -*-
# ================================================================
# OPORTUNIDADES.PY — el monitor, con marcador de aciertos
#
# Revisa los 5 instrumentos y genera alertas:
#   - precio pegado a un nodo de volumen fuerte (a favor o en contra)
#   - squeeze liberado con momentum a favor
#   - flujo de compradores o vendedores extremo
#   - precio en el extremo del rango de 24 horas
#   - ruptura del rango de 3 horas con la tendencia a favor
#   - dato macro de alto impacto a menos de 30 minutos
#   - spread anormalmente ancho
#
# Cada alerta se marca como VALIDADA si cumple lo unico que supero los
# backtests: nodo de volumen + direccion del dia (D1 y H1 de acuerdo).
#
# Todas se guardan en informes/alertas.csv y, pasado un rato, el propio
# monitor comprueba si el precio se movio a favor. Asi sabes que tipo de
# alerta funciona de verdad, con tus datos.
# ================================================================

import os
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

import MetaTrader5 as mt5

import analisis as A

MIN_SPREADS_OBJETIVO = 2.0   # objetivo minimo, en multiplos del spread (validado en 12 meses)
import niveles as NV

CARPETA = os.environ.get('DIVERSIFICA_INFORMES', 'C:/diversifica/informes')
ARCHIVO = os.path.join(CARPETA, 'alertas.csv')
MINUTOS_REVISION = (15, 60)
# El horizonte que importa es 15 MINUTOS: en 12 meses, la banda de Bollinger da +0.0332 ATR
# a 15 min y -0.0647 a 4 horas; el RSI extremo, +0.0155 a 15 min y -0.0325 a 1 hora.
# La misma alerta cambia de signo segun cuando se mire.
HORIZONTE_PRINCIPAL = 15


def _atr(d, n=14):
    return A.true_range(d).rolling(n).mean()


def nota_v2(a, hora_uk):
    """Nota 0-100 con lo que SI diferencio resultados en el backtest de alertas:
    direccion del dia, coste del spread, relacion ganancia/riesgo, fuerza del nodo y franja horaria."""
    n = 50.0
    if a.get('direccion') and a.get('direccion') == a.get('plan'):
        n += 15                                              # la pieza mas solida
    sp = a.get('spread_pct_objetivo')
    if sp is not None and np.isfinite(sp):
        n -= min(25.0, float(sp))                            # el coste fue lo que mas pesó
    fz = a.get('fuerza')
    if fz is not None and np.isfinite(fz):
        n += (min(float(fz), 100) - 50) / 50 * 10
    rr = a.get('rr')
    if rr is not None and np.isfinite(rr):
        n += max(-15.0, min(15.0, (float(rr) - 1) * 10))
    if 13 <= hora_uk < 19: n += 5                            # mejor franja del backtest
    elif 19 <= hora_uk < 22: n -= 10                         # la peor
    if (a.get('n_confluencias') or 0) >= 3: n += 5
    if (a.get('toques_hoy') or 0) >= 4: n -= 5
    return int(max(0, min(100, round(n))))


def plan_operacion(sim, an, direccion, entrada, atr5, equity, riesgo=0.01, margen_min=10.0, limitada=True):
    """Entrada, stop, objetivo, lotes al 1%, ganancia, perdida, coste del spread y obstaculos.

    Dos reglas que salen del backtest de 12 meses:
      - el objetivo nunca baja de 2 spreads (por debajo, el coste se come la ventaja)
      - la entrada es SIEMPRE limitada: +0.70 USD por operacion frente a -1.05 a mercado
    """
    if atr5 is None or not np.isfinite(entrada) or equity <= 0:
        return {}
    compra = direccion == 'COMPRA'
    spread = an['tick']['spread']
    with A.LOCK:
        inf = mt5.symbol_info(sim)
        m_lote = mt5.order_calc_margin(mt5.ORDER_TYPE_BUY if compra else mt5.ORDER_TYPE_SELL, sim, 1.0, entrada) or 0
    vp = (inf.trade_tick_value / inf.trade_tick_size) if (inf and inf.trade_tick_size) else 1.0
    dist = 1.5 * atr5 + spread
    stop = entrada - dist if compra else entrada + dist
    # objetivo: el siguiente nodo contrario; si queda muy cerca, 1:1
    objetivo, tipo_obj = None, '1:1'
    cand = []
    for pf in (an.get('perfil_m5'), an.get('perfil_m15')):
        if pf is None or len(pf) == 0: continue
        v = pf[(pf['fuerza'] >= 50) & ((pf['neto'] < 0) if compra else (pf['neto'] > 0))]
        v = v[v['nivel'] > entrada + 0.2 * atr5] if compra else v[v['nivel'] < entrada - 0.2 * atr5]
        if len(v): cand.append(float(v['nivel'].min() if compra else v['nivel'].max()))
    if cand:
        obj = min(cand) if compra else max(cand)
        if abs(obj - entrada) >= 0.8 * dist:
            objetivo, tipo_obj = obj, 'nodo contrario'
    if objetivo is None:
        objetivo = entrada + dist if compra else entrada - dist
    # OBJETIVO MINIMO DE 2 SPREADS: por debajo de eso el coste se lo come todo.
    # (rejilla de 12 meses: -2.25 USD por operacion con 0.5 spreads frente a -1.05 con 3)
    minimo = MIN_SPREADS_OBJETIVO * spread
    if abs(objetivo - entrada) < minimo:
        objetivo = entrada + minimo if compra else entrada - minimo
        tipo_obj = 'minimo de ' + str(MIN_SPREADS_OBJETIVO) + ' spreads'
    lotes = equity * riesgo / (dist * vp)
    if m_lote:
        lotes = min(lotes, (equity / margen_min) / m_lote)          # margen minimo del 1000%
    paso = inf.volume_step if inf else 0.01
    lotes = np.floor(lotes / paso + 1e-9) * paso
    if inf and lotes < inf.volume_min - 1e-9:
        lotes = 0.0
    recorrido = abs(objetivo - entrada)
    ganancia = recorrido * vp * lotes
    perdida = dist * vp * lotes
    obst = []
    for pf in (an.get('perfil_m5'),):
        if pf is None or len(pf) == 0: continue
        v = pf[(pf['fuerza'] >= 50) & ((pf['neto'] < 0) if compra else (pf['neto'] > 0))]
        v = v[(v['nivel'] > entrada) & (v['nivel'] < objetivo)] if compra else v[(v['nivel'] < entrada) & (v['nivel'] > objetivo)]
        obst = [round(float(x), an['dec']) for x in v['nivel']]
    return dict(entrada=round(entrada, an['dec']), stop=round(stop, an['dec']), objetivo=round(objetivo, an['dec']),
                tipo_entrada='orden limitada' if limitada else 'a mercado', validez_horas=3,
                distancia_entrada=round(entrada - an['precio'], an['dec']),
                tipo_objetivo=tipo_obj, lotes=round(float(lotes), 2), ganancia_usd=round(ganancia, 2),
                perdida_usd=round(perdida, 2), rr=round(ganancia / perdida, 2) if perdida > 0 else None,
                spread_pct_objetivo=round(spread / recorrido * 100, 1) if recorrido > 0 else None,
                obstaculos=', '.join(str(x) for x in obst) if obst else 'ninguno')


def escanear(agenda_proxima=None, equity=0.0, tasas=None):
    """Devuelve las alertas activas ahora mismo en los 5 instrumentos."""
    alertas = []
    ahora = datetime.now(A.UK).replace(tzinfo=None)
    for sim in A.INSTRUMENTOS:
        an = A.analisis_instrumento(sim)
        if an is None: continue
        p = an['precio']; dec = an['dec']; t = an['tendencia']
        m5 = A.velas(sim, 'M5', 60, cerradas=True)
        atr5 = float(_atr(m5).iloc[-1]) if len(m5) > 20 else None
        plan = 1 if t['d1'] == t['h1'] == 'ALCISTA' else (-1 if t['d1'] == t['h1'] == 'BAJISTA' else 0)

        def add(tipo, direccion, detalle, fuerza, validada=False, nivel=None, soporte=None):
            a = dict(hora=ahora, simbolo=sim, instrumento=an['nombre'], tipo=tipo,
                     direccion=direccion, detalle=detalle, fuerza=fuerza, precio=round(p, dec),
                     validada=validada, plan=('COMPRA' if plan == 1 else 'VENTA' if plan == -1 else '-'),
                     atr5=round(atr5, dec) if atr5 else None, nivel=nivel)
            if direccion in ('COMPRA', 'VENTA') and atr5:
                # siempre orden limitada: en el nodo si la alerta es de nodo, con un retroceso de 0.3 ATR si no
                if nivel is not None and tipo == 'Nodo de volumen':
                    entrada = nivel
                else:
                    entrada = p - 0.3 * atr5 if direccion == 'COMPRA' else p + 0.3 * atr5
                a.update(plan_operacion(sim, an, direccion, entrada, atr5, equity, limitada=True))
                if nivel is not None and tipo == 'Nodo de volumen':
                    try:
                        h = NV.historial_nivel(sim, nivel, soporte, atr5)
                        fuentes, nconf = NV.confluencia(sim, an, nivel, atr5)
                        th = NV.tasa_para(tasas, sim, fuerza, soporte)
                        a.update(toques_24h=h['toques_24h'], toques_hoy=h['toques_hoy'], rebotes=h['rebotes'],
                                 roturas=h['roturas'], confluencia=', '.join(fuentes), n_confluencias=nconf,
                                 rebote_historico_pct=th, nota=NV.nota(fuerza, nconf, h, th))
                    except Exception:
                        pass
                a['nota'] = nota_v2(a, ahora.hour + ahora.minute / 60)
            alertas.append(a)

        # 1. nodos de volumen
        if atr5:
            for zona, dirn, nombre in [(an['comprar'], 1, 'comprador'), (an['vender'], -1, 'vendedor')]:
                if len(zona) == 0: continue
                n = zona.iloc[0]
                dist = abs(p - n['nivel'])
                if dist <= 0.3 * atr5 and n['fuerza'] >= 50:
                    val = (dirn == plan)
                    add('Nodo de volumen', 'COMPRA' if dirn == 1 else 'VENTA',
                        'Precio pegado al nodo ' + nombre + ' de ' + str(round(n['nivel'], dec)) +
                        ' (fuerza ' + str(int(n['fuerza'])) + '%, neto ' + str(int(n['neto'])) + ')',
                        int(n['fuerza']), validada=val, nivel=float(n['nivel']), soporte=(dirn == 1))
        # 2. squeeze liberado
        s1, s5 = an['squeeze_m1'], an['squeeze_m5']
        if s5 and s5['punto'] == 'verde' and s5['barra'] in ('aqua', 'amarilla'):
            dirn = 1 if s5['barra'] == 'aqua' else -1
            add('Squeeze M5', 'COMPRA' if dirn == 1 else 'VENTA',
                'Sin compresion y momentum ' + ('subiendo' if dirn == 1 else 'bajando') + ' (' + s5['barra'] + ')', 60)
        if s1 and s1['punto'] == 'naranja':
            add('Compresion M1', '-', 'Squeeze M1 en naranja: puede venir un movimiento brusco', 50)
        # 3. flujo extremo
        fl = an['flujo']
        if fl:
            pc = fl[5]['pct_compra']
            if pc >= 62 or pc <= 38:
                # INVERTIDA: en 12 meses, seguir el flujo extremo acertaba el 48.8%; ir en contra
                # da +0.0243 ATR de resultado esperado y gana en los dos semestres (A +0.047, B +0.028).
                # Cuando todos compran a la vez, el movimiento suele estar hecho.
                add('Flujo agotado', 'VENTA' if pc >= 62 else 'COMPRA',
                    str(pc) + '% de ' + ('compradores' if pc >= 62 else 'vendedores') +
                    ' en 5 minutos (neto ' + str(fl[5]['neto']) + '): flujo extremo, suele agotarse',
                    int(abs(pc - 50) * 2))
        # 4. extremos del rango
        r = an['rangos']
        if len(r):
            fila = r[r['ventana'] == '24 horas']
            if len(fila):
                pos = float(fila['posicion_pct'].iloc[0])
                if pos >= 88 or pos <= 12:
                    add('Extremo del rango', 'VENTA' if pos >= 88 else 'COMPRA',
                        'Precio en el ' + str(pos) + '% del rango de 24 horas: no perseguirlo', 55)
        # 5. ruptura de 3 horas con tendencia
        h1 = A.velas(sim, 'H1', 10, cerradas=True)
        if len(h1) >= 5 and plan != 0:
            alto = float(h1['high'].iloc[-4:-1].max()); bajo = float(h1['low'].iloc[-4:-1].min())
            # INVERTIDA: seguir la ruptura acertaba el 47.3%, peor que el azar. En contra,
            # a 15 minutos acierta el 54.1% con +0.0274 ATR y gana en los dos semestres.
            # La mayoria de rupturas de 3 horas no tienen continuidad.
            if p > alto:
                add('Ruptura agotada', 'VENTA', 'Rompe el maximo de 3 horas (' + str(round(alto, dec)) +
                    ') sin continuidad: las rupturas suelen devolverse', 70)
            if p < bajo:
                add('Ruptura agotada', 'COMPRA', 'Rompe el minimo de 3 horas (' + str(round(bajo, dec)) +
                    ') sin continuidad: las rupturas suelen devolverse', 70)
        # 6. spread anormal
        sp = an['tick']['spread']
        if len(m5) > 20:
            sp_normal = float((m5['spread'] * A.mt5.symbol_info(sim).point).median()) if 'spread' in m5 else None
            if sp_normal and sp > 2 * sp_normal:
                add('Spread ancho', '-', 'Spread de ' + str(round(sp, dec)) + ', mas del doble de lo normal: no operar ahora', 80)
    # 7. evento macro proximo
    if agenda_proxima is not None and len(agenda_proxima):
        for _, e in agenda_proxima.iterrows():
            mins = (e['fecha'] - ahora).total_seconds() / 60
            if -15 <= mins <= 30:
                alertas.append(dict(hora=ahora, simbolo='-', instrumento='Macro', tipo='Dato de alto impacto',
                                    direccion='-', detalle=str(e['pais']) + ' ' + str(e['evento']) + ' (' + e['hora_uk'] + ')',
                                    fuerza=90, precio=None, validada=False, plan='-', atr5=None))
    d = pd.DataFrame(alertas)
    if len(d) == 0: return d
    if 'nota' not in d.columns: d['nota'] = np.nan
    # DOS ALERTAS DE ACUERDO: en el backtest, dos alertas coincidiendo multiplican por tres
    # el resultado esperado (Bollinger + flujo agotado: 53.5% y +0.0762 ATR, A +0.11 y B +0.06).
    d['coinciden'] = 0
    for sim_ in d['simbolo'].unique():
        if sim_ == '-': continue
        g = d[(d['simbolo'] == sim_) & (d['direccion'].isin(['COMPRA', 'VENTA']))]
        for dirn in ('COMPRA', 'VENTA'):
            n_ = int((g['direccion'] == dirn).sum())
            if n_ >= 2:
                d.loc[(d['simbolo'] == sim_) & (d['direccion'] == dirn), 'coinciden'] = n_
    d['orden'] = d['nota'].fillna(d['fuerza']) + d['coinciden'] * 8
    return d.sort_values(['validada', 'orden'], ascending=False).drop(columns=['orden']).reset_index(drop=True)


# ================================================================
# ARCHIVO Y MARCADOR DE ACIERTOS
# ================================================================
def archivar(alertas):
    if alertas is None or len(alertas) == 0: return
    os.makedirs(CARPETA, exist_ok=True)
    nuevas = alertas[alertas['direccion'].isin(['COMPRA', 'VENTA'])].copy()
    if len(nuevas) == 0: return
    nuevas['clave'] = (nuevas['hora'].dt.strftime('%Y-%m-%d %H:%M') + '|' + nuevas['simbolo'] + '|' +
                       nuevas['tipo'] + '|' + nuevas['direccion'])
    previo = pd.read_csv(ARCHIVO, parse_dates=['hora']) if os.path.exists(ARCHIVO) else pd.DataFrame()
    if len(previo):
        # una alerta del mismo tipo y direccion no se repite hasta pasados 30 minutos
        recientes = previo[previo['hora'] >= nuevas['hora'].max() - timedelta(minutes=30)]
        rec = set(recientes['simbolo'] + '|' + recientes['tipo'] + '|' + recientes['direccion']) if len(recientes) else set()
        nuevas = nuevas[~(nuevas['simbolo'] + '|' + nuevas['tipo'] + '|' + nuevas['direccion']).isin(rec)]
    if len(nuevas) == 0: return
    for m in MINUTOS_REVISION:
        nuevas['mov_' + str(m)] = np.nan
    todo = pd.concat([previo, nuevas.drop(columns=['clave'])], ignore_index=True)
    todo.to_csv(ARCHIVO, index=False)


def revisar():
    """Para cada alerta ya madura, mide cuanto se movio el precio a su favor (en ATR)."""
    if not os.path.exists(ARCHIVO): return
    d = pd.read_csv(ARCHIVO, parse_dates=['hora'])
    if len(d) == 0: return
    ahora = datetime.now(A.UK).replace(tzinfo=None)
    cambios = False
    for sim, g in d.groupby('simbolo'):
        if sim not in A.INSTRUMENTOS: continue
        velas = None
        for m in MINUTOS_REVISION:
            col = 'mov_' + str(m)
            if col not in d.columns: d[col] = np.nan
            pend = g[(g[col].isna()) & (g['hora'] <= ahora - timedelta(minutes=m + 1)) &
                     (g['hora'] >= ahora - timedelta(days=3))]
            if len(pend) == 0: continue
            if velas is None:
                velas = A.velas(sim, 'M1', 4400)
                if len(velas) == 0: break
                velas = velas.set_index(velas['uk'])
            for i, fila in pend.iterrows():
                obj = fila['hora'] + timedelta(minutes=m)
                ven = velas[velas.index <= obj]
                if len(ven) == 0 or pd.isna(fila['precio']) or not fila['atr5']: continue
                despues = float(ven['close'].iloc[-1])
                signo = 1 if fila['direccion'] == 'COMPRA' else -1
                d.loc[i, col] = round(signo * (despues - fila['precio']) / fila['atr5'], 2)
                cambios = True
    if cambios:
        d.to_csv(ARCHIVO, index=False)


def marcador(dias=30):
    """Que tipo de alerta acierta mas, con tus propios datos."""
    if not os.path.exists(ARCHIVO): return pd.DataFrame(), pd.DataFrame()
    d = pd.read_csv(ARCHIVO, parse_dates=['hora'])
    d = d[d['hora'] >= datetime.now(A.UK).replace(tzinfo=None) - timedelta(days=dias)]
    if len(d) == 0: return pd.DataFrame(), d

    def resumen(col_grupo):
        filas = []
        for k, g in d.groupby(col_grupo):
            fila = {col_grupo: k, 'alertas': len(g)}
            for m in MINUTOS_REVISION:
                c = 'mov_' + str(m)
                v = g[c].dropna() if c in g else pd.Series(dtype=float)
                fila['n_' + str(m) + 'min'] = len(v)
                fila['a_favor_' + str(m) + 'min_pct'] = round((v > 0).mean() * 100, 1) if len(v) else None
                fila['mov_medio_' + str(m) + 'min_atr'] = round(v.mean(), 2) if len(v) else None
            filas.append(fila)
        T_ = pd.DataFrame(filas)
        col15 = 'mov_medio_' + str(HORIZONTE_PRINCIPAL) + 'min_atr'
        return T_.sort_values(col15 if col15 in T_.columns else 'alertas', ascending=False)

    por_tipo = resumen('tipo')
    if 'coinciden' in d.columns:
        co = d[d['coinciden'] >= 2]
        if len(co):
            fila = {'tipo': 'DOS O MAS ALERTAS DE ACUERDO', 'alertas': len(co)}
            for m in MINUTOS_REVISION:
                c = 'mov_' + str(m); v = co[c].dropna() if c in co else pd.Series(dtype=float)
                fila['n_' + str(m) + 'min'] = len(v)
                fila['a_favor_' + str(m) + 'min_pct'] = round((v > 0).mean() * 100, 1) if len(v) else None
                fila['mov_medio_' + str(m) + 'min_atr'] = round(v.mean(), 2) if len(v) else None
            por_tipo = pd.concat([pd.DataFrame([fila]), por_tipo], ignore_index=True)
    val = d[d['validada'] == True]
    if len(val):
        fila = {'tipo': 'SOLO VALIDADAS (nodo + direccion del dia)', 'alertas': len(val)}
        for m in MINUTOS_REVISION:
            c = 'mov_' + str(m); v = val[c].dropna() if c in val else pd.Series(dtype=float)
            fila['n_' + str(m) + 'min'] = len(v)
            fila['a_favor_' + str(m) + 'min_pct'] = round((v > 0).mean() * 100, 1) if len(v) else None
            fila['mov_medio_' + str(m) + 'min_atr'] = round(v.mean(), 2) if len(v) else None
        por_tipo = pd.concat([pd.DataFrame([fila]), por_tipo], ignore_index=True)
    return por_tipo, d.sort_values('hora', ascending=False)
