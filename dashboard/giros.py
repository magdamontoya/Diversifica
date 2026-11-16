# -*- coding: utf-8 -*-
# ================================================================
# GIROS.PY — el aviso de vuelta de tendencia
#
# Lo que el examen fuera de muestra dio para este detector:
#
#   bosque aleatorio, el 1% de avisos mas seguros
#   acierta el 56,4%  ·  mueve +0,2321 ATR  ·  captura el 56,9%
#   el azar: 50,8% · -0,0136 ATR · captura 51,2%
#
# Es un AVISO, no una señal de entrada. Captura 56,9% significa que
# llega algo antes de la mitad del movimiento, no en el extremo.
# Operarlo tal cual dio -0,53% en el periodo real medido con ticks.
#
# Lo que NO sobrevivio al examen y por eso no esta aqui:
#   el detector de 6 señales (50% de captura, igual que el azar)
#   el agotamiento de volumen (-0,1599 en el segundo semestre)
#   los patrones de vela (peor que el azar)
#
# Para entrenar el modelo:  python giros.py entrenar
# ================================================================

import os
import sys
import numpy as np
import pandas as pd

import analisis as A

CARPETA = os.environ.get('DIVERSIFICA_INFORMES', 'C:/diversifica/informes')
MODELO = os.path.join(CARPETA, 'modelo_giros.pkl')
HORIZONTE = 12          # 1 hora en velas de 5 minutos
ACIERTO_MEDIDO = 56.4   # lo que dio en datos que el modelo no vio
CAPTURA_MEDIDA = 56.9

COLUMNAS = ['rsi', 'bb_z', 'dist_vwap', 'atr_rel', 'vol_rel', 'flujo_dif', 'delta',
            'ret12', 'ret36', 'pos24', 'cuerpo', 'sombra_baja', 'sombra_alta',
            'eficiencia', 'pico_vol', 'hora', 'max30_vs_ant', 'min30_vs_ant']


def variables(d):
    """Las mismas 18 variables con las que se entreno el modelo."""
    c, hi, lo, op = d['close'], d['high'], d['low'], d['open']
    v = d['tick_volume'].astype(float)
    atr = A.true_range(d).rolling(14).mean()
    dl = c.diff()
    g = dl.where(dl > 0, 0).ewm(alpha=1 / 14, adjust=False).mean()
    p_ = (-dl.where(dl < 0, 0)).ewm(alpha=1 / 14, adjust=False).mean()
    m20 = c.rolling(20).mean(); s20 = c.rolling(20).std()
    rg = (hi - lo).replace(0, np.nan); cl = ((c - lo) / rg).fillna(0.5)
    uk = A.a_uk(d.index); dia = pd.DatetimeIndex(uk).normalize()
    tp = (hi + lo + c) / 3
    vwap = (tp * v).groupby(dia).cumsum() / v.groupby(dia).cumsum().replace(0, np.nan)
    X = pd.DataFrame(index=d.index)
    X['rsi'] = 100 - 100 / (1 + g / p_.replace(0, 1e-10))
    X['bb_z'] = (c - m20) / s20.replace(0, np.nan)
    X['dist_vwap'] = (c - vwap) / atr.replace(0, np.nan)
    X['atr_rel'] = atr / atr.rolling(288).mean()
    X['vol_rel'] = v / v.rolling(288).mean()
    X['flujo_dif'] = ((v * cl).rolling(3).sum() / v.rolling(3).sum().replace(0, np.nan) -
                      (v * cl).rolling(15).sum() / v.rolling(15).sum().replace(0, np.nan))
    X['delta'] = (v * (2 * cl - 1)).rolling(24).sum() / v.rolling(24).sum().replace(0, np.nan)
    X['ret12'] = c.pct_change(12) * 100
    X['ret36'] = c.pct_change(36) * 100
    X['pos24'] = ((c - lo.rolling(288).min()) /
                  (hi.rolling(288).max() - lo.rolling(288).min()).replace(0, np.nan))
    X['cuerpo'] = (c - op) / atr.replace(0, np.nan)
    X['sombra_baja'] = (np.minimum(c, op) - lo) / atr.replace(0, np.nan)
    X['sombra_alta'] = (hi - np.maximum(c, op)) / atr.replace(0, np.nan)
    neto = (c - c.shift(24)).abs(); camino = c.diff().abs().rolling(24).sum()
    X['eficiencia'] = neto / camino.replace(0, np.nan)
    X['pico_vol'] = (v.shift(3) / v.rolling(48).mean().shift(3)).fillna(1)
    X['hora'] = np.asarray(pd.DatetimeIndex(uk).hour)
    X['max30_vs_ant'] = (hi.rolling(6).max() - hi.rolling(6).max().shift(6)) / atr.replace(0, np.nan)
    X['min30_vs_ant'] = (lo.rolling(6).min() - lo.rolling(6).min().shift(6)) / atr.replace(0, np.nan)
    X['tendencia'] = np.sign(c - c.shift(24))
    X['atr'] = atr
    return X


