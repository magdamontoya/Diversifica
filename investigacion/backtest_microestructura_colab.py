# -*- coding: utf-8 -*-
# ================================================================
# MICROESTRUCTURA — siete estrategias sobre ticks reales
#
# Con el libro sintetico reconstruido desde tus ticks (BBO, velocidad,
# desequilibrio, tiempo en cada precio) prueba siete ideas y las compara
# con entradas AL AZAR. Solo lo que supere al azar merece construirse.
#
#   1. Spread que se ensancha de golpe
#   2. Velocidad de cotizacion disparada
#   3. Desequilibrio bid/ask extremo
#   4. Reversion tras N ticks seguidos en la misma direccion
#   5. Rebote en los niveles donde el bid paso mas tiempo
#   6. Absorcion: mucha actividad con el precio quieto
#   7. El coste real del spread, medido tick a tick
#
# Necesita datos_ticks.zip en la raiz de tu Google Drive.
# Pega TODO en una celda de Colab (10-25 minutos segun cuantos dias).
# ================================================================

import os, json, zipfile, warnings
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
warnings.filterwarnings('ignore')
pd.set_option('display.width', 230); pd.set_option('display.max_columns', 30)

from google.colab import drive
drive.mount('/content/drive')

RAIZ = '/content/drive/MyDrive'
OUT = os.path.join(RAIZ, 'resultados_microestructura')
os.makedirs(OUT, exist_ok=True)
zipfile.ZipFile(os.path.join(RAIZ, 'datos_ticks.zip')).extractall('/content/ticks')
DIR = '/content/ticks'
META = json.load(open(os.path.join(DIR, 'meta_ticks.json')))
NOMBRE = {'XAUUSD': 'Oro', 'NAS100': 'Nasdaq', 'US30': 'Dow', 'SpotBrent': 'Brent',
          'BTCUSD': 'Bitcoin', 'ETHUSD': 'Ethereum'}
SIMBOLOS = [s for s in META if os.path.exists(os.path.join(DIR, s + '_ticks.parquet'))
            or os.path.exists(os.path.join(DIR, s + '_ticks.csv.gz'))]
print('Instrumentos:', SIMBOLOS)
print('Si alguna estrategia no aparece en los resultados, es que no llego a dispararse ni una vez:')
print('eso tambien es informacion — la condicion no se da en tus datos.')

HORIZONTES = [50, 200, 1000]     # en ticks: muy corto, corto y medio
SEMILLAS = 5


def cargar(s):
    p = os.path.join(DIR, s + '_ticks.parquet')
    d = pd.read_parquet(p) if os.path.exists(p) else pd.read_csv(os.path.join(DIR, s + '_ticks.csv.gz'))
    d = d.sort_values('time_msc').reset_index(drop=True)
    d['mid'] = (d['bid'] + d['ask']) / 2
    d['spread'] = d['ask'] - d['bid']
    return d


def evaluar(d, idx, direccion, nombre, sim, coste_spread=True):
    """Que gana o pierde cada senal a distintos horizontes, en unidades de spread."""
    mid = d['mid'].values; spr = d['spread'].values
    n = len(d)
    filas = []
    for h in HORIZONTES:
        ii = idx[(idx + h) < n]
        if len(ii) < 30: continue
        dr = direccion[:len(idx)][(idx + h) < n] if hasattr(direccion, '__len__') else np.full(len(ii), direccion)
        mov = (mid[ii + h] - mid[ii]) * dr
        coste = spr[ii] if coste_spread else 0
        neto = mov - coste
        filas.append(dict(estrategia=nombre, instrumento=NOMBRE.get(sim, sim), horizonte=str(h) + ' ticks',
                          senales=len(ii),
                          mov_bruto_en_spreads=round(float((mov / spr[ii]).mean()), 3),
                          neto_en_spreads=round(float((neto / spr[ii]).mean()), 3),
                          a_favor_pct=round(float((mov > 0).mean() * 100), 1),
                          gana_tras_coste_pct=round(float((neto > 0).mean() * 100), 1)))
    return filas


def azar(d, cuantas, sim, semilla=0):
    rng = np.random.default_rng(semilla)
    n = len(d)
    idx = rng.integers(1000, n - max(HORIZONTES) - 1, min(cuantas, 20000))
    dr = rng.choice([1, -1], len(idx))
    return evaluar(d, idx, dr, 'AZAR', sim)


