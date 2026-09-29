# -*- coding: utf-8 -*-
# ================================================================
# LABORATORIO DE INVESTIGACION (Google Colab)
#
# Prueba con 12 meses de datos reales cinco lineas de trabajo antes de
# llevarlas al dashboard:
#
#   1. VOLATILIDAD: ¿se puede predecir cuanto se va a mover (no hacia donde)?
#   2. REGIMEN:     ¿el dia es de rango o de tendencia? ¿sirve saberlo?
#   3. EVENTOS:     que hace cada instrumento alrededor de las horas de datos
#   4. PARES:       ¿que parejas estan cointegradas y revierten a su media?
#   5. MONTE CARLO: con tu reglas de riesgo, ¿cual es la probabilidad de ruina?
#
# Necesita datos_backtest.zip en la raiz de tu Google Drive.
# Pega TODO en una celda de Colab (20-30 minutos).
# ================================================================

import os, json, zipfile, warnings
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
warnings.filterwarnings('ignore')
pd.set_option('display.width', 220); pd.set_option('display.max_columns', 30)

from google.colab import drive
drive.mount('/content/drive')

RAIZ = '/content/drive/MyDrive'
OUT = os.path.join(RAIZ, 'resultados_investigacion')
os.makedirs(OUT, exist_ok=True)
zipfile.ZipFile(os.path.join(RAIZ, 'datos_backtest.zip')).extractall('/content/lab')
DATA = None
for root, _, files in os.walk('/content/lab'):
    if 'meta.json' in files: DATA = root; break
META = json.load(open(os.path.join(DATA, 'meta.json')))
SIMBOLOS = [s for s in ['XAUUSD', 'NAS100', 'US30', 'SpotBrent', 'BTCUSD', 'ETHUSD']
            if os.path.exists(os.path.join(DATA, s + '_M5.csv'))]
NOMBRE = {'XAUUSD': 'Oro', 'NAS100': 'Nasdaq', 'US30': 'Dow', 'SpotBrent': 'Brent',
          'BTCUSD': 'Bitcoin', 'ETHUSD': 'Ethereum'}
CORTE = pd.Timestamp('2026-03-24')      # el semestre B es el examen
CAPITAL = 3800.0
print('Instrumentos:', SIMBOLOS)


def cargar(sym, tf):
    d = pd.read_csv(os.path.join(DATA, sym + '_' + tf + '.csv'))
    d['time'] = pd.to_datetime(d['time'], unit='s')
    return d.set_index('time').sort_index()


def a_uk(idx):
    ny = (pd.DatetimeIndex(idx) - pd.Timedelta(hours=7)).tz_localize(
        'America/New_York', ambiguous='NaT', nonexistent='shift_forward')
    return ny.tz_convert('Europe/London').tz_localize(None)


def true_range(d):
    c = d['close']
    return pd.concat([d['high'] - d['low'], (d['high'] - c.shift()).abs(),
                      (d['low'] - c.shift()).abs()], axis=1).max(axis=1)


H1 = {}
for s in SIMBOLOS:
    h = cargar(s, 'H1').copy()
    h['uk'] = a_uk(h.index); h['h'] = h['uk'].dt.hour; h['dow'] = h['uk'].dt.dayofweek
    h['ret'] = h['close'].pct_change()
    h['tr'] = true_range(h)
    h['atr'] = h['tr'].rolling(14).mean()
    h['rango_pct'] = (h['high'] - h['low']) / h['close'] * 100
    H1[s] = h.dropna()
    print('  ' + s.ljust(10) + str(len(H1[s])).rjust(7) + ' velas H1')


