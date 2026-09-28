# -*- coding: utf-8 -*-
# ================================================================
# NIVELES.PY — validar un soporte o una resistencia
#
#   Historial:   cuantas veces se ha tocado hoy y en 24 horas, y cuantas
#                veces rebotó frente a cuantas se rompió
#   Confluencia: cuantas fuentes distintas marcan ese mismo precio
#                (nodo 4h, nodo 24h, POC, POC de ayer, VWAP, maximo/minimo
#                del dia, numero redondo)
#   Nota 0-100:  fuerza + confluencia + historial, para ordenar por calidad
#   Tasa de rebote: con los ultimos meses, que porcentaje de los nodos de
#                cada fuerza aguantó. Convierte tus niveles en probabilidades.
# ================================================================

import numpy as np
import pandas as pd

import analisis as A

REDONDOS = {'XAUUSD': 10.0, 'NAS100': 100.0, 'US30': 100.0, 'SpotBrent': 1.0, 'BTCUSD': 1000.0, 'ETHUSD': 100.0}
VENTANA_RESULTADO = 12          # velas M5 que se miran despues de un toque (1 hora)


def _atr5(sim, n=60):
    d = A.velas(sim, 'M5', n, cerradas=True)
    return (float(A.true_range(d).rolling(14).mean().iloc[-1]), d) if len(d) > 20 else (None, d)


def _clasificar(m5, i, nivel, atr, soporte):
    """Que hizo el precio en la hora siguiente a tocar el nivel."""
    fin = min(i + 1 + VENTANA_RESULTADO, len(m5))
    if fin <= i + 1:
        return 'en curso'
    x = m5.iloc[i + 1:fin]
    if soporte:
        if float(x['close'].min()) < nivel - 0.3 * atr: return 'roto'
        if float(x['high'].max()) > nivel + 0.5 * atr: return 'rebote'
    else:
        if float(x['close'].max()) > nivel + 0.3 * atr: return 'roto'
        if float(x['low'].min()) < nivel - 0.5 * atr: return 'rebote'
    return 'sin resolver'


def historial_nivel(sim, nivel, soporte, atr=None, velas=None):
    """Toques de hoy y de las ultimas 24 horas, con su resultado."""
    if atr is None or velas is None:
        atr, velas = _atr5(sim, 300)
    if atr is None or len(velas) < 30:
        return dict(toques_24h=0, toques_hoy=0, rebotes=0, roturas=0)
    m5 = A.velas(sim, 'M5', 300, cerradas=True)
    if len(m5) == 0:
        return dict(toques_24h=0, toques_hoy=0, rebotes=0, roturas=0)
    toca = (m5['low'] <= nivel) & (m5['high'] >= nivel)
    idx = np.flatnonzero(toca.values)
    grupos, ultimo = [], -99
    for i in idx:                                   # velas seguidas = un solo toque
        if i - ultimo > 3:
            grupos.append(i)
        ultimo = i
    hoy = pd.Timestamp(A.a_uk(m5.index)[-1]).normalize()
    rebotes = roturas = hoy_n = 0
    for i in grupos:
        r = _clasificar(m5, i, nivel, atr, soporte)
        if r == 'rebote': rebotes += 1
        elif r == 'roto': roturas += 1
        if pd.Timestamp(A.a_uk(m5.index[[i]])[0]).normalize() == hoy: hoy_n += 1
    return dict(toques_24h=len(grupos), toques_hoy=hoy_n, rebotes=rebotes, roturas=roturas)


def confluencia(sim, an, nivel, atr):
    """Que otras referencias coinciden con ese precio."""
    if atr is None or not np.isfinite(nivel):
        return [], 0
    tol = 0.25 * atr
    fuentes = ['nodo 4h']
    cerca = lambda x: x is not None and np.isfinite(x) and abs(x - nivel) <= tol
    pf15 = an.get('perfil_m15')
    if pf15 is not None and len(pf15):
        v = pf15[(pf15['fuerza'] >= 50) & (abs(pf15['nivel'] - nivel) <= tol)]
        if len(v): fuentes.append('nodo 24h')
    if cerca(an.get('poc_m5')): fuentes.append('POC 4h')
    if cerca(an.get('poc_m15')): fuentes.append('POC 24h')
    m15 = A.velas(sim, 'M15', 200, cerradas=True)
    if len(m15) > 50:
        dias = m15.index.normalize()
        prev = sorted(set(dias))[-2] if len(set(dias)) > 1 else None
        if prev is not None:
            g = m15[dias == prev]
            pf, poc_ayer = A.perfil(g, A.INSTRUMENTOS[sim]['paso_m15'])
            if cerca(poc_ayer): fuentes.append('POC de ayer')
    m5 = A.velas(sim, 'M5', 288)
    if len(m5) > 20:
        v = m5['tick_volume'].astype(float)
        tp = (m5['high'] + m5['low'] + m5['close']) / 3
        hoy = m5[A.a_uk(m5.index).normalize() == pd.Timestamp(A.a_uk(m5.index)[-1]).normalize()]
        if len(hoy) > 3:
            vh = hoy['tick_volume'].astype(float)
            vwap = float(((hoy['high'] + hoy['low'] + hoy['close']) / 3 * vh).sum() / vh.sum())
            if cerca(vwap): fuentes.append('VWAP del dia')
            if cerca(float(hoy['high'].max())): fuentes.append('maximo del dia')
            if cerca(float(hoy['low'].min())): fuentes.append('minimo del dia')
        if cerca(float(m5['high'].max())): fuentes.append('maximo 24h')
        if cerca(float(m5['low'].min())): fuentes.append('minimo 24h')
    paso = REDONDOS.get(sim)
    if paso and abs(nivel - round(nivel / paso) * paso) <= min(tol, paso * 0.15):
        fuentes.append('numero redondo')
    return fuentes, len(fuentes)


