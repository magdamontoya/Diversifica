# -*- coding: utf-8 -*-
# ================================================================
# BACKTEST DE LAS ALERTAS DEL MONITOR (Google Colab)
#
# Reconstruye, vela a vela sobre 12 meses, las mismas alertas que muestra
# la pestana Oportunidades del dashboard:
#     nodo de volumen, squeeze M5, flujo extremo, extremo del rango,
#     ruptura de 3 horas
# y para cada una mide:
#     1. cuanto se movio el precio a su favor 15 y 60 minutos despues (en ATR)
#     2. el resultado de operarla con tu plan real: stop 1.5 ATR + spread,
#        objetivo en el siguiente nodo contrario (o 1:1), riesgo 1%
#     3. lo mismo con alertas AL AZAR a la misma hora y en la misma direccion
#
# Tambien comprueba si la NOTA de 0 a 100 sirve: si las alertas con mejor
# nota terminan mejor que las de nota baja.
#
# Necesita datos_backtest.zip en la raiz de tu Google Drive.
# Pega TODO en una celda de Colab y ejecutala (10-20 minutos).
# ================================================================

import os, json, zipfile, warnings
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
warnings.filterwarnings('ignore')
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40)

from google.colab import drive
drive.mount('/content/drive')

RAIZ = '/content/drive/MyDrive'
OUT = os.path.join(RAIZ, 'resultados_alertas')
os.makedirs(OUT, exist_ok=True)
zipfile.ZipFile(os.path.join(RAIZ, 'datos_backtest.zip')).extractall('/content/alertas')
DATA = None
for root, _, files in os.walk('/content/alertas'):
    if 'meta.json' in files: DATA = root; break
META = json.load(open(os.path.join(DATA, 'meta.json')))
SIMBOLOS = [s for s in ['XAUUSD', 'NAS100', 'US30', 'SpotBrent', 'BTCUSD'] if os.path.exists(os.path.join(DATA, s + '_M5.csv'))]
print('Instrumentos:', SIMBOLOS)

CAPITAL = 3600.0
RIESGO = 0.01
SL_MULT = 1.5
MAX_BARRAS = 288          # 24 horas en velas de 5 minutos
REVISION = {'15min': 3, '60min': 12}
CORTE = pd.Timestamp('2026-03-24')
SEMILLAS = 10
PASO = {'XAUUSD': 2.0, 'NAS100': 10.0, 'US30': 20.0, 'SpotBrent': 0.10, 'BTCUSD': 100.0}
PASO24 = {'XAUUSD': 5.0, 'NAS100': 25.0, 'US30': 50.0, 'SpotBrent': 0.25, 'BTCUSD': 200.0}
REDONDO = {'XAUUSD': 10.0, 'NAS100': 100.0, 'US30': 100.0, 'SpotBrent': 1.0, 'BTCUSD': 1000.0}


# ================================================================
# DATOS
# ================================================================
def cargar(sym, tf):
    d = pd.read_csv(os.path.join(DATA, sym + '_' + tf + '.csv'))
    d['time'] = pd.to_datetime(d['time'], unit='s')
    return d.set_index('time').sort_index()


def a_uk(idx):
    ny = (pd.DatetimeIndex(idx) - pd.Timedelta(hours=7)).tz_localize('America/New_York', ambiguous='NaT', nonexistent='shift_forward')
    return ny.tz_convert('Europe/London').tz_localize(None)


def true_range(d):
    c = d['close']
    return pd.concat([d['high'] - d['low'], (d['high'] - c.shift()).abs(), (d['low'] - c.shift()).abs()], axis=1).max(axis=1)


def linreg_fin(y, L):
    y = np.asarray(y, float); out = np.full(len(y), np.nan)
    if len(y) < L: return out
    w = np.lib.stride_tricks.sliding_window_view(y, L)
    x = np.arange(L); xm = x.mean(); xc = x - xm
    out[L - 1:] = w.mean(1) + (w @ xc) / (xc ** 2).sum() * (L - 1 - xm)
    return out


