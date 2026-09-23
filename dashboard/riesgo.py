# -*- coding: utf-8 -*-
# ================================================================
# RIESGO.PY — riesgo de cartera, como en un fondo
#
#   Exposicion efectiva:  cuanto arriesgas de verdad cuando dos posiciones
#                         son la misma apuesta (correlacion)
#   VaR:                  la perdida que no deberias superar 19 de cada 20 dias
#   Escenarios:           que pasa si el mercado se mueve 1%, 3%, 5% en contra
#                         y que paso el peor dia del ultimo ano
#   Margen:               a que distancia esta una llamada de margen
# ================================================================

import numpy as np
import pandas as pd
import MetaTrader5 as mt5

import analisis as A


def _vp(sim):
    with A.LOCK:
        i = mt5.symbol_info(sim)
    return (i.trade_tick_value / i.trade_tick_size) if (i and i.trade_tick_size) else 1.0


def retornos(simbolos, n=250):
    s = {}
    for sim in simbolos:
        d = A.velas(sim, 'D1', n, cerradas=True)
        if len(d) > 30:
            s[sim] = d['close'].pct_change()
    if not s:
        return pd.DataFrame()
    return pd.DataFrame(s).dropna(how='all').fillna(0)


def exposicion(cuenta):
    """Exposicion en dolares de cada posicion: cuanto ganas o pierdes por cada 1% de movimiento."""
    pos = cuenta['posiciones'] if cuenta else pd.DataFrame()
    filas = []
    for _, p in pos.iterrows():
        vp = _vp(p['simbolo']); d = 1 if p['tipo'] == 'COMPRA' else -1
        exp = d * p['lotes'] * vp * p['actual']
        riesgo = abs(p['actual'] - p['sl']) * vp * p['lotes'] if p['sl'] else None
        filas.append(dict(simbolo=p['simbolo'], tipo=p['tipo'], lotes=p['lotes'], precio=p['actual'],
                          exposicion_usd=round(exp, 0), por_1pct=round(exp * 0.01, 2),
                          stop=p['sl'] or None, riesgo_si_stop=round(riesgo, 2) if riesgo else None,
                          pnl=round(p['pnl'], 2)))
    return pd.DataFrame(filas)


def cartera(exp, equity, dias=250):
    """Volatilidad, VaR y concentracion de la cartera actual, usando el ultimo ano de datos."""
    if len(exp) == 0 or equity <= 0:
        return None
    R = retornos(list(exp['simbolo'].unique()), dias)
    if len(R) < 30:
        return None
    E = exp.groupby('simbolo')['exposicion_usd'].sum()
    E = E.reindex(R.columns).fillna(0)
    pnl = (R * E).sum(axis=1)                      # P&L diario que habria tenido esta cartera
    vol = float(pnl.std())
    indiv = float(sum(abs(E[c]) * R[c].std() for c in R.columns))
    peor = pnl.sort_values().head(1)
    return dict(
        vol_dia_usd=round(vol, 2), vol_dia_pct=round(vol / equity * 100, 2),
        var95_historico=round(float(np.percentile(pnl, 5)), 2),
        var99_historico=round(float(np.percentile(pnl, 1)), 2),
        var95_normal=round(-1.645 * vol, 2),
        peor_dia_usd=round(float(peor.iloc[0]), 2), peor_dia_fecha=str(peor.index[0].date()),
        suma_riesgos_sueltos=round(indiv, 2),
        diversificacion=round(vol / indiv, 2) if indiv else None,
        correlaciones=R.corr().round(2), exposicion_bruta=round(float(abs(E).sum()), 0),
        exposicion_neta=round(float(E.sum()), 0), apalancamiento=round(float(abs(E).sum()) / equity, 1))