# ================================================================
# 1. VOLATILIDAD: ¿se puede predecir cuanto se va a mover?
# ================================================================
print('\n' + '=' * 120)
print('1. PREDECIR VOLATILIDAD (no direccion): rango de la proxima hora')
print('=' * 120)
try:
    from sklearn.ensemble import GradientBoostingRegressor
    from sklearn.metrics import mean_absolute_error
    filas = []
    for s in SIMBOLOS:
        d = H1[s].copy()
        d['vol_1'] = d['rango_pct']
        d['vol_3'] = d['rango_pct'].rolling(3).mean()
        d['vol_24'] = d['rango_pct'].rolling(24).mean()
        d['vol_120'] = d['rango_pct'].rolling(120).mean()
        d['ret_abs'] = d['ret'].abs()
        d['vol_rel'] = d['vol_3'] / d['vol_24']
        d['objetivo'] = d['rango_pct'].shift(-1)
        X = ['vol_1', 'vol_3', 'vol_24', 'vol_120', 'ret_abs', 'vol_rel', 'h', 'dow']
        d = d.dropna(subset=X + ['objetivo'])
        tr = d[d.index < CORTE]; te = d[d.index >= CORTE]
        if len(tr) < 500 or len(te) < 200: continue
        m = GradientBoostingRegressor(max_depth=3, n_estimators=200, random_state=0)
        m.fit(tr[X], tr['objetivo'])
        pred = m.predict(te[X])
        # comparacion con lo mas simple: "manana como hoy" y "la media de 24h"
        mae_modelo = mean_absolute_error(te['objetivo'], pred)
        mae_ultima = mean_absolute_error(te['objetivo'], te['vol_1'])
        mae_media = mean_absolute_error(te['objetivo'], te['vol_24'])
        corr = float(np.corrcoef(pred, te['objetivo'])[0, 1])
        imp = pd.Series(m.feature_importances_, index=X).sort_values(ascending=False)
        filas.append(dict(instrumento=NOMBRE[s], error_modelo=round(mae_modelo, 4),
                          error_ultima_hora=round(mae_ultima, 4), error_media_24h=round(mae_media, 4),
                          mejora_pct=round((1 - mae_modelo / mae_media) * 100, 1),
                          correlacion=round(corr, 3), variable_top=imp.index[0]))
    T1 = pd.DataFrame(filas)
    print(T1.to_string(index=False))
    print('\n  error_* = error medio absoluto en el examen (semestre B). Menor es mejor.')
    print('  Si el modelo NO mejora a "la media de 24h", no aporta nada y se descarta.')
    print('  Una correlacion por encima de 0.5 ya es util para dimensionar posiciones.')
    T1.to_csv(os.path.join(OUT, '1_volatilidad.csv'), index=False)
except ImportError:
    print('scikit-learn no disponible')

# ================================================================
# 2. REGIMEN: rango o tendencia, y si sirve distinguirlos
# ================================================================
print('\n' + '=' * 120)
print('2. REGIMEN DEL DIA: ¿rango o tendencia? ¿cambia lo que funciona?')
print('=' * 120)
filas = []
for s in SIMBOLOS:
    d = H1[s].copy()
    # eficiencia de Kaufman: cuanto del recorrido se convierte en movimiento neto
    ventana = 24
    neto = (d['close'] - d['close'].shift(ventana)).abs()
    camino = d['close'].diff().abs().rolling(ventana).sum()
    d['eficiencia'] = neto / camino
    d['regimen'] = np.where(d['eficiencia'] > 0.35, 'tendencia',
                            np.where(d['eficiencia'] < 0.18, 'rango', 'mixto'))
    # que habria pasado con dos estrategias simples en cada regimen
    d['sig_tendencia'] = np.sign(d['close'] - d['close'].rolling(20).mean())
    media = d['close'].rolling(20).mean(); desv = d['close'].rolling(20).std()
    d['sig_rango'] = np.where(d['close'] < media - desv, 1, np.where(d['close'] > media + desv, -1, 0))
    d['ret_sig'] = d['ret'].shift(-1)
    for reg, g in d.dropna().groupby('regimen'):
        filas.append(dict(instrumento=NOMBRE[s], regimen=reg, horas=len(g),
                          pct_del_tiempo=round(len(g) / len(d.dropna()) * 100, 1),
                          seguir_tendencia=round(float((g['sig_tendencia'] * g['ret_sig']).mean() * 10000), 2),
                          operar_rango=round(float((g['sig_rango'] * g['ret_sig']).mean() * 10000), 2),
                          rango_medio_pct=round(float(g['rango_pct'].mean()), 3)))
T2 = pd.DataFrame(filas)
print(T2.to_string(index=False))
print('\n  seguir_tendencia y operar_rango estan en puntos basicos por hora (100 = 1%).')
print('  Si "seguir_tendencia" gana en regimen tendencia y "operar_rango" en regimen rango,')
print('  distinguir el regimen SI aporta, y el dashboard deberia mostrarlo.')
T2.to_csv(os.path.join(OUT, '2_regimen.csv'), index=False)

# ================================================================
# 3. EVENTOS: que pasa en las horas de datos macro
# ================================================================
print('\n' + '=' * 120)
print('3. ESTUDIO DE EVENTOS: las horas de datos de EE.UU. frente a una hora normal')
print('=' * 120)
VENTANAS = {'13:30 (datos macro)': 13, '15:00 (ISM, confianza)': 15,
            '15:30 miercoles (inventarios)': 1530, '19:00 (Fed)': 19}