def squeeze(d, L=20):
    c = d['close']
    basis = c.rolling(L).mean(); dev = 2 * c.rolling(L).std(ddof=0)
    dk = true_range(d).rolling(L).mean()
    pt = pd.Series(np.select([dev <= dk, dev <= 1.5 * dk, dev <= 2 * dk], [3, 2, 1], 0), index=d.index).where(dk.notna())
    hh = d['high'].rolling(L).max(); ll = d['low'].rolling(L).min()
    m = pd.Series(linreg_fin((c - ((hh + ll) / 2 + basis) / 2).values, L), index=d.index)
    sube = m > m.shift()
    col = pd.Series(np.where(m > 0, np.where(sube, 'aqua', 'azul'), np.where(sube, 'amarilla', 'roja')), index=d.index).where(m.notna())
    return pt, col


def perfiles(m5, paso, win, cada):
    """Nodo comprador mas cercano por debajo y vendedor por encima, con su fuerza, y el POC."""
    h, l, c = m5['high'].values, m5['low'].values, m5['close'].values
    v = m5['tick_volume'].values.astype(float)
    rg = np.where(h > l, h - l, np.nan); cl = np.nan_to_num((c - l) / rg, nan=0.5)
    n = len(m5)
    out = {k: np.full(n, np.nan) for k in ('sop', 'sop_fz', 'res', 'res_fz', 'poc', 'sop_obj', 'res_obj')}
    for fin in range(win, n, cada):
        s = fin - win
        H, L, V, CL = h[s:fin], l[s:fin], v[s:fin], cl[s:fin]
        niveles = np.arange(np.floor(L.min() / paso) * paso, H.max() + paso, paso)
        if len(niveles) < 3 or len(niveles) > 3000: continue
        toca = (niveles[None, :] >= L[:, None]) & (niveles[None, :] <= H[:, None])
        cnt = toca.sum(1); cnt[cnt == 0] = 1
        rep = (V / cnt)[:, None] * toca
        tot = rep.sum(0)
        if tot.max() <= 0: continue
        neto = 2 * (rep * CL[:, None]).sum(0) - tot
        fz = tot / tot.max() * 100
        ii = np.arange(fin, min(fin + cada, n)); cc = c[ii - 1]
        out['poc'][ii] = niveles[tot.argmax()]
        fuertes = fz >= 50
        b = np.sort(niveles[fuertes & (neto > 0)]); bf = fz[fuertes & (neto > 0)][np.argsort(niveles[fuertes & (neto > 0)])]
        sv = np.sort(niveles[fuertes & (neto < 0)]); sf = fz[fuertes & (neto < 0)][np.argsort(niveles[fuertes & (neto < 0)])]
        if len(b):
            k = np.searchsorted(b, cc, 'right') - 1; ok = k >= 0
            out['sop'][ii[ok]] = b[k[ok]]; out['sop_fz'][ii[ok]] = bf[k[ok]]
            k2 = np.searchsorted(b, cc, 'left'); ok2 = k2 < len(b)          # nodo comprador por encima: objetivo de una venta
            out['sop_obj'][ii[ok2]] = b[k2[ok2]]
        if len(sv):
            k = np.searchsorted(sv, cc, 'left'); ok = k < len(sv)
            out['res'][ii[ok]] = sv[k[ok]]; out['res_fz'][ii[ok]] = sf[k[ok]]
            k2 = np.searchsorted(sv, cc, 'right') - 1; ok2 = k2 >= 0        # nodo vendedor por debajo: objetivo de una compra
            out['res_obj'][ii[ok2]] = sv[k2[ok2]]
    return pd.DataFrame(out, index=m5.index)


