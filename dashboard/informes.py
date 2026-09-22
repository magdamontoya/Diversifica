# -*- coding: utf-8 -*-
# ================================================================
# INFORMES.PY — recap de ayer, recap semanal y plan diario
#
# Dos capas:
#   1. DATOS (siempre, gratis): precios, cambios, rangos, correlaciones,
#      base historica y el plan cuantitativo, todo calculado desde MT5.
#   2. NOTICIAS Y ANALISTAS (opcional): un informe escrito por Claude con
#      busqueda web, con sus fuentes. Solo se genera cuando pulsas el boton
#      y se guarda para no volver a pagarlo el mismo dia.
#
# Para la capa 2 hace falta una clave de la API de Claude en claves.py:
#     ANTHROPIC_API_KEY = 'sk-ant-...'
#     ANTHROPIC_MODELO  = 'claude-sonnet-5'      (opcional)
# ================================================================

import os, sys, json
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import requests
import MetaTrader5 as mt5

import analisis as A

CARPETA = os.environ.get('DIVERSIFICA_INFORMES', 'C:/diversifica/informes')
CONTEXTO = {'USDX': 'Dolar (indice)'}          # se usa en correlaciones si el simbolo existe
MODELO_DEFECTO = 'claude-sonnet-5'
ESTRATEGIA = ('Rebote en nodo de volumen de 4 horas, en la direccion del dia (tendencia diaria y horaria de acuerdo), '
              'stop a 1.5 ATR de 5 minutos mas el spread, objetivo 1:1, riesgo del 1%.')


# ================================================================
# UTILIDADES
# ================================================================
def _config():
    clave = os.environ.get('ANTHROPIC_API_KEY'); modelo = os.environ.get('ANTHROPIC_MODELO')
    try:
        sys.path.insert(0, 'C:/diversifica')
        import claves
        clave = clave or getattr(claves, 'ANTHROPIC_API_KEY', None)
        modelo = modelo or getattr(claves, 'ANTHROPIC_MODELO', None)
    except Exception:
        pass
    return clave, modelo or MODELO_DEFECTO


def hay_clave():
    return bool(_config()[0])


def _atr(d, n=14):
    return A.true_range(d).rolling(n).mean()


def _simbolos(con_contexto=False):
    s = list(A.INSTRUMENTOS)
    if con_contexto:
        for k in CONTEXTO:
            with A.LOCK:
                ok = mt5.symbol_select(k, True) and mt5.symbol_info(k) is not None
            if ok: s.append(k)
    return s


def _nombre(sim):
    return A.INSTRUMENTOS[sim]['nombre'] if sim in A.INSTRUMENTOS else CONTEXTO.get(sim, sim)


# ================================================================
# CAPA 1 — DATOS
# ================================================================
def resumen_periodo(dias):
    """Cambio, rango y volatilidad de los ultimos `dias` dias cerrados (1 = ayer)."""
    filas = []
    for sim in _simbolos(True):
        d = A.velas(sim, 'D1', 40, cerradas=True)
        if len(d) < dias + 15: continue
        x = d.tail(dias); atr = float(_atr(d).iloc[-dias - 1])
        ap, ci = float(x['open'].iloc[0]), float(x['close'].iloc[-1])
        hi, lo = float(x['high'].max()), float(x['low'].min())
        filas.append(dict(instrumento=_nombre(sim), simbolo=sim,
                          desde=x.index[0].date(), hasta=x.index[-1].date(),
                          apertura=ap, cierre=ci, cambio_pct=round((ci / ap - 1) * 100, 2),
                          maximo=hi, minimo=lo, rango_pct=round((hi - lo) / ap * 100, 2),
                          rango_vs_normal=round((hi - lo) / (atr * (dias ** 0.5)), 2) if atr else None,
                          cierre_en_rango_pct=round((ci - lo) / (hi - lo) * 100, 0) if hi > lo else 50))
    return pd.DataFrame(filas)