TODO = []
LIBRO = {}
for sim in SIMBOLOS:
    d = cargar(sim)
    if len(d) < 50000:
        print('  ' + sim + ': solo ' + str(len(d)) + ' ticks, se salta'); continue
    print('  ' + sim.ljust(10) + str(len(d)).rjust(10) + ' ticks')
    mid = d['mid'].values; bid = d['bid'].values; ask = d['ask'].values
    spr = d['spread'].values; t = d['time_msc'].values

    # --- LIBRO SINTETICO ---
    dm = np.r_[0, np.diff(mid)]
    signo = np.sign(dm)
    dbid = np.r_[0, np.diff(bid)]; dask = np.r_[0, np.diff(ask)]
    ventana = 200
    s_med = pd.Series(spr).rolling(ventana).median().values
    velocidad = 1000.0 / np.maximum(pd.Series(t).diff().rolling(50).mean().values, 1)     # ticks por segundo
    vel_med = pd.Series(velocidad).rolling(2000).median().values
    # desequilibrio: cuanto se mueve el bid frente al ask
    sube_bid = pd.Series((dbid > 0).astype(float)).rolling(100).sum().values
    baja_ask = pd.Series((dask < 0).astype(float)).rolling(100).sum().values
    deseq = (sube_bid - baja_ask) / np.maximum(sube_bid + baja_ask, 1)
    # rachas de ticks en la misma direccion
    racha = np.zeros(len(d)); r = 0
    for i in range(1, len(d)):
        r = r + 1 if signo[i] == signo[i - 1] and signo[i] != 0 else (1 if signo[i] != 0 else 0)
        racha[i] = r * (signo[i] if signo[i] != 0 else 0)
    # movimiento del mid en las ultimas 200 actualizaciones
    mov200 = pd.Series(mid).diff(200).values

    # ---------- 1. SPREAD QUE SE ENSANCHA ----------
    m = (spr > 2.0 * s_med) & np.isfinite(s_med)
    idx = np.flatnonzero(m)
    idx = idx[idx > 2000]
    if len(idx) > 30:
        TODO += evaluar(d, idx, np.sign(mov200[idx]), '1. spread se ensancha (a favor del ultimo movimiento)', sim)
        TODO += evaluar(d, idx, -np.sign(mov200[idx]), '1b. spread se ensancha (en contra)', sim)

    # ---------- 2. VELOCIDAD DISPARADA ----------
    m = (velocidad > 2.5 * vel_med) & np.isfinite(vel_med)
    idx = np.flatnonzero(m); idx = idx[idx > 2000]
    if len(idx) > 30:
        TODO += evaluar(d, idx, np.sign(mov200[idx]), '2. velocidad disparada (a favor)', sim)
        TODO += evaluar(d, idx, -np.sign(mov200[idx]), '2b. velocidad disparada (en contra)', sim)

    # ---------- 3. DESEQUILIBRIO BID/ASK ----------
    idx = np.flatnonzero(deseq > 0.25); idx = idx[idx > 2000]
    if len(idx) > 30: TODO += evaluar(d, idx, 1, '3. desequilibrio comprador -> compra', sim)
    idx = np.flatnonzero(deseq < -0.25); idx = idx[idx > 2000]
    if len(idx) > 30: TODO += evaluar(d, idx, -1, '3. desequilibrio vendedor -> venta', sim)

    # ---------- 4. REVERSION TRAS RACHA ----------
    for k in (8, 15):
        idx = np.flatnonzero(np.abs(racha) >= k); idx = idx[idx > 2000]
        if len(idx) > 30:
            TODO += evaluar(d, idx, -np.sign(racha[idx]), '4. reversion tras ' + str(k) + ' ticks seguidos', sim)
            TODO += evaluar(d, idx, np.sign(racha[idx]), '4b. continuacion tras ' + str(k) + ' ticks', sim)

    # ---------- 5. NIVELES DONDE EL BID PASO MAS TIEMPO ----------
    paso = max(META[sim]['point'] * 10, (np.nanmax(bid) - np.nanmin(bid)) / 4000)
    nivel = np.round(bid / paso) * paso
    tiempo = pd.Series(np.r_[np.diff(t), 0]).groupby(nivel).transform('sum').values
    umbral = np.nanpercentile(tiempo, 97)
    llega = (tiempo > umbral) & (np.abs(np.r_[0, np.diff(nivel)]) > 0)
    idx = np.flatnonzero(llega); idx = idx[idx > 2000]
    if len(idx) > 30:
        TODO += evaluar(d, idx, -np.sign(mov200[idx]), '5. rebote en nivel con mas tiempo de bid', sim)

    # ---------- 6. ABSORCION ----------
    m = (velocidad > 2 * vel_med) & (np.abs(mov200) < 0.5 * pd.Series(np.abs(mov200)).rolling(2000).median().values)
    idx = np.flatnonzero(m & np.isfinite(vel_med)); idx = idx[idx > 2000]
    if len(idx) > 30:
        TODO += evaluar(d, idx, np.sign(deseq[idx]), '6. absorcion (a favor del desequilibrio)', sim)

    # ---------- AZAR ----------
    for sd in range(SEMILLAS):
        TODO += azar(d, 5000, sim, sd)

    # guardar el libro para el resumen
    LIBRO[sim] = dict(ticks=len(d), spread_mediano=float(np.nanmedian(spr)),
                      spread_pct=float(np.nanmedian(spr / mid) * 100),
                      ticks_por_segundo=float(np.nanmedian(velocidad)),
                      pct_sin_cambio=float((signo == 0).mean() * 100))