def entrenar(dias=240, guardar=True):
    """Entrena con el historial de los 6 instrumentos y guarda el modelo."""
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.preprocessing import StandardScaler
    import pickle
    trozos = []
    for sim in A.INSTRUMENTOS:
        d = A.velas(sim, 'M5', min(dias * 288, 90000), cerradas=True)
        if len(d) < 2000:
            print('  ' + sim + ': pocas velas, se salta'); continue
        X = variables(d)
        c = d['close']
        atr = X['atr']
        fut = (c.shift(-HORIZONTE) - c) / atr.replace(0, np.nan)
        X['y'] = ((fut * -X['tendencia']) > 0.1).astype(int)
        X = X[X['tendencia'] != 0].dropna()
        trozos.append(X)
        print('  ' + sim.ljust(10) + str(len(X)).rjust(7) + ' filas')
    if not trozos:
        print('Sin datos suficientes.'); return None
    T = pd.concat(trozos)
    # el modelo se entrena con TODO menos el ultimo mes, que queda de examen
    corte = T.index.max() - pd.Timedelta(days=30)
    ENT = T[T.index < corte]; EX = T[T.index >= corte]
    if len(ENT) > 150000:
        ENT = ENT.iloc[np.linspace(0, len(ENT) - 1, 150000).astype(int)]
    print('\nEntrenando con ' + str(len(ENT)) + ' filas | examen con ' + str(len(EX)))
    esc = StandardScaler().fit(ENT[COLUMNAS].values)
    rf = RandomForestClassifier(n_estimators=200, max_depth=8, min_samples_leaf=100,
                                n_jobs=-1, random_state=0)
    rf.fit(esc.transform(ENT[COLUMNAS].values), ENT['y'].values)
    pr_ent = rf.predict_proba(esc.transform(ENT[COLUMNAS].values))[:, 1]
    umbral = float(np.percentile(pr_ent, 99))
    datos = dict(modelo=rf, escala=esc, umbral=umbral, columnas=COLUMNAS,
                 entrenado=pd.Timestamp.now())
    # medir en el mes de examen, que el modelo no vio
    if len(EX) > 500:
        pr_ex = rf.predict_proba(esc.transform(EX[COLUMNAS].values))[:, 1]
        m = pr_ex >= umbral
        if m.sum() > 20:
            ac = float((EX['y'].values[m]).mean() * 100)
            datos['acierto_examen'] = round(ac, 1)
            datos['avisos_examen'] = int(m.sum())
            print('Examen: ' + str(int(m.sum())) + ' avisos, acierto ' + str(round(ac, 1)) + '%')
    if guardar:
        os.makedirs(CARPETA, exist_ok=True)
        with open(MODELO, 'wb') as f:
            pickle.dump(datos, f)
        print('Modelo guardado en ' + MODELO)
    return datos


_CACHE = {}


def cargar():
    if 'datos' in _CACHE: return _CACHE['datos']
    if not os.path.exists(MODELO): return None
    try:
        import pickle
        with open(MODELO, 'rb') as f:
            _CACHE['datos'] = pickle.load(f)
        return _CACHE['datos']
    except Exception:
        return None


def aviso(sim):
    """¿Hay aviso de giro ahora mismo en este instrumento?"""
    datos = cargar()
    if datos is None: return None
    d = A.velas(sim, 'M5', 400, cerradas=True)
    if len(d) < 350: return None
    X = variables(d).dropna()
    if len(X) == 0: return None
    fila = X.iloc[[-1]]
    if float(fila['tendencia'].iloc[0]) == 0: return None
    try:
        pr = float(datos['modelo'].predict_proba(
            datos['escala'].transform(fila[datos['columnas']].values))[0, 1])
    except Exception:
        return None
    tend = int(fila['tendencia'].iloc[0])
    return dict(simbolo=sim, probabilidad=round(pr, 4), umbral=round(datos['umbral'], 4),
                hay_aviso=pr >= datos['umbral'],
                direccion='COMPRA' if tend < 0 else 'VENTA',
                tendencia_previa='ALCISTA' if tend > 0 else 'BAJISTA',
                confianza=round(min(pr / max(datos['umbral'], 1e-6), 2.0) * 50, 0),
                acierto_medido=datos.get('acierto_examen', ACIERTO_MEDIDO),
                entrenado=datos.get('entrenado'))


def avisos_todos():
    filas = []
    for sim in A.INSTRUMENTOS:
        a = aviso(sim)
        if a: filas.append(a)
    if not filas: return pd.DataFrame()
    return pd.DataFrame(filas).sort_values('probabilidad', ascending=False)


if __name__ == '__main__':
    A.conectar()
    if len(sys.argv) > 1 and sys.argv[1] == 'entrenar':
        dias = int(sys.argv[2]) if len(sys.argv) > 2 else 240
        entrenar(dias)
    else:
        print(avisos_todos().to_string(index=False))