m5_cache = {}
filas = []
for s in SIMBOLOS:
    d = cargar(s, 'M5').copy()
    d['uk'] = a_uk(d.index); d['h'] = d['uk'].dt.hour; d['m'] = d['uk'].dt.minute
    d['dow'] = d['uk'].dt.dayofweek; d['dia'] = d['uk'].dt.normalize()
    d['rango_pct'] = (d['high'] - d['low']) / d['close'] * 100
    m5_cache[s] = d
    normal = float(d['rango_pct'].mean())
    for nombre, clave in VENTANAS.items():
        if clave == 1530:
            v = d[(d['dow'] == 2) & (d['h'] == 15) & (d['m'] >= 30) & (d['m'] < 60)]
        else:
            v = d[(d['h'] == clave) & (d['m'] < 30)]
        if len(v) < 50: continue
        # movimiento en la hora siguiente al dato
        idx = v.index
        pos = d.index.get_indexer(idx)
        pos = pos[(pos > 0) & (pos + 12 < len(d))]
        mov = (d['close'].values[pos + 12] - d['close'].values[pos]) / d['close'].values[pos] * 100
        filas.append(dict(instrumento=NOMBRE[s], ventana=nombre, muestras=len(v),
                          rango_5min_pct=round(float(v['rango_pct'].mean()), 4),
                          veces_lo_normal=round(float(v['rango_pct'].mean()) / normal, 2),
                          mov_1h_medio=round(float(np.mean(mov)), 3),
                          mov_1h_absoluto=round(float(np.mean(np.abs(mov))), 3),
                          pct_al_alza=round(float((mov > 0).mean() * 100), 1)))
T3 = pd.DataFrame(filas)
print(T3.sort_values(['instrumento', 'veces_lo_normal'], ascending=[True, False]).to_string(index=False))
print('\n  veces_lo_normal por encima de 2 = esa media hora se mueve el doble que una normal: no operar antes.')
print('  pct_al_alza cerca de 50 confirma que el movimiento no tiene direccion predecible, solo tamano.')
T3.to_csv(os.path.join(OUT, '3_eventos.csv'), index=False)

# ================================================================
# 4. PARES: cointegracion y reversion a la media
# ================================================================
print('\n' + '=' * 120)
print('4. PARES: ¿que dos instrumentos se mueven juntos y su diferencia revierte?')
print('=' * 120)
try:
    from statsmodels.tsa.stattools import coint
    tiene_sm = True
except ImportError:
    tiene_sm = False
    print('statsmodels no disponible; se hace solo la parte de correlacion')

cierres = pd.DataFrame({s: H1[s]['close'] for s in SIMBOLOS}).dropna()
filas = []
for i, a in enumerate(SIMBOLOS):
    for b in SIMBOLOS[i + 1:]:
        x = cierres[a]; y = cierres[b]
        corr = float(np.corrcoef(x.pct_change().dropna(), y.pct_change().dropna())[0, 1])
        beta = float(np.polyfit(x, y, 1)[0])
        spread = y - beta * x
        z = (spread - spread.rolling(240).mean()) / spread.rolling(240).std()
        z = z.dropna()
        # ¿revierte? resultado de operar el spread cuando |z| > 2
        sig = np.where(z > 2, -1, np.where(z < -2, 1, 0))
        ret_spread = spread.pct_change().shift(-1).reindex(z.index).fillna(0)
        res = float((sig * ret_spread).mean() * 10000)
        p = float(coint(x, y)[1]) if tiene_sm else np.nan
        filas.append(dict(par=NOMBRE[a] + ' / ' + NOMBRE[b], correlacion=round(corr, 3),
                          p_cointegracion=round(p, 4) if p == p else None,
                          cointegrados=('si' if p == p and p < 0.05 else 'no'),
                          veces_z2=int((np.abs(z) > 2).sum()),
                          resultado_bp=round(res, 2)))
T4 = pd.DataFrame(filas).sort_values('correlacion', ascending=False)
print(T4.to_string(index=False))
print('\n  cointegrados = si su diferencia tiende a volver a la media (p por debajo de 0.05).')
print('  resultado_bp = puntos basicos por hora operando el spread cuando se separa 2 desviaciones.')
T4.to_csv(os.path.join(OUT, '4_pares.csv'), index=False)