def construir(sym):
    m5, m15, h1, d1 = (cargar(sym, tf) for tf in ('M5', 'M15', 'H1', 'D1'))
    F = m5.copy()
    F['spr'] = F['spread'] * META[sym]['point']
    F['atr5'] = true_range(F).rolling(14).mean()
    rg = (F['high'] - F['low']).replace(0, np.nan)
    cl = ((F['close'] - F['low']) / rg).fillna(0.5)
    vol = F['tick_volume'].astype(float)
    F['flow5'] = (vol * cl).rolling(5).sum() / vol.rolling(5).sum()
    F['sq_pt'], F['sq_col'] = squeeze(F)
    hi24 = F['high'].rolling(288).max(); lo24 = F['low'].rolling(288).min()
    F['pos24'] = (F['close'] - lo24) / (hi24 - lo24).replace(0, np.nan) * 100
    F['hi24'] = hi24; F['lo24'] = lo24
    P = perfiles(F, PASO[sym], 48, 6)
    for c in P.columns: F[c] = P[c].values
    P24 = perfiles(F, PASO24[sym], 288, 12)
    F['sop24'] = P24['sop'].values; F['res24'] = P24['res'].values; F['poc24'] = P24['poc'].values

    def alinear(src, cols):
        return src[cols].shift(1).reindex(F.index, method='ffill')

    h1['rh'] = h1['high'].shift(1).rolling(3).max(); h1['rl'] = h1['low'].shift(1).rolling(3).min()
    h1['ema20'] = h1['close'].ewm(span=20, adjust=False).mean()
    h1['dir'] = np.select([(h1['close'] > h1['ema20']) & (h1['ema20'] > h1['ema20'].shift()),
                           (h1['close'] < h1['ema20']) & (h1['ema20'] < h1['ema20'].shift())], [1.0, -1.0], 0.0)
    A_ = alinear(h1, ['rh', 'rl', 'dir'])
    F['rh'] = A_['rh'].values; F['rl'] = A_['rl'].values; F['h1_dir'] = A_['dir'].values
    d1['s5'] = d1['close'].rolling(5).mean(); d1['s10'] = d1['close'].rolling(10).mean()
    d1['dir'] = np.select([(d1['close'] > d1['s5']) & (d1['close'] > d1['s10']),
                           (d1['close'] < d1['s5']) & (d1['close'] < d1['s10'])], [1.0, -1.0], 0.0)
    F['d1_dir'] = alinear(d1, ['dir'])['dir'].fillna(0).values
    F['plan'] = np.where((F['d1_dir'] == F['h1_dir']) & (F['d1_dir'] != 0), F['d1_dir'], 0)
    F['dia'] = F.index.normalize()
    tp_ = (F['high'] + F['low'] + F['close']) / 3
    F['vwap'] = (tp_ * vol).groupby(F['dia']).cumsum() / vol.groupby(F['dia']).cumsum()
    poc_dia = F.groupby('dia').apply(lambda g: g['poc'].iloc[-1] if len(g) else np.nan)
    F['poc_ayer'] = F['dia'].map(poc_dia.shift(1))
    F['hi_dia'] = F.groupby('dia')['high'].cummax(); F['lo_dia'] = F.groupby('dia')['low'].cummin()
    uk = a_uk(F.index)
    F['uk_h'] = np.asarray(uk.hour + uk.minute / 60, dtype=float)
    F['uk'] = uk
    return F.dropna(subset=['atr5', 'sq_col'])


# ================================================================
# ALERTAS (las mismas del dashboard)
# ================================================================
def borde(x):
    x = x.fillna(False).astype(bool)
    return x & ~x.shift(1, fill_value=False)


def confluencias(F, nivel, sym):
    tol = 0.25 * F['atr5']
    n = pd.Series(0, index=F.index)
    for col in ['sop24', 'res24', 'poc', 'poc24', 'poc_ayer', 'vwap', 'hi_dia', 'lo_dia', 'hi24', 'lo24']:
        n += ((nivel - F[col]).abs() <= tol).fillna(False).astype(int)
    paso = REDONDO[sym]
    n += ((nivel - (nivel / paso).round() * paso).abs() <= np.minimum(tol, paso * 0.15)).fillna(False).astype(int)
    return n.clip(0, 6)


def toques_previos(F, nivel):
    toca = ((F['low'] <= nivel) & (F['high'] >= nivel)).astype(int)
    return toca.rolling(288).sum().fillna(0)


