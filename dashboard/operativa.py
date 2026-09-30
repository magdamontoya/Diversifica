# -*- coding: utf-8 -*-
# ================================================================
# OPERATIVA.PY — lo que tus propias operaciones dicen de ti
#
#   Tablas:      resultado por duracion, tamano, orden del dia, hora e instrumento
#   Monte Carlo: con TU distribucion real, con y sin las peores operaciones
#   Avisos:      revisa las posiciones ABIERTAS contra las reglas que salen
#                de tus propios datos (duracion maxima, stop, tamano)
# ================================================================

from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import MetaTrader5 as mt5

import analisis as A

# reglas que salen del analisis del historial
MAX_HORAS = 4.0          # mas de 4 horas es donde se concentran las perdidas
MIN_MINUTOS = 30.0       # cortar antes de 30 min fue lo peor de la rejilla de 12 meses
                         # (-0.50 USD por operacion a 15 min, frente a -0.03 a 60 min)
MAX_EXPOSICION = 6.0     # veces el capital
FRANJAS_MALAS = [(0, 8), (16, 19)]


def operaciones(desde):
    """Historial real con las caracteristicas de cada operacion."""
    bal, ops, mov = A.historial(desde)
    if len(ops) == 0:
        return pd.DataFrame()
    d = ops.copy().sort_values('abierta').reset_index(drop=True)
    uk = A.a_uk(pd.DatetimeIndex(d['abierta']))
    d['hora_uk'] = uk.hour + uk.minute / 60
    d['dia'] = uk.normalize()
    d['orden_del_dia'] = d.groupby('dia').cumcount() + 1
    d['tras_perdida'] = (d['pnl'].shift(1) < 0).astype(int)
    d['minutos'] = d['minutos'].astype(float)
    d['gana'] = (d['pnl'] > 0).astype(int)
    with A.LOCK:
        info = mt5.account_info()
        eq = float(info.equity) if info else 3800.0
        tam = {s: (mt5.symbol_info(s).trade_contract_size if mt5.symbol_info(s) else 1) or 1
               for s in d['simbolo'].unique()}
    d['exposicion'] = d['lotes'] * d['entrada'] * d['simbolo'].map(tam)
    d['veces_capital'] = (d['exposicion'] / eq).round(2)
    d['grupo_minutos'] = pd.cut(d['minutos'], [-1, 5, 15, 60, 240, 1e9],
                                labels=['0-5 min', '5-15 min', '15-60 min', '1-4 horas', 'mas de 4 horas'])
    d['grupo_tamano'] = pd.cut(d['veces_capital'], [-1, 1, 3, 6, 1e9],
                               labels=['menos de 1x', '1-3x', '3-6x', 'mas de 6x'])
    d['grupo_orden'] = pd.cut(d['orden_del_dia'], [0, 1, 3, 6, 1e9],
                              labels=['1a del dia', '2a-3a', '4a-6a', '7a o mas'])
    d['franja'] = pd.cut(d['hora_uk'], [0, 8, 13, 16, 19, 24],
                         labels=['0-8', '8-13', '13-16', '16-19', '19-24'])
    return d


def tabla(d, col, minimo=3):
    filas = []
    for k, g in d.groupby(col, observed=True):
        if len(g) < minimo: continue
        filas.append({col: str(k), 'operaciones': len(g), 'aciertos_pct': round(g['gana'].mean() * 100, 1),
                      'pnl_total': round(g['pnl'].sum(), 2), 'pnl_medio': round(g['pnl'].mean(), 2),
                      'peor': round(g['pnl'].min(), 2), 'minutos_mediana': int(g['minutos'].median())})
    return pd.DataFrame(filas).sort_values('pnl_total', ascending=False)


def resumen(d):
    g = d.loc[d['pnl'] > 0, 'pnl']; p = d.loc[d['pnl'] < 0, 'pnl']
    return dict(operaciones=len(d), aciertos_pct=round(d['gana'].mean() * 100, 1),
                pnl_total=round(d['pnl'].sum(), 2),
                ganancia_media=round(float(g.mean()), 2) if len(g) else 0.0,
                perdida_media=round(float(p.mean()), 2) if len(p) else 0.0,
                cuantas_borra=round(abs(float(p.mean())) / float(g.mean()), 1) if len(g) and len(p) and g.mean() else None,
                mejor=round(float(d['pnl'].max()), 2), peor=round(float(d['pnl'].min()), 2),
                peor_pct_de_lo_ganado=round(abs(float(d['pnl'].min())) / max(float(g.sum()), 1) * 100, 1),
                minutos_mediana=int(d['minutos'].median()))


def monte_carlo(pnls, capital, n=250, sims=4000, semilla=0):
    """Remuestrea TUS resultados reales en lugar de suponer porcentajes."""
    x = np.asarray(pnls, float)
    if len(x) < 10: return None
    rng = np.random.default_rng(semilla)
    eq = capital + np.cumsum(rng.choice(x, (sims, n), replace=True), axis=1)
    eq = np.c_[np.full(sims, capital), eq]
    fin = eq[:, -1]; pico = np.maximum.accumulate(eq, axis=1)
    dd = ((eq - pico) / np.where(pico == 0, 1, pico)).min(axis=1)
    return dict(final_mediano=round(float(np.median(fin)), 2),
                peor_5pct=round(float(np.percentile(fin, 5)), 2),
                mejor_5pct=round(float(np.percentile(fin, 95)), 2),
                prob_positivo_pct=round(float((fin > capital).mean() * 100), 1),
                prob_perder_mitad_pct=round(float((fin < capital / 2).mean() * 100), 1),
                prob_quiebra_pct=round(float((eq.min(axis=1) <= 0).mean() * 100), 1),
                caida_max_mediana_pct=round(float(np.median(dd) * 100), 1))