def escenarios(exp, equity, choques=(-0.05, -0.03, -0.01, 0.01, 0.03, 0.05)):
    """Que le pasa a la cuenta si cada instrumento se mueve X%, y si se repite el peor dia del ano."""
    if len(exp) == 0:
        return pd.DataFrame(), pd.DataFrame()
    E = exp.groupby('simbolo')['exposicion_usd'].sum()
    filas = []
    for c in choques:
        fila = {'movimiento': '{:+.0%}'.format(c)}
        for sim in E.index:
            fila[sim] = round(E[sim] * c, 2)
        fila['todos a la vez'] = round(float(E.sum() * c), 2)
        fila['equity despues'] = round(equity + E.sum() * c, 2)
        filas.append(fila)
    R = retornos(list(E.index))
    hist = pd.DataFrame()
    if len(R) > 30:
        pnl = (R * E.reindex(R.columns).fillna(0)).sum(axis=1)
        peores = pnl.sort_values().head(5)
        hist = pd.DataFrame(dict(fecha=[str(d.date()) for d in peores.index],
                                 pnl_usd=peores.round(2).values,
                                 pct_cuenta=(peores / equity * 100).round(2).values))
    return pd.DataFrame(filas), hist


def margen(cuenta, exp):
    """A que movimiento adverso esta la llamada de margen y el cierre forzoso."""
    with A.LOCK:
        i = mt5.account_info()
    if i is None or len(exp) == 0:
        return None
    bruta = float(abs(exp['exposicion_usd']).sum())
    if bruta <= 0 or i.margin <= 0:
        return dict(nivel=i.margin_level, aviso_pct=None, cierre_pct=None)
    so_call = i.margin_so_call or 100.0; so_so = i.margin_so_so or 50.0
    aviso = (i.equity - i.margin * so_call / 100) / bruta * 100
    cierre = (i.equity - i.margin * so_so / 100) / bruta * 100
    return dict(nivel=round(i.margin_level, 1) if i.margin_level else None,
                margen_usado=round(i.margin, 2), libre=round(i.margin_free, 2),
                aviso_en=round(so_call, 0), cierre_en=round(so_so, 0),
                aviso_pct=round(aviso, 2), cierre_pct=round(cierre, 2))


def avisos(exp, cart, marg, equity):
    """Los avisos que un responsable de riesgo pondria por escrito."""
    out = []
    sin_stop = exp[exp['stop'].isna()] if len(exp) else exp
    if len(sin_stop):
        out.append(('rojo', 'Hay ' + str(len(sin_stop)) + ' posicion(es) SIN STOP (' +
                    ', '.join(sin_stop['simbolo']) + '): la perdida no tiene limite.'))
    if len(exp):
        r = exp['riesgo_si_stop'].dropna().sum()
        if r > equity * 0.02:
            out.append(('ambar', 'Si todos los stops saltan pierdes ' + str(round(r, 2)) +
                        ' USD, mas del 2% de la cuenta.'))
    if cart:
        if cart['apalancamiento'] > 10:
            out.append(('ambar', 'Exposicion bruta de ' + str(cart['exposicion_bruta']) + ' USD: ' +
                        str(cart['apalancamiento']) + ' veces tu capital.'))
        if cart['diversificacion'] and cart['diversificacion'] > 0.85 and len(exp) > 1:
            out.append(('ambar', 'Tus posiciones se mueven casi igual: en la practica es una sola apuesta mas grande.'))
        if abs(cart['var95_historico']) > equity * 0.05:
            out.append(('rojo', 'VaR 95%: un dia malo normal te cuesta ' + str(cart['var95_historico']) +
                        ' USD, mas del 5% de la cuenta.'))
    if marg and marg.get('cierre_pct') is not None and marg['cierre_pct'] < 5:
        out.append(('rojo', 'Un movimiento adverso del ' + str(marg['cierre_pct']) +
                    '% activaria el cierre forzoso por margen.'))
    if not out:
        out.append(('verde', 'Sin avisos de riesgo: stops puestos, exposicion y margen dentro de lo razonable.'))
    return out
