# -*- coding: utf-8 -*-
# ================================================================
# CALCULADORA.PY — que hacer con lo que ya tienes abierto
#
#   1. Optimizador de salida: prueba TODAS las combinaciones de cerrar
#      o mantener cada posicion y las ordena por resultado esperado
#   2. Frontera riesgo-beneficio: las combinaciones que no estan dominadas
#   3. Distribucion de precios: en vez de "si llega a", con que probabilidad
#   4. Kelly: el tamano que corresponde a TU porcentaje de aciertos real
#   5. Simulador de evento: el salto tipico de esa hora, medido con tus datos
#   6. Regla de una sola direccion: avisa de posiciones enfrentadas
#
# No inventa una combinacion que gane siempre: esa no existe. Lo que hace
# es enseñar cual pierde menos en el peor caso y cual gana mas de media.
# ================================================================

from itertools import product

import numpy as np
import pandas as pd
import MetaTrader5 as mt5

import analisis as A


def _vp(sim):
    with A.LOCK:
        i = mt5.symbol_info(sim)
    return (i.trade_tick_value / i.trade_tick_size) if (i and i.trade_tick_size) else 1.0


# ================================================================
# 3. DISTRIBUCION DE PRECIOS
# ================================================================
def distribucion(sim, dias=1, n=41):
    """Donde puede estar el precio dentro de X dias, con su probabilidad."""
    d = A.velas(sim, 'D1', 90, cerradas=True)
    if len(d) < 20: return None
    ret = np.log(d['close'] / d['close'].shift(1)).dropna()
    s = float(ret.std()) * np.sqrt(dias)
    p0 = A.tick(sim)['bid']
    z = np.linspace(-3, 3, n)
    precios = p0 * np.exp(z * s)
    dens = np.exp(-z ** 2 / 2)
    return pd.DataFrame(dict(precio=precios, prob=dens / dens.sum())), float(s * 100)


# ================================================================
# VALOR DEL CONJUNTO
# ================================================================
def valor(posiciones, precio, vp, cerradas=None, precio_cierre=None):
    """P&L del conjunto a un precio, respetando TP y SL, y con las que cierres ya."""
    total = 0.0
    for i, (_, q) in enumerate(posiciones.iterrows()):
        dr = 1 if q['tipo'] == 'COMPRA' else -1
        if cerradas is not None and cerradas[i]:
            total += dr * ((precio_cierre if precio_cierre else q['actual']) - q['entrada']) * vp * q['lotes']
            continue
        px = precio
        if q['tp'] and ((dr > 0 and precio >= q['tp']) or (dr < 0 and precio <= q['tp'])): px = q['tp']
        if q['sl'] and ((dr > 0 and precio <= q['sl']) or (dr < 0 and precio >= q['sl'])): px = q['sl']
        total += dr * (px - q['entrada']) * vp * q['lotes']
    return total


# ================================================================
# 1 y 2. OPTIMIZADOR Y FRONTERA
# ================================================================
def combinaciones(posiciones, sim, dias=1, max_pos=10):
    """Prueba todas las formas de cerrar o mantener, y las evalua contra la distribucion."""
    if len(posiciones) == 0 or len(posiciones) > max_pos: return pd.DataFrame(), None
    dist, vol_pct = distribucion(sim, dias)
    if dist is None: return pd.DataFrame(), None
    vp = _vp(sim)
    precios = dist['precio'].values; probs = dist['prob'].values
    filas = []
    for mascara in product([0, 1], repeat=len(posiciones)):
        vals = np.array([valor(posiciones, px, vp, mascara) for px in precios])
        esperado = float((vals * probs).sum())
        cerradas = [i for i, m in enumerate(mascara) if m]
        etiqueta = 'mantener todo' if not cerradas else ('cerrar ' + ', '.join(
            (posiciones.iloc[i]['tipo'][0] + str(posiciones.iloc[i]['lotes']) + '@' +
             str(round(posiciones.iloc[i]['entrada'], 2))) for i in cerradas))
        # break even aproximado: el precio donde el conjunto cruza cero
        be = None
        signo = np.sign(vals)
        cruces = np.flatnonzero(np.diff(signo) != 0)
        if len(cruces): be = round(float(precios[cruces[0]]), 2)
        filas.append(dict(combinacion=etiqueta, cerradas=len(cerradas),
                          esperado=round(esperado, 2), peor=round(float(vals.min()), 2),
                          mejor=round(float(vals.max()), 2),
                          prob_positivo_pct=round(float(probs[vals > 0].sum() * 100), 1),
                          break_even=be))
    d = pd.DataFrame(filas)
    return d.sort_values('esperado', ascending=False).reset_index(drop=True), vol_pct