def alertas_de(F, sym):
    a = []
    atr = F['atr5']

    def anadir(mask, tipo, direccion, nivel=None, fuerza=None, nota=None):
        m = borde(mask)
        if not m.any(): return
        idx = np.flatnonzero(m.values)
        d = pd.DataFrame(dict(i=idx, t=F.index.values[idx], tipo=tipo,
                              dir=(1 if direccion == 'COMPRA' else -1), simbolo=sym))
        d['precio'] = F['close'].values[idx]
        d['atr'] = atr.values[idx]
        d['plan'] = F['plan'].values[idx]
        d['uk_h'] = F['uk_h'].values[idx]
        d['nivel'] = nivel.values[idx] if nivel is not None else np.nan
        d['fuerza'] = fuerza.values[idx] if fuerza is not None else np.nan
        d['nota'] = nota.values[idx] if nota is not None else np.nan
        d['validada'] = (d['dir'] == d['plan']) & (d['tipo'] == 'Nodo de volumen')
        a.append(d)

    # 1. nodo de volumen
    for lado, nivel, fz, dirn in [('sop', F['sop'], F['sop_fz'], 'COMPRA'), ('res', F['res'], F['res_fz'], 'VENTA')]:
        cerca = (F['close'] - nivel).abs() <= 0.3 * atr
        cond = cerca & (fz >= 50) & nivel.notna()
        conf = confluencias(F, nivel, sym)
        toc = toques_previos(F, nivel)
        nota = (fz.clip(upper=100) * 0.40 + conf.clip(upper=4) * 10 - (toc > 12) * 8).clip(0, 100)
        anadir(cond, 'Nodo de volumen', dirn, nivel=nivel, fuerza=fz, nota=nota)
    # 2. squeeze M5
    anadir((F['sq_pt'] == 0) & (F['sq_col'] == 'aqua'), 'Squeeze M5', 'COMPRA')
    anadir((F['sq_pt'] == 0) & (F['sq_col'] == 'amarilla'), 'Squeeze M5', 'VENTA')
    # 3. flujo extremo (aproximado con el cierre dentro de la vela)
    anadir(F['flow5'] >= 0.62, 'Flujo extremo', 'COMPRA')
    anadir(F['flow5'] <= 0.38, 'Flujo extremo', 'VENTA')
    # 4. extremo del rango de 24 horas (alerta de no perseguir: direccion contraria)
    anadir(F['pos24'] >= 88, 'Extremo del rango', 'VENTA')
    anadir(F['pos24'] <= 12, 'Extremo del rango', 'COMPRA')
    # 5. ruptura de 3 horas con la tendencia a favor
    anadir((F['plan'] == 1) & (F['close'] > F['rh']), 'Ruptura 3h', 'COMPRA')
    anadir((F['plan'] == -1) & (F['close'] < F['rl']), 'Ruptura 3h', 'VENTA')
    return pd.concat(a, ignore_index=True) if a else pd.DataFrame()


# ================================================================
# RESULTADO DE CADA ALERTA
# ================================================================
def evaluar(F, al, sym):
    """Movimiento a favor a 15 y 60 minutos, y resultado de operarla con el plan."""
    o, h, l, c = F['open'].values, F['high'].values, F['low'].values, F['close'].values
    sp = F['spr'].values; n = len(F)
    res_obj = F['res_obj'].values; sop_obj = F['sop_obj'].values
    vp = META[sym]['tick_value'] / META[sym]['tick_size'] if META[sym].get('tick_size') else 1.0
    filas = []
    for _, a in al.iterrows():
        i = int(a['i']); d = int(a['dir']); atr = a['atr']
        if i + MAX_BARRAS >= n or not np.isfinite(atr) or atr <= 0: continue
        f = dict(a)
        for nombre, k in REVISION.items():
            f['mov_' + nombre] = round(d * (c[i + k] - c[i]) / atr, 3)
        e = i + 1
        dist = SL_MULT * atr + sp[e]
        ent = o[e] + sp[e] if d > 0 else o[e]
        sl = ent - d * dist
        obj = res_obj[i] if d > 0 else sop_obj[i]
        if np.isfinite(obj) and d * (obj - ent) >= 0.8 * dist:
            tp = ent + d * min(d * (obj - ent), 4 * dist); tipo_obj = 'nodo'
        else:
            tp = ent + d * dist; tipo_obj = '1:1'
        H, L, SP = h[e:e + MAX_BARRAS], l[e:e + MAX_BARRAS], sp[e:e + MAX_BARRAS]
        hs = (L <= sl) if d > 0 else (H + SP >= sl)
        ht = (H >= tp) if d > 0 else (L + SP <= tp)
        ks = int(np.argmax(hs)) if hs.any() else 10 ** 9
        kt = int(np.argmax(ht)) if ht.any() else 10 ** 9
        k = min(ks, kt)
        if k == 10 ** 9:
            k = MAX_BARRAS - 1; px = c[e + k] + (SP[k] if d < 0 else 0); motivo = 'tiempo'
        elif k == ks:
            px = min(sl, o[e + k]) if d > 0 else max(sl, o[e + k] + SP[k]); motivo = 'stop'
        else:
            px = tp; motivo = 'objetivo'
        f['R'] = round(d * (px - ent) / dist, 3)
        f['usd_1pct'] = round(f['R'] * CAPITAL * RIESGO, 2)
        f['minutos'] = (k + 1) * 5
        f['motivo'] = motivo; f['tipo_objetivo'] = tipo_obj
        f['coste_spread_pct'] = round(sp[e] / abs(tp - ent) * 100, 1) if tp != ent else None
        filas.append(f)
    return pd.DataFrame(filas)