def correlaciones(horas):
    """Correlacion de los rendimientos horarios de los instrumentos en las ultimas `horas` horas."""
    series = {}
    for sim in _simbolos(True):
        d = A.velas(sim, 'H1', horas + 1, cerradas=True)
        if len(d) > 10: series[_nombre(sim)] = d['close']
    if len(series) < 2: return pd.DataFrame()
    df = pd.DataFrame(series).sort_index()
    return df.pct_change().dropna(how='all').corr().round(2)


def base_historica(semanal=False):
    """Que hizo cada instrumento en el periodo SIGUIENTE a uno parecido al ultimo.
    No es una prediccion: es lo que paso historicamente en situaciones similares."""
    tf, n = ('W1', 160) if semanal else ('D1', 600)
    filas = []
    etiquetas = ['caida fuerte', 'caida', 'lateral', 'subida', 'subida fuerte']
    for sim in A.INSTRUMENTOS:
        d = A.velas(sim, tf, n, cerradas=True)
        if len(d) < 60: continue
        atr = _atr(d).shift(1)
        mov = (d['close'] - d['open']) / atr
        cat = pd.cut(mov, [-np.inf, -1, -0.3, 0.3, 1, np.inf], labels=etiquetas)
        sig_cambio = ((d['close'] / d['open'] - 1) * 100).shift(-1)
        sig_rango = ((d['high'] - d['low']) / d['open'] * 100).shift(-1)
        ult = cat.iloc[-1]
        m = (cat == ult) & sig_cambio.notna()
        if m.sum() < 5: continue
        filas.append(dict(instrumento=_nombre(sim), ultimo_periodo=str(ult), casos_parecidos=int(m.sum()),
                          siguiente_sube_pct=round((sig_cambio[m] > 0).mean() * 100, 0),
                          siguiente_cambio_medio_pct=round(sig_cambio[m].mean(), 2),
                          siguiente_rango_medio_pct=round(sig_rango[m].mean(), 2)))
    return pd.DataFrame(filas)


def rango_esperado(sim):
    """Rango habitual de hoy a partir de la apertura: mediana y percentil 80 del ultimo ano."""
    d = A.velas(sim, 'D1', 260, cerradas=True)
    h = A.velas(sim, 'D1', 1)
    if len(d) < 30 or len(h) == 0: return None
    arriba = d['high'] - d['open']; abajo = d['open'] - d['low']
    ap = float(h['open'].iloc[-1])
    return dict(apertura=ap, normal_max=ap + float(arriba.median()), normal_min=ap - float(abajo.median()),
                amplio_max=ap + float(arriba.quantile(0.8)), amplio_min=ap - float(abajo.quantile(0.8)),
                hoy_max=float(h['high'].iloc[-1]), hoy_min=float(h['low'].iloc[-1]))


def _fuerza_tendencia(sim):
    h1 = A.velas(sim, 'H1', 60, cerradas=True)
    if len(h1) < 25: return 0.0
    e = h1['close'].ewm(span=20, adjust=False).mean(); atr = float(_atr(h1).iloc[-1])
    return abs(float(h1['close'].iloc[-1]) - float(e.iloc[-1])) / atr if atr else 0.0