# ================================================================
# 5. MONTE CARLO: probabilidad de ruina con tus reglas
# ================================================================
print('\n' + '=' * 120)
print('5. MONTE CARLO: con tus reglas de riesgo, ¿que puede pasar en 250 operaciones?')
print('=' * 120)


def monte_carlo(p_acierto, rr, riesgo, n=250, sims=5000, capital=CAPITAL, semilla=0):
    rng = np.random.default_rng(semilla)
    gana = rng.random((sims, n)) < p_acierto
    r = np.where(gana, rr, -1.0)
    eq = np.empty((sims, n + 1)); eq[:, 0] = capital
    for k in range(n):
        eq[:, k + 1] = eq[:, k] * (1 + r[:, k] * riesgo)
    fin = eq[:, -1]
    pico = np.maximum.accumulate(eq, axis=1)
    dd = ((eq - pico) / pico).min(axis=1)
    return dict(final_mediano=round(float(np.median(fin)), 2),
                peor_5pct=round(float(np.percentile(fin, 5)), 2),
                mejor_5pct=round(float(np.percentile(fin, 95)), 2),
                prob_perder_la_mitad=round(float((fin < capital / 2).mean() * 100), 1),
                prob_terminar_en_positivo=round(float((fin > capital).mean() * 100), 1),
                caida_maxima_mediana_pct=round(float(np.median(dd) * 100), 1),
                caida_maxima_peor_pct=round(float(np.percentile(dd, 5) * 100), 1))


filas = []
for p, rr, etiqueta in [(0.47, 1.0, 'tus numeros actuales (47%, 1:1)'),
                        (0.47, 1.5, 'mismo acierto con objetivo 1.5:1'),
                        (0.40, 2.0, 'menos aciertos, objetivo 2:1'),
                        (0.55, 1.0, 'si mejoras al 55% con 1:1')]:
    for riesgo in (0.005, 0.01, 0.02, 0.05):
        r = monte_carlo(p, rr, riesgo)
        filas.append(dict(escenario=etiqueta, riesgo_pct=round(riesgo * 100, 1), **r))
T5 = pd.DataFrame(filas)
print(T5.to_string(index=False))
print('\n  Lectura: con 47% de aciertos y objetivo 1:1 el sistema pierde dinero haga lo que haga el tamano;')
print('  lo que cambia el tamano es la VELOCIDAD de perderlo. Por eso importa mas el objetivo que el riesgo.')
T5.to_csv(os.path.join(OUT, '5_montecarlo.csv'), index=False)

# ---------- graficos ----------
fig, ax = plt.subplots(1, 3, figsize=(17, 4.5))
if len(T2):
    piv = T2.pivot_table(index='regimen', values=['seguir_tendencia', 'operar_rango'], aggfunc='mean')
    piv.plot(kind='bar', ax=ax[0]); ax[0].set_title('Resultado por regimen (bp/hora)'); ax[0].grid(alpha=0.3)
if len(T3):
    g = T3.groupby('ventana')['veces_lo_normal'].mean().sort_values()
    ax[1].barh(g.index, g.values, color='#dc2626'); ax[1].axvline(1, color='k', ls='--')
    ax[1].set_title('Cuanto se mueve cada ventana frente a lo normal'); ax[1].grid(alpha=0.3)
g5 = T5[T5['escenario'].str.startswith('tus')]
ax[2].plot(g5['riesgo_pct'], g5['prob_perder_la_mitad'], 'o-', color='#dc2626')
ax[2].set_xlabel('riesgo por operacion (%)'); ax[2].set_ylabel('prob. de perder la mitad (%)')
ax[2].set_title('Riesgo de ruina con tus numeros'); ax[2].grid(alpha=0.3)
plt.tight_layout(); plt.savefig(os.path.join(OUT, '6_investigacion.png'), dpi=110); plt.show()

print('\n' + '=' * 120); print('QUE LLEVAR AL DASHBOARD'); print('=' * 120)
print('  - Volatilidad: solo si el modelo mejora claramente a la media de 24 horas.')
print('  - Regimen: solo si las dos estrategias se comportan distinto en cada regimen.')
print('  - Eventos: la tabla de ventanas peligrosas se puede usar YA como aviso de no operar.')
print('  - Pares: solo los que salgan cointegrados con p por debajo de 0.05.')
print('  - Monte Carlo: util siempre, para fijar tamano con datos en vez de intuicion.')
print('\nResultados guardados en: ' + OUT)
