# -*- coding: utf-8 -*-
# ================================================================
# MIS OPERACIONES — que predice que una operacion tuya salga mal
#
# Lee TU historial real de Pepperstone, construye las caracteristicas de
# cada operacion (hora, tamano, duracion, si tenia stop, cuantas llevabas
# ese dia, si iba a favor de la tendencia...) y entrena un modelo
# interpretable para responder una sola pregunta:
#
#       ¿que caracteristicas predicen que una operacion tuya pierda?
#
# Ademas hace un Monte Carlo con TU distribucion real de resultados,
# no con supuestos.
#
# Uso:  python C:\diversifica\investigacion\mis_operaciones.py
#       python C:\diversifica\investigacion\mis_operaciones.py 2026-06-01
# ================================================================

import sys, os
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import MetaTrader5 as mt5

sys.path.insert(0, 'C:/diversifica/dashboard')
import analisis as A

SALIDA = 'C:/diversifica/informes'
pd.set_option('display.width', 200); pd.set_option('display.max_columns', 30)


def operaciones(desde):
    """Historial real, con las caracteristicas de cada operacion."""
    bal, ops, mov = A.historial(desde)
    if len(ops) == 0:
        return pd.DataFrame()
    d = ops.copy().sort_values('abierta').reset_index(drop=True)
    uk_ab = A.a_uk(pd.DatetimeIndex(d['abierta']))
    d['hora_uk'] = uk_ab.hour + uk_ab.minute / 60
    d['dia'] = uk_ab.normalize()
    d['dow'] = uk_ab.dayofweek
    d['orden_del_dia'] = d.groupby('dia').cumcount() + 1
    d['pnl_acumulado_dia'] = d.groupby('dia')['pnl'].cumsum() - d['pnl']
    d['tras_perdida'] = (d['pnl'].shift(1) < 0).astype(int)
    d['perdidas_seguidas'] = 0
    racha = 0
    for i, v in enumerate(d['pnl'].shift(1).fillna(0) < 0):
        racha = racha + 1 if v else 0
        d.loc[i, 'perdidas_seguidas'] = racha
    d['minutos'] = d['minutos'].astype(float)
    d['compra'] = (d['tipo'] == 'COMPRA').astype(int)
    d['gana'] = (d['pnl'] > 0).astype(int)
    # tamano relativo: cuanto vale la posicion frente al capital de ese momento
    with A.LOCK:
        eq = mt5.account_info().equity if mt5.account_info() else 3800.0
    d['exposicion'] = d['lotes'] * d['entrada'] * d['simbolo'].map(
        lambda s: (mt5.symbol_info(s).trade_contract_size if mt5.symbol_info(s) else 1) or 1)
    d['exposicion_x_capital'] = (d['exposicion'] / eq).round(2)
    return d


def resumen(d, col, minimo=5):
    filas = []
    for k, g in d.groupby(col, observed=True):
        if len(g) < minimo: continue
        filas.append({col: k, 'operaciones': len(g), 'aciertos_pct': round(g['gana'].mean() * 100, 1),
                      'pnl_total': round(g['pnl'].sum(), 2), 'pnl_medio': round(g['pnl'].mean(), 2),
                      'peor': round(g['pnl'].min(), 2), 'minutos_mediana': int(g['minutos'].median())})
    return pd.DataFrame(filas).sort_values('pnl_medio', ascending=False)


def monte_carlo_real(pnls, capital, n=250, sims=5000):
    """Remuestrea TUS resultados reales en lugar de suponer porcentajes."""
    rng = np.random.default_rng(0)
    muestras = rng.choice(np.asarray(pnls, float), (sims, n), replace=True)
    eq = capital + np.cumsum(muestras, axis=1)
    eq = np.c_[np.full(sims, capital), eq]
    fin = eq[:, -1]
    pico = np.maximum.accumulate(eq, axis=1)
    dd = ((eq - pico) / np.where(pico == 0, 1, pico)).min(axis=1)
    return dict(final_mediano=round(float(np.median(fin)), 2),
                peor_5pct=round(float(np.percentile(fin, 5)), 2),
                mejor_5pct=round(float(np.percentile(fin, 95)), 2),
                prob_positivo=round(float((fin > capital).mean() * 100), 1),
                prob_perder_mitad=round(float((fin < capital / 2).mean() * 100), 1),
                prob_quiebra=round(float((eq.min(axis=1) <= 0).mean() * 100), 1),
                caida_max_mediana_pct=round(float(np.median(dd) * 100), 1))