def plan_diario(equity, riesgo=0.01, margen_min_pct=1000.0, max_inst=2):
    """El plan del dia segun la estrategia validada: que instrumentos, en que direccion, donde entrar,
    stop, objetivo, tamano para el 1% de riesgo, rango esperado, razones y avisos."""
    candidatos = []
    for sim in A.INSTRUMENTOS:
        t = A.tendencia(sim)
        clara = t['d1'] == t['h1'] and t['d1'] in ('ALCISTA', 'BAJISTA')
        candidatos.append(dict(simbolo=sim, instrumento=_nombre(sim), d1=t['d1'], h1=t['h1'], clara=clara,
                               direccion=('COMPRA' if t['d1'] == 'ALCISTA' else 'VENTA') if clara else '-',
                               fuerza=round(_fuerza_tendencia(sim), 2) if clara else 0.0))
    tabla = pd.DataFrame(candidatos)
    elegidos = tabla[tabla['clara']].sort_values('fuerza', ascending=False).head(max_inst)['simbolo'].tolist()
    tabla['en_el_plan'] = tabla['simbolo'].isin(elegidos)
    fichas = []
    for sim in elegidos:
        an = A.analisis_instrumento(sim)
        if an is None: continue
        compra = tabla.loc[tabla['simbolo'] == sim, 'direccion'].iloc[0] == 'COMPRA'
        precio = an['precio']; spr = an['tick']['spread']
        m5 = A.velas(sim, 'M5', 40, cerradas=True)
        atr5 = float(_atr(m5).iloc[-1]) if len(m5) > 20 else None
        zona = an['comprar'] if compra else an['vender']
        zona24 = an['comprar_m15'] if compra else an['vender_m15']
        entrada = float(zona['nivel'].iloc[0]) if len(zona) else None
        ficha = dict(simbolo=sim, instrumento=_nombre(sim), direccion='COMPRA' if compra else 'VENTA', precio=precio,
                     dec=an['dec'], entrada=entrada, zona=zona, zona24=zona24, rango=rango_esperado(sim),
                     squeeze=an['squeeze_m1'], flujo=an['flujo'], rangos=an['rangos'], tendencia=an['tendencia'])
        if entrada is not None and atr5:
            dist = 1.5 * atr5 + spr
            ficha['stop'] = entrada - dist if compra else entrada + dist
            ficha['objetivo'] = entrada + dist if compra else entrada - dist
            with A.LOCK:
                inf = mt5.symbol_info(sim)
                m_lote = mt5.order_calc_margin(mt5.ORDER_TYPE_BUY if compra else mt5.ORDER_TYPE_SELL, sim, 1.0, entrada) or 0
            vp = inf.trade_tick_value / inf.trade_tick_size if inf and inf.trade_tick_size else 1.0
            lotes = equity * riesgo / (dist * vp)
            if m_lote: lotes = min(lotes, (equity * 100 / margen_min_pct) / m_lote)
            paso = inf.volume_step if inf else 0.01
            lotes = np.floor(lotes / paso + 1e-9) * paso
            ficha['lotes'] = round(float(lotes), 2) if inf and lotes >= inf.volume_min else 0.0
            ficha['riesgo_usd'] = round(dist * vp * ficha['lotes'], 2)
            ficha['distancia_entrada'] = entrada - precio
        ficha['razones'], ficha['avisos'] = _razones_y_avisos(ficha, compra)
        fichas.append(ficha)
    return tabla, fichas


def _razones_y_avisos(f, compra):
    razones, avisos = [], []
    t = f['tendencia']
    razones.append('Tendencia diaria ' + t['d1'].lower() + ' y horaria ' + t['h1'].lower() + ': la direccion del dia esta clara.')
    z = f['zona']
    if len(z):
        razones.append('Nodo {} en {} con fuerza {:.0f}% y neto {:+,.0f}: ahi se ha concentrado {} en las ultimas 4 horas.'.format(
            'comprador' if compra else 'vendedor', z['nivel'].iloc[0], z['fuerza'].iloc[0], z['neto'].iloc[0],
            'la compra' if compra else 'la venta'))
    else:
        avisos.append('No hay nodo fuerte a favor cerca del precio: esperar a que se forme o no operar.')
    fl = f['flujo']
    if fl:
        p5 = fl[5]['pct_compra']
        if (compra and p5 >= 55) or (not compra and p5 <= 45):
            razones.append('El flujo de los ultimos 5 minutos acompana: {}% compradores.'.format(p5))
        else:
            avisos.append('El flujo de los ultimos 5 minutos va en contra ({}% compradores): paciencia.'.format(p5))
    if f['squeeze'] and f['squeeze']['punto'] == 'naranja':
        avisos.append('Squeeze M1 en naranja: compresion fuerte, el precio puede romper el nivel en vez de rebotar.')
    r = f['rangos']
    if len(r):
        pos = float(r.loc[r['ventana'] == '24 horas', 'posicion_pct'].iloc[0]) if (r['ventana'] == '24 horas').any() else 50
        if compra and pos > 85: avisos.append('El precio esta en el {:.0f}% del rango de 24h: no perseguirlo, esperar el retroceso al nodo.'.format(pos))
        if not compra and pos < 15: avisos.append('El precio esta en el {:.0f}% del rango de 24h: no vender en el suelo, esperar el rebote al nodo.'.format(pos))
    rg = f['rango']
    if rg:
        if compra and rg['hoy_max'] >= rg['normal_max']:
            avisos.append('Hoy ya recorrio al alza lo normal de un dia: el recorrido restante suele ser menor.')
        if not compra and rg['hoy_min'] <= rg['normal_min']:
            avisos.append('Hoy ya recorrio a la baja lo normal de un dia: el recorrido restante suele ser menor.')
    if f.get('lotes') == 0.0:
        avisos.append('Con tu capital y el margen minimo del 1000%, no cabe ni el lote minimo: no operar este instrumento hoy.')
    return razones, avisos