def curva_sin_peores(d, capital, cuantas=5):
    """La curva real frente a la que habrias tenido evitando las peores."""
    x = d.sort_values('cerrada')
    real = capital + x['pnl'].cumsum()
    peores = x.nsmallest(cuantas, 'pnl').index
    sin = capital + x.drop(peores)['pnl'].cumsum()
    return pd.DataFrame(dict(fecha=x['cerrada'], real=real.values)), \
        pd.DataFrame(dict(fecha=x.drop(peores)['cerrada'], sin_las_peores=sin.values))


# ================================================================
# AVISOS EN VIVO: las posiciones abiertas frente a tus propias reglas
# ================================================================
def avisos_vivos(cuenta, d=None):
    """Compara lo que tienes ABIERTO con lo que tu historial dice que te cuesta dinero."""
    out = []
    if cuenta is None or len(cuenta['posiciones']) == 0:
        return out
    eq = cuenta['equity']
    ahora = datetime.now(A.UK).replace(tzinfo=None)
    with A.LOCK:
        tam = {s: (mt5.symbol_info(s).trade_contract_size if mt5.symbol_info(s) else 1) or 1
               for s in cuenta['posiciones']['simbolo'].unique()}
    for _, p in cuenta['posiciones'].iterrows():
        nombre = A.INSTRUMENTOS.get(p['simbolo'], {}).get('nombre', p['simbolo'])
        horas = (ahora - pd.Timestamp(A.a_uk(pd.DatetimeIndex([p['abierta']]))[0])).total_seconds() / 3600
        if horas > MAX_HORAS:
            out.append(('rojo', nombre + ': lleva ' + str(round(horas, 1)) + ' horas abierta. En tu historial, las '
                        'operaciones de mas de ' + str(int(MAX_HORAS)) + ' horas son las unicas que pierden dinero.'))
        if not p['sl']:
            out.append(('rojo', nombre + ': sin stop. Tus cinco peores operaciones no tenian stop y son la diferencia '
                        'entre una cuenta que crece y una que quiebra.'))
        vc = p['lotes'] * p['entrada'] * tam.get(p['simbolo'], 1) / eq if eq else 0
        if vc > MAX_EXPOSICION:
            out.append(('ambar', nombre + ': la posicion vale ' + str(round(vc, 1)) + ' veces tu capital. Por encima de '
                        + str(int(MAX_EXPOSICION)) + 'x tu resultado historico es negativo.'))
        if 0 <= horas * 60 < MIN_MINUTOS and (p['pnl'] or 0) < 0 and not p['tp']:
            out.append(('ambar', nombre + ': lleva ' + str(int(horas * 60)) + ' minutos y esta en negativo. '
                        'Cerrar antes de ' + str(int(MIN_MINUTOS)) + ' minutos fue lo peor de todo lo probado: '
                        'la operacion no ha tenido tiempo de llegar a su objetivo.'))
    h = ahora.hour
    for a, b in FRANJAS_MALAS:
        if a <= h < b:
            out.append(('ambar', 'Son las ' + str(h) + ':00 UK. La franja ' + str(a) + '-' + str(b) +
                        ' es una de las dos en las que tu historial pierde dinero.'))
            break
    return out


def reglas_desde_datos(d):
    """Las reglas que se deducen del historial, con el numero que las justifica."""
    if len(d) == 0: return []
    r = []
    largas = d[d['minutos'] > MAX_HORAS * 60]
    if len(largas):
        r.append('Cerrar todo antes de ' + str(int(MAX_HORAS)) + ' horas: tus ' + str(len(largas)) +
                 ' operaciones mas largas suman ' + str(round(largas['pnl'].sum(), 2)) + ' USD, frente a ' +
                 str(round(d[d['minutos'] <= MAX_HORAS * 60]['pnl'].sum(), 2)) + ' del resto.')
    peor = d.nsmallest(1, 'pnl').iloc[0]
    ganado = d.loc[d['pnl'] > 0, 'pnl'].sum()
    r.append('Stop siempre: tu peor operacion (' + str(round(peor['pnl'], 2)) + ' USD en ' +
             A.INSTRUMENTOS.get(peor['simbolo'], {}).get('nombre', peor['simbolo']) + ') se llevo el ' +
             str(round(abs(peor['pnl']) / max(ganado, 1) * 100, 1)) + '% de todo lo que ganaste.')
    por_sim = d.groupby('simbolo')['pnl'].sum().sort_values()
    if len(por_sim) and por_sim.iloc[0] < 0:
        s = por_sim.index[0]
        r.append('Revisar ' + A.INSTRUMENTOS.get(s, {}).get('nombre', s) + ': suma ' +
                 str(round(por_sim.iloc[0], 2)) + ' USD, mas que todo lo que pierden los demas juntos.')
    muy_cortas = d[d['minutos'] < MIN_MINUTOS]
    resto = d[d['minutos'] >= MIN_MINUTOS]
    if len(muy_cortas) >= 10 and len(resto) >= 10 and muy_cortas['pnl'].mean() < resto['pnl'].mean():
        r.append('No cortar antes de ' + str(int(MIN_MINUTOS)) + ' minutos: tus ' + str(len(muy_cortas)) +
                 ' operaciones mas cortas promedian ' + str(round(muy_cortas['pnl'].mean(), 2)) +
                 ' frente a ' + str(round(resto['pnl'].mean(), 2)) + ' del resto.')
    por_franja = d.groupby('franja', observed=True)['pnl'].sum().sort_values()
    malas = [str(k) for k, v in por_franja.items() if v < 0]
    if malas:
        r.append('Evitar las franjas ' + ', '.join(malas) + ' UK: son las unicas con resultado negativo.')
    return r
