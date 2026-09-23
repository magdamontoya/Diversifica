# -*- coding: utf-8 -*-
# ================================================================
# CONTEXTO.PY — lo que rodea a cada alerta
#
#   Ticks:     actividad, presion compradora por ventanas, delta acumulado
#              y perfil de volumen construido con ticks reales
#   Volumen:   si esta hora se esta operando mas o menos de lo normal
#   Noticias:  tono de los titulares de las ultimas horas por instrumento
#   Situacion: los 5 instrumentos en una tabla, para ver cual esta mas cerca
#              de dar una oportunidad aunque todavia no haya alerta
# ================================================================

from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import pytz
import MetaTrader5 as mt5

import analisis as A

try:
    import noticias as N
except Exception:
    N = None


# ================================================================
# TICKS
# ================================================================
def _ticks(sim, minutos):
    t = A.tick(sim)
    if t is None:
        return None, None
    ult = t['time']
    with A.LOCK:
        tk = mt5.copy_ticks_range(sim, datetime.fromtimestamp(ult - 60 * minutos - 5, tz=pytz.UTC),
                                  datetime.fromtimestamp(ult + 1, tz=pytz.UTC), mt5.COPY_TICKS_ALL)
    if tk is None or len(tk) < 10:
        return None, ult
    return pd.DataFrame(tk), ult


def analisis_ticks(sim, ventanas=(3, 5, 10, 15), referencia=120):
    """Actividad y presion compradora, con la actividad comparada con las ultimas 2 horas."""
    df, ult = _ticks(sim, referencia)
    if df is None:
        return None
    bid = df['bid'].values; tt = df['time'].values
    d = np.sign(np.diff(bid)); tt = tt[1:]
    filas = []
    for v in ventanas:
        m = tt > ult - 60 * v
        up = int((d[m] > 0).sum()); dn = int((d[m] < 0).sum()); n = int(m.sum())
        filas.append(dict(ventana=str(v) + ' min', ticks=n, por_minuto=round(n / v, 1),
                          compras=up, ventas=dn, neto=up - dn,
                          pct_compra=round(up / (up + dn) * 100, 1) if up + dn else 50.0))
    tabla = pd.DataFrame(filas)
    ticks_ref = len(d) / referencia
    actual = tabla.loc[tabla['ventana'] == '5 min', 'por_minuto'].iloc[0]
    delta = np.cumsum(d)
    return dict(tabla=tabla, actividad=round(actual / ticks_ref, 2) if ticks_ref else None,
                ticks_min_2h=round(ticks_ref, 1),
                delta_acumulado=int(delta[-1]) if len(delta) else 0,
                delta_serie=pd.Series(delta, index=pd.to_datetime(tt, unit='s')).resample('1min').last().tail(60))


def perfil_ticks(sim, minutos=60, niveles=25):
    """Perfil de volumen construido con ticks reales de la ultima hora: compras y ventas en cada precio."""
    df, ult = _ticks(sim, minutos)
    if df is None or len(df) < 50:
        return pd.DataFrame()
    bid = df['bid'].values
    d = np.sign(np.diff(bid)); p = bid[1:]
    lo, hi = float(p.min()), float(p.max())
    if hi <= lo:
        return pd.DataFrame()
    paso = (hi - lo) / niveles
    grupo = np.floor((p - lo) / paso).astype(int).clip(0, niveles - 1)
    out = []
    for k in range(niveles):
        m = grupo == k
        if not m.any(): continue
        up = int((d[m] > 0).sum()); dn = int((d[m] < 0).sum())
        out.append(dict(nivel=round(lo + (k + 0.5) * paso, A.INSTRUMENTOS[sim]['dec']),
                        compras=up, ventas=dn, total=up + dn, neto=up - dn))
    t = pd.DataFrame(out)
    if len(t):
        t['fuerza'] = (t['total'] / t['total'].max() * 100).round(0)
    return t.sort_values('nivel', ascending=False)


# ================================================================
# VOLUMEN
# ================================================================
def volumen_relativo(sim, dias=20):
    """El volumen de esta hora frente al habitual de la misma hora en los ultimos dias."""
    d = A.velas(sim, 'M5', 288 * (dias + 1))
    if len(d) < 500:
        return None
    d = d.copy()
    uk = A.a_uk(d.index)
    d['h'] = uk.hour
    v = d['tick_volume'].astype(float)
    hora = int(uk[-1].hour)
    tipico = float(v[d['h'] == hora].median())
    ahora = float(v.tail(12).mean())
    return dict(hora=hora, volumen_actual=round(ahora, 0), volumen_tipico=round(tipico, 0),
                relativo=round(ahora / tipico, 2) if tipico else None)


# ================================================================
# NOTICIAS
# ================================================================
def tono_noticias(sim, horas=12):
    if N is None:
        return None
    try:
        d = N.titulares(horas, sim)
        pos = int((d['tono'] == 'positivo').sum()) if len(d) else 0
        neg = int((d['tono'] == 'negativo').sum()) if len(d) else 0
        return dict(titulares=len(d), positivos=pos, negativos=neg, balance=pos - neg,
                    ultimos=d.head(3)[['fecha', 'titulo', 'tono', 'enlace']] if len(d) else pd.DataFrame())
    except Exception:
        return None


# ================================================================
# TABLA DE SITUACION
# ================================================================
def situacion():
    """Los 5 instrumentos de un vistazo: cual esta mas cerca de dar una oportunidad."""
    filas = []
    for sim in A.INSTRUMENTOS:
        an = A.analisis_instrumento(sim)
        if an is None: continue
        p = an['precio']; dec = an['dec']; t = an['tendencia']
        plan = 'COMPRA' if t['d1'] == t['h1'] == 'ALCISTA' else ('VENTA' if t['d1'] == t['h1'] == 'BAJISTA' else '-')
        m5 = A.velas(sim, 'M5', 60, cerradas=True)
        atr5 = float(A.true_range(m5).rolling(14).mean().iloc[-1]) if len(m5) > 20 else None
        zona = an['comprar'] if plan == 'COMPRA' else (an['vender'] if plan == 'VENTA' else pd.DataFrame())
        dist = fz = None
        if len(zona) and atr5:
            dist = round(abs(p - float(zona['nivel'].iloc[0])) / atr5, 2)
            fz = int(zona['fuerza'].iloc[0])
        spr = an['tick']['spread']
        spr_norm = float((m5['spread'] * mt5.symbol_info(sim).point).median()) if len(m5) else None
        vr = volumen_relativo(sim)
        tn = tono_noticias(sim)
        fl = an['flujo']
        filas.append(dict(instrumento=an['nombre'], precio=round(p, dec), plan=plan,
                          dist_nodo_atr=dist, fuerza_nodo=fz,
                          flujo_5min=fl[5]['pct_compra'] if fl else None,
                          squeeze_m5=(an['squeeze_m5']['punto'] + '/' + an['squeeze_m5']['barra']) if an['squeeze_m5'] else '-',
                          pos_rango_24h=float(an['rangos'].loc[an['rangos']['ventana'] == '24 horas', 'posicion_pct'].iloc[0])
                          if len(an['rangos']) else None,
                          volumen_rel=vr['relativo'] if vr else None,
                          spread_vs_normal=round(spr / spr_norm, 2) if spr_norm else None,
                          noticias_balance=tn['balance'] if tn else None))
    d = pd.DataFrame(filas)
    if len(d):
        d = d.sort_values('dist_nodo_atr', na_position='last')
    return d