REGLAS_RIESGO = [
    'Riesgo maximo del 1% por operacion, con el stop puesto en la misma orden. Nunca sin stop.',
    'Una posicion a la vez. Una orden pendiente tambien cuenta.',
    'Solo los dos instrumentos del plan y solo en su direccion. Nada de coberturas (largo y corto a la vez).',
    'Entrar en el nodo con una orden limitada, no perseguir el precio. Si no llega en 3 horas, se cancela.',
    'Si pierdes el 3% en el dia o encadenas 3 perdidas, se acabo el dia.',
    'No abrir 15 minutos antes ni despues de un dato de alto impacto (ver agenda de hoy).',
    'Maximo 6-8 horas de pantalla. Las peores decisiones de septiembre llegaron despues de muchas horas seguidas.',
    'Si el precio ya recorrio el rango normal del dia, reducir o no operar.',
]


# ================================================================
# CAPA 2 — NOTICIAS Y ANALISTAS (Claude + busqueda web)
# ================================================================
def _ruta(tipo, fecha):
    os.makedirs(CARPETA, exist_ok=True)
    return os.path.join(CARPETA, tipo + '_' + fecha + '.json')


def informe_guardado(tipo, fecha):
    p = _ruta(tipo, fecha)
    if os.path.exists(p):
        try: return json.load(open(p, encoding='utf-8'))
        except Exception: return None
    return None


def _llamar_claude(prompt, max_busquedas=8):
    clave, modelo = _config()
    if not clave:
        raise RuntimeError('Falta ANTHROPIC_API_KEY en claves.py')
    cab = {'x-api-key': clave, 'anthropic-version': '2023-06-01', 'content-type': 'application/json'}
    herramientas = [{'type': 'web_search_20250305', 'name': 'web_search', 'max_uses': max_busquedas}]
    mensajes = [{'role': 'user', 'content': prompt}]
    bloques = []
    for _ in range(4):                       # la busqueda puede pausar el turno y hay que continuarlo
        r = requests.post('https://api.anthropic.com/v1/messages', headers=cab, timeout=300,
                          json={'model': modelo, 'max_tokens': 6000, 'tools': herramientas, 'messages': mensajes})
        if r.status_code != 200:
            raise RuntimeError('API de Claude: ' + str(r.status_code) + ' ' + r.text[:300])
        data = r.json()
        bloques += data.get('content', [])
        if data.get('stop_reason') != 'pause_turn':
            break
        mensajes = [{'role': 'user', 'content': prompt}, {'role': 'assistant', 'content': data['content']}]
    texto, fuentes, vistas = [], [], set()
    for b in bloques:
        if b.get('type') != 'text': continue
        texto.append(b.get('text', ''))
        for c in b.get('citations') or []:
            url = c.get('url')
            if url and url not in vistas:
                vistas.add(url); fuentes.append(dict(titulo=c.get('title') or url, url=url))
    return ''.join(texto).strip(), fuentes, modelo


def _tabla_md(df, cols):
    if df is None or len(df) == 0: return '(sin datos)'
    return df[cols].to_string(index=False)