R = pd.DataFrame(TODO)
R.to_csv(os.path.join(OUT, 'microestructura_detalle.csv'), index=False)

print('\n' + '=' * 130)
print('7. EL LIBRO SINTETICO: como se comporta cada instrumento tick a tick')
print('=' * 130)
L = pd.DataFrame(LIBRO).T.round(4)
L.index = [NOMBRE.get(i, i) for i in L.index]
print(L.to_string())
print('\n  pct_sin_cambio = porcentaje de ticks donde el precio medio no se movio (solo cambio el spread).')
print('  Cuanto mayor, mas "ruido" y menos informacion por tick.')

print('\n' + '=' * 130)
print('RESULTADO POR ESTRATEGIA (media de los instrumentos) — en multiplos del spread')
print('=' * 130)
G = R.groupby(['estrategia', 'horizonte']).agg(
    senales=('senales', 'sum'),
    mov_bruto=('mov_bruto_en_spreads', 'mean'),
    neto=('neto_en_spreads', 'mean'),
    a_favor_pct=('a_favor_pct', 'mean'),
    gana_tras_coste_pct=('gana_tras_coste_pct', 'mean')).round(3).reset_index()
base = G[G['estrategia'] == 'AZAR'].set_index('horizonte')['neto'].to_dict()
G['azar_mismo_horizonte'] = G['horizonte'].map(base).round(3)
G['supera_al_azar'] = np.where(G['neto'] > G['azar_mismo_horizonte'], 'SI', 'no')
print(G.sort_values('neto', ascending=False).to_string(index=False))

print('\n' + '=' * 130)
print('LAS QUE SUPERAN AL AZAR, POR INSTRUMENTO')
print('=' * 130)
azar_sim = R[R['estrategia'] == 'AZAR'].groupby(['instrumento', 'horizonte'])['neto_en_spreads'].mean()
X = R[R['estrategia'] != 'AZAR'].copy()
X['azar'] = X.set_index(['instrumento', 'horizonte']).index.map(azar_sim)
X['supera'] = X['neto_en_spreads'] > X['azar']
ganadoras = X[X['supera'] & (X['neto_en_spreads'] > 0)].sort_values('neto_en_spreads', ascending=False)
if len(ganadoras):
    print(ganadoras[['estrategia', 'instrumento', 'horizonte', 'senales', 'neto_en_spreads',
                     'azar', 'gana_tras_coste_pct']].head(20).to_string(index=False))
else:
    print('  NINGUNA estrategia supera al azar despues del coste del spread.')
    print('  Eso significa que el libro sintetico no aporta ventaja operable, y no merece construirse.')

# ---------- grafico ----------
try:
    fig, ax = plt.subplots(figsize=(13, 5))
    g = G[G['horizonte'] == '200 ticks'].sort_values('neto')
    col = ['#16a34a' if v > 0 else '#dc2626' for v in g['neto']]
    ax.barh(g['estrategia'], g['neto'], color=col)
    ax.axvline(base.get('200 ticks', 0), color='k', ls='--', lw=1, label='azar')
    ax.set_xlabel('resultado neto en multiplos del spread'); ax.legend(); ax.grid(alpha=0.3)
    ax.set_title('Estrategias de microestructura a 200 ticks')
    plt.tight_layout(); plt.savefig(os.path.join(OUT, 'microestructura.png'), dpi=110); plt.show()
except Exception:
    pass

print('\n' + '=' * 130); print('COMO LEERLO'); print('=' * 130)
print('  neto_en_spreads = cuantos spreads ganas o pierdes de media DESPUES de pagar el spread.')
print('  Por encima de 0 significa que la senal paga su propio coste. Por debajo, no.')
print('  a_favor_pct por encima de 55 con neto positivo es lo minimo para considerarla.')
print('  Y tiene que superar al azar del MISMO horizonte, no al de otro.')
print('\nResultados en: ' + OUT)