def nota(fuerza, n_confluencias, hist, tasa_hist=None):
    """Nota de 0 a 100 del nivel: fuerza, confluencia, historial y tasa historica."""
    p = 0.0
    p += min(float(fuerza), 100) * 0.40                              # fuerza del nodo
    p += min(n_confluencias, 4) * 10                                 # hasta 40 puntos
    tocado = hist['rebotes'] + hist['roturas']
    if tocado:
        p += (hist['rebotes'] / tocado) * 15                         # aguantó antes
        if hist['roturas'] > hist['rebotes']: p -= 10
    if tasa_hist is not None:
        p += (tasa_hist - 50) * 0.1                                  # +-5 puntos
    if hist['toques_hoy'] >= 4:
        p -= 8                                                       # nivel muy castigado
    return int(max(0, min(100, round(p))))


# ================================================================
# TASA DE REBOTE HISTORICA
# ================================================================
def tasa_rebote(sim, dias=90, cada=12):
    """Con los ultimos meses: de cada 100 toques a un nodo, cuantos rebotaron."""
    n = int(dias * 24 * 12)
    m5 = A.velas(sim, 'M5', min(n, 60000), cerradas=True)
    if len(m5) < 2000:
        return pd.DataFrame()
    atr = A.true_range(m5).rolling(14).mean()
    paso = A.INSTRUMENTOS[sim]['paso_m5']
    filas = []
    for fin in range(288, len(m5) - VENTANA_RESULTADO - 1, cada):
        ven = m5.iloc[fin - 48:fin]
        pf, _ = A.perfil(ven, paso)
        if len(pf) == 0: continue
        a = float(atr.iloc[fin - 1])
        if not np.isfinite(a) or a <= 0: continue
        sig = m5.iloc[fin:fin + cada]
        for _, nv in pf[pf['fuerza'] >= 50].iterrows():
            nivel = nv['nivel']; soporte = nv['neto'] > 0
            toca = (sig['low'] <= nivel) & (sig['high'] >= nivel)
            if not toca.any(): continue
            i = fin + int(np.flatnonzero(toca.values)[0])
            r = _clasificar(m5, i, nivel, a, soporte)
            if r in ('rebote', 'roto'):
                filas.append(dict(fuerza=nv['fuerza'], tipo='soporte' if soporte else 'resistencia', resultado=r))
    if not filas:
        return pd.DataFrame()
    d = pd.DataFrame(filas)
    d['grupo'] = pd.cut(d['fuerza'], [49, 70, 90, 101], labels=['50-70%', '70-90%', '90-100%'])
    out = d.groupby(['tipo', 'grupo'], observed=True)['resultado'].agg(
        toques='size', rebotes=lambda x: int((x == 'rebote').sum())).reset_index()
    out['rebote_pct'] = (out['rebotes'] / out['toques'] * 100).round(1)
    out['instrumento'] = A.INSTRUMENTOS[sim]['nombre']
    return out[['instrumento', 'tipo', 'grupo', 'toques', 'rebotes', 'rebote_pct']]


def tasa_rebote_todos(dias=90):
    partes = [tasa_rebote(s, dias) for s in A.INSTRUMENTOS]
    partes = [p for p in partes if len(p)]
    return pd.concat(partes, ignore_index=True) if partes else pd.DataFrame()


def tasa_para(tabla, sim, fuerza, soporte):
    if tabla is None or len(tabla) == 0: return None
    g = '50-70%' if fuerza < 70 else ('70-90%' if fuerza < 90 else '90-100%')
    x = tabla[(tabla['instrumento'] == A.INSTRUMENTOS[sim]['nombre']) &
              (tabla['tipo'] == ('soporte' if soporte else 'resistencia')) & (tabla['grupo'].astype(str) == g)]
    return float(x['rebote_pct'].iloc[0]) if len(x) else None