if __name__ == '__main__':
    if not A.conectar():
        print('No se pudo conectar a MT5'); sys.exit(1)
    os.makedirs(SALIDA, exist_ok=True)
    desde = datetime.strptime(sys.argv[1], '%Y-%m-%d') if len(sys.argv) > 1 else datetime(2026, 1, 1)
    d = operaciones(desde)
    if len(d) < 20:
        print('Solo hay ' + str(len(d)) + ' operaciones desde ' + desde.strftime('%d/%m/%Y') +
              ': hacen falta al menos 20 para que esto diga algo.'); sys.exit(0)
    d.to_csv(os.path.join(SALIDA, 'mis_operaciones.csv'), index=False)
    with A.LOCK:
        eq = mt5.account_info().equity

    print('=' * 110)
    print('TUS ' + str(len(d)) + ' OPERACIONES DESDE ' + desde.strftime('%d/%m/%Y'))
    print('=' * 110)
    g = d.loc[d['pnl'] > 0, 'pnl']; p = d.loc[d['pnl'] < 0, 'pnl']
    print('  aciertos           ' + str(round(d['gana'].mean() * 100, 1)) + '%')
    print('  resultado total    ' + str(round(d['pnl'].sum(), 2)) + ' USD')
    print('  ganancia media     ' + str(round(g.mean(), 2)) + ' | perdida media ' + str(round(p.mean(), 2)))
    print('  mejor ' + str(round(d['pnl'].max(), 2)) + ' | peor ' + str(round(d['pnl'].min(), 2)))
    print('  duracion mediana   ' + str(int(d['minutos'].median())) + ' minutos')
    print('  la peor operacion se llevo ' + str(round(abs(d['pnl'].min()) / max(g.sum(), 1) * 100, 1)) +
          '% de todo lo que ganaste')

    print('\n--- POR DURACION ---')
    d['grupo_minutos'] = pd.cut(d['minutos'], [-1, 5, 15, 60, 240, 1e9],
                                labels=['0-5 min', '5-15', '15-60', '1-4 horas', 'mas de 4 horas'])
    print(resumen(d, 'grupo_minutos').to_string(index=False))

    print('\n--- POR TAMANO (exposicion frente a tu capital) ---')
    d['grupo_tamano'] = pd.cut(d['exposicion_x_capital'], [-1, 1, 3, 6, 1e9],
                               labels=['menos de 1x', '1-3x', '3-6x', 'mas de 6x'])
    print(resumen(d, 'grupo_tamano').to_string(index=False))

    print('\n--- POR ORDEN DEL DIA (la primera, la segunda...) ---')
    d['grupo_orden'] = pd.cut(d['orden_del_dia'], [0, 1, 3, 6, 1e9],
                              labels=['1a del dia', '2a-3a', '4a-6a', '7a o mas'])
    print(resumen(d, 'grupo_orden').to_string(index=False))

    print('\n--- DESPUES DE PERDER ---')
    print(resumen(d, 'tras_perdida').to_string(index=False))

    print('\n--- POR FRANJA HORARIA (UK) ---')
    d['franja'] = pd.cut(d['hora_uk'], [0, 8, 13, 16, 19, 24],
                         labels=['0-8', '8-13', '13-16', '16-19', '19-24'])
    print(resumen(d, 'franja').to_string(index=False))

    print('\n--- POR INSTRUMENTO ---')
    print(resumen(d, 'simbolo').to_string(index=False))

    # ---------- modelo ----------
    print('\n' + '=' * 110)
    print('QUE MIRA UN MODELO PARA ADIVINAR SI UNA OPERACION TUYA VA A PERDER')
    print('=' * 110)
    try:
        from sklearn.ensemble import GradientBoostingClassifier
        from sklearn.model_selection import cross_val_score
        X = ['hora_uk', 'minutos', 'exposicion_x_capital', 'orden_del_dia', 'tras_perdida',
             'perdidas_seguidas', 'pnl_acumulado_dia', 'compra', 'dow']
        M = d.dropna(subset=X).copy()
        if len(M) >= 40:
            m = GradientBoostingClassifier(max_depth=2, n_estimators=120, random_state=0)
            sc = cross_val_score(m, M[X], M['gana'], cv=4, scoring='roc_auc')
            m.fit(M[X], M['gana'])
            print('  AUC (0.5 = no sabe nada): ' + str(round(float(sc.mean()), 3)) +
                  '  con ' + str(len(M)) + ' operaciones')
            imp = pd.DataFrame(dict(variable=X, importancia=m.feature_importances_.round(3))
                               ).sort_values('importancia', ascending=False)
            print(imp.to_string(index=False))
            print('\n  Si el AUC pasa de 0.6, tus perdidas SI tienen patron y se puede convertir en reglas.')
            print('  Si esta cerca de 0.5, tus resultados son azar y lo que hay que cambiar es el metodo, no el filtro.')
        else:
            print('  Hacen falta al menos 40 operaciones con todos los datos.')
    except ImportError:
        print('  scikit-learn no instalado: pip install scikit-learn')

    # ---------- monte carlo con tus numeros ----------
    print('\n' + '=' * 110)
    print('MONTE CARLO CON TU DISTRIBUCION REAL (250 operaciones, 5000 simulaciones)')
    print('=' * 110)
    r = monte_carlo_real(d['pnl'].values, eq)
    for k, v in r.items(): print('  ' + k.ljust(26) + str(v))
    print('\n  Lo mismo, pero SIN tus cinco peores operaciones:')
    sin_peores = d.nsmallest(5, 'pnl').index
    r2 = monte_carlo_real(d.drop(sin_peores)['pnl'].values, eq)
    for k, v in r2.items(): print('  ' + k.ljust(26) + str(v))
    print('\n  La diferencia entre las dos tablas es lo que te cuestan las operaciones sin control.')
    print('\nDetalle en ' + os.path.join(SALIDA, 'mis_operaciones.csv'))
    mt5.shutdown()