def frontera(d):
    """Las combinaciones que no estan dominadas: nadie gana mas arriesgando menos."""
    if len(d) == 0: return d
    x = d.sort_values('peor', ascending=False).reset_index(drop=True)
    mejor = -1e18; filas = []
    for _, r in x.iterrows():
        if r['esperado'] > mejor:
            filas.append(r); mejor = r['esperado']
    return pd.DataFrame(filas)


# ================================================================
# 4. KELLY CON TUS NUMEROS
# ================================================================
def kelly(ops, capital):
    """El tamano que corresponde a tu acierto real y tu relacion ganancia/perdida."""
    if len(ops) < 20: return None
    g = ops.loc[ops['pnl'] > 0, 'pnl']; p = ops.loc[ops['pnl'] < 0, 'pnl']
    if len(g) == 0 or len(p) == 0: return None
    pw = len(g) / len(ops)
    b = float(g.mean()) / abs(float(p.mean()))
    k = (pw * (b + 1) - 1) / b
    return dict(aciertos_pct=round(pw * 100, 1), ganancia_media=round(float(g.mean()), 2),
                perdida_media=round(float(p.mean()), 2), relacion=round(b, 2),
                kelly_pct=round(k * 100, 2), medio_kelly_pct=round(k * 50, 2),
                esperanza_por_operacion=round(pw * float(g.mean()) + (1 - pw) * abs(float(p.mean())) * -1, 2),
                veredicto=('con estos numeros NO hay tamano que gane: hay que subir el objetivo o el acierto'
                           if k <= 0 else 'tamano matematicamente optimo: ' + str(round(k * 100, 2)) +
                           '% del capital, pero la mitad es lo prudente'))


# ================================================================
# 5. SIMULADOR DE EVENTO
# ================================================================
def evento(sim, hora_uk, minutos=60, dias=90):
    """Como se mueve este instrumento a esta hora, con tus propios datos."""
    d = A.velas(sim, 'M5', 288 * dias)
    if len(d) < 2000: return None
    d = d.copy(); uk = A.a_uk(d.index)
    d['h'] = uk.hour; d['m'] = uk.minute
    idx = np.flatnonzero(((d['h'] == hora_uk) & (d['m'] < 5)).values)
    k = minutos // 5
    idx = idx[(idx + k) < len(d)]
    if len(idx) < 10: return None
    c = d['close'].values
    mov = (c[idx + k] - c[idx]) / c[idx] * 100
    return dict(muestras=len(idx), hora=hora_uk,
                mov_medio_pct=round(float(mov.mean()), 3),
                mov_absoluto_pct=round(float(np.abs(mov).mean()), 3),
                pct_al_alza=round(float((mov > 0).mean() * 100), 1),
                peor_pct=round(float(mov.min()), 2), mejor_pct=round(float(mov.max()), 2),
                p90_pct=round(float(np.percentile(np.abs(mov), 90)), 2))


def impacto_evento(posiciones, sim, ev):
    """Que le pasa a tu conjunto con el movimiento tipico y con el extremo de esa hora."""
    if ev is None or len(posiciones) == 0: return pd.DataFrame()
    vp = _vp(sim); p0 = A.tick(sim)['bid']
    filas = []
    for etiqueta, pct in [('movimiento tipico a la baja', -ev['mov_absoluto_pct']),
                          ('movimiento tipico al alza', ev['mov_absoluto_pct']),
                          ('extremo (1 de cada 10) a la baja', -ev['p90_pct']),
                          ('extremo (1 de cada 10) al alza', ev['p90_pct']),
                          ('el peor visto', ev['peor_pct']), ('el mejor visto', ev['mejor_pct'])]:
        px = p0 * (1 + pct / 100)
        filas.append(dict(escenario=etiqueta, precio=round(px, 3),
                          resultado=round(valor(posiciones, px, vp), 2)))
    return pd.DataFrame(filas)


# ================================================================
# 6. REGLA DE UNA SOLA DIRECCION
# ================================================================
def una_direccion(posiciones):
    """Avisa de instrumentos con compras y ventas a la vez."""
    avisos = []
    for sim, g in posiciones.groupby('simbolo'):
        l = g.loc[g['tipo'] == 'COMPRA', 'lotes'].sum()
        c = g.loc[g['tipo'] == 'VENTA', 'lotes'].sum()
        nombre = A.INSTRUMENTOS.get(sim, {}).get('nombre', sim)
        if l > 0 and c > 0:
            bloqueado = min(l, c)
            avisos.append(nombre + ': ' + str(round(l, 2)) + ' lotes comprados y ' + str(round(c, 2)) +
                          ' vendidos. ' + str(round(bloqueado, 2)) + ' lotes se anulan entre si: pagan spread y '
                          'swap sin exposicion. El neto real es ' + str(round(abs(l - c), 2)) + ' lotes ' +
                          ('largos' if l > c else 'cortos') + '.')
    return avisos