def azar(F, al, sym, semilla):
    """Alertas falsas: mismas horas y misma mezcla de direcciones, momentos al azar."""
    rng = np.random.default_rng(semilla)
    val = F.index.size
    horas = al['uk_h'].values
    cand = np.flatnonzero(F['atr5'].notna().values)
    cand = cand[(cand > 300) & (cand < val - MAX_BARRAS - 1)]
    if len(cand) == 0 or len(al) == 0: return pd.DataFrame()
    pick = rng.choice(cand, min(len(al), len(cand)), replace=False)
    fake = pd.DataFrame(dict(i=pick, t=F.index.values[pick], tipo='AZAR',
                             dir=rng.choice(al['dir'].values, len(pick)), simbolo=sym))
    fake['precio'] = F['close'].values[pick]; fake['atr'] = F['atr5'].values[pick]
    fake['plan'] = F['plan'].values[pick]; fake['uk_h'] = F['uk_h'].values[pick]
    fake['nivel'] = np.nan; fake['fuerza'] = np.nan; fake['nota'] = np.nan; fake['validada'] = False
    return evaluar(F, fake, sym)


# ================================================================
# EJECUCION
# ================================================================
print('\nConstruyendo indicadores y perfiles (varios minutos)...')
TODO = []
AZARES = []
for s in SIMBOLOS:
    F = construir(s)
    al = alertas_de(F, s)
    print('  ' + s.ljust(10) + str(len(F)).rjust(7) + ' velas M5 | ' + str(len(al)).rjust(6) + ' alertas')
    if len(al) == 0: continue
    TODO.append(evaluar(F, al, s))
    for sd in range(SEMILLAS):
        z = azar(F, al, s, sd)
        if len(z): AZARES.append(z.assign(semilla=sd))
AL = pd.concat(TODO, ignore_index=True)
AZ = pd.concat(AZARES, ignore_index=True) if AZARES else pd.DataFrame()
AL['t'] = pd.to_datetime(AL['t'])
if len(AZ): AZ['t'] = pd.to_datetime(AZ['t'])
AL.to_csv(os.path.join(OUT, 'alertas_backtest.csv'), index=False)


def resumen(d, col):
    filas = []
    for k, g in d.groupby(col, observed=True):
        f = {col: k, 'alertas': len(g)}
        for nombre in REVISION:
            v = g['mov_' + nombre]
            f['a_favor_' + nombre + '_pct'] = round((v > 0).mean() * 100, 1)
            f['mov_' + nombre + '_atr'] = round(v.mean(), 3)
        f['aciertos_pct'] = round((g['R'] > 0).mean() * 100, 1)
        f['R_medio'] = round(g['R'].mean(), 3)
        f['usd_medio'] = round(g['usd_1pct'].mean(), 2)
        f['objetivo_pct'] = round((g['motivo'] == 'objetivo').mean() * 100, 1)
        f['spread_pct_medio'] = round(g['coste_spread_pct'].mean(), 1)
        filas.append(f)
    return pd.DataFrame(filas).sort_values('R_medio', ascending=False)


