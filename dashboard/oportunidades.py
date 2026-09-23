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

import analisis as A

CARPETA = os.environ.get('DIVERSIFICA_INFORMES', 'C:/diversifica/informes')
ARCHIVO = os.path.join(CARPETA, 'alertas.csv')
MINUTOS_REVISION = (15, 60)


def _atr(d, n=14):
    return A.true_range(d).rolling(n).mean()


def escanear(agenda_proxima=None):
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

        def add(tipo, direccion, detalle, fuerza, validada=False):
            alertas.append(dict(hora=ahora, simbolo=sim, instrumento=an['nombre'], tipo=tipo,
                                direccion=direccion, detalle=detalle, fuerza=fuerza, precio=round(p, dec),
                                validada=validada, plan=('COMPRA' if plan == 1 else 'VENTA' if plan == -1 else '-'),
                                atr5=round(atr5, dec) if atr5 else None))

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
                        int(n['fuerza']), validada=val)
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
                add('Flujo extremo', 'COMPRA' if pc >= 62 else 'VENTA',
                    str(pc) + '% de compradores en 5 minutos (neto ' + str(fl[5]['neto']) + ')', int(abs(pc - 50) * 2))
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
            if plan == 1 and p > alto:
                add('Ruptura 3h', 'COMPRA', 'Rompe el maximo de 3 horas (' + str(round(alto, dec)) + ') con la tendencia a favor', 70)
            if plan == -1 and p < bajo:
                add('Ruptura 3h', 'VENTA', 'Rompe el minimo de 3 horas (' + str(round(bajo, dec)) + ') con la tendencia a favor', 70)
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
    return d.sort_values(['validada', 'fuerza'], ascending=False).reset_index(drop=True) if len(d) else d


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
        return pd.DataFrame(filas).sort_values('alertas', ascending=False)

    por_tipo = resumen('tipo')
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