def generar_recap(tipo):
    """tipo: 'ayer' o 'semanal'. Genera el informe escrito y lo guarda."""
    hoy = datetime.now(A.UK).strftime('%Y-%m-%d')
    dias = 1 if tipo == 'ayer' else 5
    rp = resumen_periodo(dias); bh = base_historica(semanal=(tipo == 'semanal'))
    periodo = 'la sesion de ayer' if tipo == 'ayer' else 'la ultima semana (5 sesiones)'
    prompt = f"""Eres el analista de mercados de un pequeno fondo. Hoy es {hoy} (hora de Londres).
Escribe en espanol un recap de {periodo} para estos cinco instrumentos: oro (XAUUSD), Nasdaq 100, Dow Jones (US30), Brent y Bitcoin.

Busca en la web las noticias de ese periodo. Estructura:
1. **Resumen**: 4-5 lineas con lo esencial.
2. **Macro, Fed y bancos centrales**: datos publicados (con cifra real y esperada), decisiones y mensajes de la Fed y otros bancos centrales, bonos y dolar.
3. **Por instrumento**: que paso y por que, y que dicen los analistas (sesgo y niveles que mencionan). Distingue claramente hechos de opiniones.
4. **Correlaciones**: que movio a que (dolar, rendimientos, petroleo, apetito por riesgo).
5. **Que vigilar**: agenda de {'hoy' if tipo == 'ayer' else 'la proxima semana'} con horas de Londres e impacto esperado.

Usa estos DATOS REALES de precios como referencia y no los contradigas:
{_tabla_md(rp, ['instrumento', 'desde', 'hasta', 'cambio_pct', 'maximo', 'minimo', 'rango_pct'])}

Base historica (lo que paso despues de periodos parecidos; no es prediccion):
{_tabla_md(bh, ['instrumento', 'ultimo_periodo', 'casos_parecidos', 'siguiente_sube_pct', 'siguiente_cambio_medio_pct'])}

Se concreto y breve. Cita las fuentes. No des recomendaciones de inversion personales."""
    texto, fuentes, modelo = _llamar_claude(prompt, max_busquedas=10 if tipo == 'semanal' else 8)
    res = dict(texto=texto, fuentes=fuentes, modelo=modelo, generado=datetime.now(A.UK).strftime('%Y-%m-%d %H:%M'))
    json.dump(res, open(_ruta('recap_' + tipo, hoy), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return res


def generar_analistas_plan(fichas, tabla):
    hoy = datetime.now(A.UK).strftime('%Y-%m-%d')
    lineas = []
    for f in fichas:
        lineas.append('- {} ({}): {} | precio {} | entrada en nodo {} | stop {} | objetivo {}'.format(
            f['instrumento'], f['simbolo'], f['direccion'], round(f['precio'], f['dec']),
            round(f['entrada'], f['dec']) if f.get('entrada') else '-', round(f['stop'], f['dec']) if f.get('stop') else '-',
            round(f['objetivo'], f['dec']) if f.get('objetivo') else '-'))
    resto = ', '.join(tabla.loc[~tabla['en_el_plan'], 'instrumento'])
    prompt = f"""Eres el analista de mercados de un pequeno fondo. Hoy es {hoy} (hora de Londres).

El plan cuantitativo de hoy (calculado con datos reales; estrategia: {ESTRATEGIA}) es:
{chr(10).join(lineas) if lineas else '- Ningun instrumento con direccion clara hoy.'}
Fuera del plan: {resto}.

Busca en la web y escribe en espanol:
1. **Agenda de hoy**: datos economicos y eventos (Fed, bancos centrales, subastas, resultados, geopolitica) con hora de Londres, impacto esperado y la cifra prevista.
2. **Que dicen los analistas hoy** sobre cada instrumento del plan: sesgo, niveles que mencionan, argumentos. Separa hechos de opiniones y di si coinciden o contradicen la direccion del plan.
3. **Riesgos del dia**: que podria invalidar el plan y en que horas conviene no abrir posiciones.
4. **Una linea sobre cada instrumento fuera del plan**: si hay algo relevante hoy.

Se concreto y breve. Cita las fuentes. No des recomendaciones de inversion personales."""
    texto, fuentes, modelo = _llamar_claude(prompt, max_busquedas=8)
    res = dict(texto=texto, fuentes=fuentes, modelo=modelo, generado=datetime.now(A.UK).strftime('%Y-%m-%d %H:%M'))
    json.dump(res, open(_ruta('plan_analistas', hoy), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return res