print('\n' + '=' * 140)
print('1. CADA TIPO DE ALERTA  (mov = movimiento medio a favor en ATR | R = resultado de operarla con el plan)')
print('=' * 140)
T1 = resumen(AL, 'tipo')
if len(AZ):
    z = AZ.copy(); z['tipo'] = 'AZAR (media de ' + str(SEMILLAS) + ')'
    T1 = pd.concat([T1, resumen(z, 'tipo')], ignore_index=True)
print(T1.to_string(index=False))
T1.to_csv(os.path.join(OUT, '1_por_tipo.csv'), index=False)

print('\n' + '=' * 140)
print('2. LAS VALIDADAS (nodo de volumen a favor de la direccion del dia) FRENTE AL RESTO')
print('=' * 140)
AL['grupo'] = np.where(AL['validada'], 'validadas', np.where(AL['tipo'] == 'Nodo de volumen', 'nodo sin plan', 'otras'))
print(resumen(AL, 'grupo').to_string(index=False))

print('\n' + '=' * 140)
print('3. ¿SIRVE LA NOTA DE 0 A 100?')
print('=' * 140)
nodos = AL[AL['tipo'] == 'Nodo de volumen'].copy()
if len(nodos):
    nodos['nota_grupo'] = pd.cut(nodos['nota'], [0, 40, 55, 70, 100], labels=['0-40', '40-55', '55-70', '70-100'])
    print(resumen(nodos, 'nota_grupo').to_string(index=False))
    print('\nSi el R medio sube con la nota, la nota sirve para ordenar las alertas. Si no, hay que revisarla.')

print('\n' + '=' * 140)
print('4. POR INSTRUMENTO Y POR HORA')
print('=' * 140)
print(resumen(AL, 'simbolo').to_string(index=False))
AL['franja'] = pd.cut(AL['uk_h'], [0, 8, 10, 13, 16, 19, 22, 24],
                      labels=['0-8', '8-10', '10-13', '13-16', '16-19', '19-22', '22-24'])
print('\n' + resumen(AL, 'franja').to_string(index=False))

print('\n' + '=' * 140)
print('5. LOS DOS SEMESTRES POR SEPARADO (el segundo funciona como examen)')
print('=' * 140)
AL['semestre'] = np.where(AL['t'] < CORTE, 'A (sep25-mar26)', 'B (mar-sep26)')
for sem, g in AL.groupby('semestre'):
    print('\n' + sem)
    print(resumen(g, 'tipo').to_string(index=False))

# ---------- grafico ----------
fig, ax = plt.subplots(1, 2, figsize=(14, 5))
t = resumen(AL, 'tipo')
ax[0].barh(t['tipo'], t['R_medio'], color=['#16a34a' if v >= 0 else '#dc2626' for v in t['R_medio']])
if len(AZ): ax[0].axvline(AZ['R'].mean(), color='k', ls='--', lw=1, label='azar')
ax[0].set_title('Resultado medio por tipo de alerta (en R)'); ax[0].legend(); ax[0].grid(alpha=0.3)
if len(nodos):
    g = resumen(nodos, 'nota_grupo')
    ax[1].bar(g['nota_grupo'].astype(str), g['R_medio'], color='#2563eb')
    ax[1].set_title('Resultado medio segun la nota del nivel'); ax[1].grid(alpha=0.3)
plt.tight_layout(); plt.savefig(os.path.join(OUT, '6_alertas.png'), dpi=110); plt.show()

# ---------- conclusion ----------
print('\n' + '=' * 140); print('CONCLUSION'); print('=' * 140)
base = AZ['R'].mean() if len(AZ) else 0
for _, r in resumen(AL, 'tipo').iterrows():
    veredicto = 'APORTA' if (r['R_medio'] > base and r['R_medio'] > 0) else 'no se distingue del azar'
    print(('  ' + str(r['tipo'])).ljust(28) + str(r['alertas']).rjust(7) + ' alertas | R medio ' +
          str(r['R_medio']).rjust(7) + ' | ' + veredicto)
print('\n  Azar: R medio ' + str(round(base, 3)) + ' con ' + str(len(AZ)) + ' alertas simuladas.')
print('  Recuerda: el flujo aqui es una aproximacion con velas; en vivo se calcula con ticks, asi que esa fila')
print('  es orientativa. Lo demas se reproduce igual que en el dashboard.')
print('\nResultados guardados en: ' + OUT)
