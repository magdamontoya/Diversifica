# -*- coding: utf-8 -*-
# ================================================================
# ANALISIS.PY — todo el analisis que usa el dashboard
#
# Lee MetaTrader 5 (solo lectura: aqui no hay ninguna funcion que opere).
# Reune en un solo lugar lo que hacian checklist, flujo, perfil de volumen,
# niveles de compra/venta, tendencia del plan y el historial de la cuenta.
# ================================================================

import threading
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import pytz
import MetaTrader5 as mt5

MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'
UK = pytz.timezone('Europe/London')
H7 = pd.Timedelta(hours=7)          # hora del servidor = Nueva York + 7h
LOCK = threading.Lock()             # la API de MT5 no admite llamadas simultaneas

INSTRUMENTOS = {
    'XAUUSD':    dict(nombre='Oro',     paso_m5=2.0,   paso_m15=5.0,   dec=2),
    'NAS100':    dict(nombre='Nasdaq',  paso_m5=10.0,  paso_m15=25.0,  dec=1),
    'US30':      dict(nombre='Dow',     paso_m5=20.0,  paso_m15=50.0,  dec=1),
    'SpotBrent': dict(nombre='Brent',   paso_m5=0.10,  paso_m15=0.25,  dec=3),
    'BTCUSD':    dict(nombre='Bitcoin', paso_m5=100.0, paso_m15=200.0, dec=0),
    'ETHUSD':    dict(nombre='Ethereum', paso_m5=2.0, paso_m15=5.0, dec=2),
}
TF = {'M1': mt5.TIMEFRAME_M1, 'M5': mt5.TIMEFRAME_M5, 'M15': mt5.TIMEFRAME_M15,
      'H1': mt5.TIMEFRAME_H1, 'D1': mt5.TIMEFRAME_D1, 'W1': mt5.TIMEFRAME_W1}


# ================================================================
# CONEXION Y UTILIDADES
# ================================================================
def conectar():
    with LOCK:
        if mt5.terminal_info() is not None:
            return True
        return bool(mt5.initialize(MT5_PATH))


def a_uk(t):
    """Hora del servidor (naive) -> hora UK (naive)."""
    idx = pd.DatetimeIndex(t)
    ny = (idx - H7).tz_localize('America/New_York', ambiguous='NaT', nonexistent='shift_forward')
    return ny.tz_convert(UK).tz_localize(None)


def velas(sim, tf, n, cerradas=False):
    with LOCK:
        mt5.symbol_select(sim, True)
        r = mt5.copy_rates_from_pos(sim, TF[tf], 1 if cerradas else 0, n)
    if r is None or len(r) == 0:
        return pd.DataFrame()
    d = pd.DataFrame(r)
    d['time'] = pd.to_datetime(d['time'], unit='s')
    d = d.set_index('time')
    d['uk'] = a_uk(d.index)
    return d


def tick(sim):
    with LOCK:
        mt5.symbol_select(sim, True)
        t = mt5.symbol_info_tick(sim)
    if t is None:
        return None
    return dict(bid=t.bid, ask=t.ask, spread=t.ask - t.bid, time=t.time)


def true_range(d):
    c = d['close']
    return pd.concat([d['high'] - d['low'], (d['high'] - c.shift()).abs(), (d['low'] - c.shift()).abs()], axis=1).max(axis=1)


def rsi(c, n=14):
    dl = c.diff()
    g = dl.clip(lower=0).rolling(n).mean(); p = (-dl.clip(upper=0)).rolling(n).mean()
    return 100 - 100 / (1 + g / p.replace(0, np.nan))


# ================================================================
# PERFIL DE VOLUMEN Y NIVELES
# ================================================================
def perfil(d, paso):
    """Reparte el volumen de cada vela entre los niveles que toca, separando
    compras y ventas segun donde cierra la vela dentro de su rango."""
    if d is None or len(d) < 5:
        return pd.DataFrame(columns=['nivel', 'compras', 'ventas', 'neto', 'fuerza']), None
    h, l, c = d['high'].values, d['low'].values, d['close'].values
    v = d['tick_volume'].values.astype(float)
    rg = np.where(h > l, h - l, np.nan); cl = np.nan_to_num((c - l) / rg, nan=0.5)
    niveles = np.arange(np.floor(l.min() / paso) * paso, h.max() + paso, paso)
    toca = (niveles[None, :] >= l[:, None]) & (niveles[None, :] <= h[:, None])
    cnt = toca.sum(1); cnt[cnt == 0] = 1
    rep = (v / cnt)[:, None] * toca
    compras = (rep * cl[:, None]).sum(0); total = rep.sum(0); ventas = total - compras
    fz = total / total.max() if total.max() > 0 else total
    pf = pd.DataFrame({'nivel': np.round(niveles, 6), 'compras': compras.round(0), 'ventas': ventas.round(0),
                       'neto': (compras - ventas).round(0), 'fuerza': (fz * 100).round(0)})
    poc = float(pf.loc[pf['fuerza'].idxmax(), 'nivel']) if len(pf) else None
    return pf.sort_values('nivel', ascending=False).reset_index(drop=True), poc


def niveles_operativos(pf, precio, fuerza_min=25, n=4):
    """Comprar: nodos compradores por debajo del precio. Vender: nodos vendedores por encima."""
    if pf is None or len(pf) == 0:
        return pd.DataFrame(), pd.DataFrame()
    f = pf[pf['fuerza'] >= fuerza_min]
    comprar = f[(f['nivel'] <= precio) & (f['neto'] > 0)].sort_values('nivel', ascending=False).head(n).copy()
    vender = f[(f['nivel'] >= precio) & (f['neto'] < 0)].sort_values('nivel').head(n).copy()
    comprar['distancia'] = (comprar['nivel'] - precio).round(6)
    vender['distancia'] = (vender['nivel'] - precio).round(6)
    return comprar, vender


# ================================================================
# SQUEEZE, TENDENCIA, FLUJO, RANGOS
# ================================================================
def _linreg_fin(y, L):
    y = np.asarray(y, float)
    if len(y) < L: return np.full(len(y), np.nan)
    out = np.full(len(y), np.nan)
    w = np.lib.stride_tricks.sliding_window_view(y, L)
    x = np.arange(L); xm = x.mean(); xc = x - xm
    out[L - 1:] = w.mean(1) + (w @ xc) / (xc ** 2).sum() * (L - 1 - xm)
    return out


def squeeze(d, L=20):
    """Estado del squeeze en la ultima vela del DataFrame (usar velas cerradas)."""
    if d is None or len(d) < L + 5:
        return None
    c = d['close']
    basis = c.rolling(L).mean(); dev = 2 * c.rolling(L).std(ddof=0)
    dk = true_range(d).rolling(L).mean()
    dv, k = dev.iloc[-1], dk.iloc[-1]
    punto = 'naranja' if dv <= k else ('rojo' if dv <= 1.5 * k else ('negro' if dv <= 2 * k else 'verde'))
    hh = d['high'].rolling(L).max(); ll = d['low'].rolling(L).min()
    m = _linreg_fin((c - ((hh + ll) / 2 + basis) / 2).values, L)
    m1, m0 = m[-1], m[-2]
    barra = ('aqua' if m1 > m0 else 'azul oscuro') if m1 > 0 else ('amarilla' if m1 > m0 else 'roja')
    return dict(punto=punto, barra=barra, momentum=round(float(m1), 3))


def tendencia(sim):
    d1 = velas(sim, 'D1', 20, cerradas=True)
    h1 = velas(sim, 'H1', 60, cerradas=True)
    res = dict(d1='-', h1='-')
    if len(d1) >= 10:
        c = d1['close']; u = c.iloc[-1]; s5 = c.rolling(5).mean().iloc[-1]; s10 = c.rolling(10).mean().iloc[-1]
        res['d1'] = 'ALCISTA' if (u > s5 and u > s10) else ('BAJISTA' if (u < s5 and u < s10) else 'MIXTO')
    if len(h1) >= 25:
        e = h1['close'].ewm(span=20, adjust=False).mean(); u = h1['close'].iloc[-1]
        res['h1'] = 'ALCISTA' if (u > e.iloc[-1] and e.iloc[-1] > e.iloc[-2]) else \
                    ('BAJISTA' if (u < e.iloc[-1] and e.iloc[-1] < e.iloc[-2]) else 'MIXTO')
        res['atr_h1'] = float(true_range(h1).rolling(14).mean().iloc[-1])
        res['rsi_h1'] = float(rsi(h1['close']).iloc[-1])
    if res['d1'] == res['h1'] and res['d1'] in ('ALCISTA', 'BAJISTA'):
        res['plan'] = 'DIRECCION CLARA: ' + ('COMPRA' if res['d1'] == 'ALCISTA' else 'VENTA')
    else:
        res['plan'] = 'Sin direccion clara'
    return res


# instrumentos que se mueven juntos, para el bloque de correlacion
HERMANOS = {'NAS100': ['US30'], 'US30': ['NAS100'], 'BTCUSD': ['ETHUSD'], 'ETHUSD': ['BTCUSD'],
            'XAUUSD': ['SpotBrent'], 'SpotBrent': ['XAUUSD']}

# pesos validados en 12 meses: ganan en los dos semestres y superan al azar
# (53.8% de acierto a 24 horas, frente al 48.8% de la tendencia D1+H1 sola)
PESOS_DIRECCION = dict(volatilidad=30, volumen=20, flujo=30, correlacion=20)
UMBRAL_DIRECCION = 40


def _bloques_direccion(sim):
    """Los cuatro bloques que salieron validados, cada uno de -1 a +1."""
    h1 = velas(sim, 'H1', 200, cerradas=True)
    if len(h1) < 130:
        return None
    c = h1['close']; hi = h1['high']; lo = h1['low']
    v = h1['tick_volume'].astype(float)
    atr = true_range(h1).rolling(14).mean()
    b = {}
    # volatilidad: por debajo de lo normal favorece que la direccion aguante
    atr_rel = float(atr.iloc[-1] / atr.rolling(120).mean().iloc[-1]) if atr.rolling(120).mean().iloc[-1] else 1.0
    b['volatilidad'] = float(np.clip((1.15 - atr_rel) / 0.5, -1, 1))
    # volumen: volumen alto acompanando el movimiento de las ultimas 12 horas
    vol_rel = float(v.iloc[-1] / v.rolling(120).mean().iloc[-1]) if v.rolling(120).mean().iloc[-1] else 1.0
    ret12 = float(c.iloc[-1] / c.iloc[-13] - 1) if len(c) > 13 else 0.0
    b['volumen'] = float(np.clip((vol_rel - 1.0) / 0.8, -1, 1) * np.sign(ret12))
    # flujo: delta acumulado de 24 horas y divergencia con el precio
    rg = (hi - lo).replace(0, np.nan)
    cl = ((c - lo) / rg).fillna(0.5)
    delta = float((v * (2 * cl - 1)).tail(24).sum() / max(v.tail(24).sum(), 1))
    div = 1.0 if (delta > 0.1 and ret12 < 0) else (-1.0 if (delta < -0.1 and ret12 > 0) else 0.0)
    b['flujo'] = float(np.clip(delta * 3 + div * 0.5, -1, 1))
    # correlacion: que hace el instrumento hermano
    acc, n = 0.0, 0
    for x in HERMANOS.get(sim, []):
        o = velas(x, 'H1', 40, cerradas=True)
        if len(o) < 14: continue
        r = float(o['close'].iloc[-1] / o['close'].iloc[-13] - 1)
        acc += float(np.sign(r)); n += 1
    b['correlacion'] = float(np.clip(acc / n, -1, 1)) if n else 0.0
    # el signo lo marca la direccion del movimiento reciente, salvo el flujo y la correlacion
    signo = float(np.sign(ret12)) or 1.0
    b['volatilidad'] *= signo
    # VWAP del dia frente al diario, como confirmacion aparte
    b['_ret12'] = ret12
    return b


def vwap_dia(sim):
    """VWAP del dia con las velas de 5 minutos, y si el precio esta por encima."""
    m5 = velas(sim, 'M5', 288)
    if len(m5) < 12:
        return None
    m5 = m5.copy()
    uk = a_uk(m5.index)
    hoy = pd.Timestamp(uk[-1]).normalize()
    g = m5[uk >= hoy]
    if len(g) < 3:
        g = m5.tail(48)
    tp = (g['high'] + g['low'] + g['close']) / 3
    vv = g['tick_volume'].astype(float)
    if vv.sum() <= 0: return None
    val = float((tp * vv).sum() / vv.sum())
    px = float(g['close'].iloc[-1])
    return dict(vwap=val, precio=px, encima=px > val,
                distancia=round(px - val, 6))


def direccion(sim, tend=None):
    """Nota de -100 a +100 que decide si hay plan. Valida en 12 meses y dos semestres."""
    b = _bloques_direccion(sim)
    if b is None:
        return None
    total = sum(PESOS_DIRECCION.values())
    n = sum(PESOS_DIRECCION[k] * b[k] for k in PESOS_DIRECCION) / total * 100
    n = float(np.clip(n, -100, 100))
    # VWAP + direccion diaria de acuerdo: la senal mas estable del backtest
    vw = vwap_dia(sim)
    t = tend if tend is not None else tendencia(sim)
    conf = None
    if vw and t.get('d1') in ('ALCISTA', 'BAJISTA'):
        d_dir = 1 if t['d1'] == 'ALCISTA' else -1
        v_dir = 1 if vw['encima'] else -1
        conf = dict(de_acuerdo=(d_dir == v_dir), direccion='COMPRA' if d_dir > 0 else 'VENTA',
                    vwap=vw['vwap'], encima=vw['encima'])
    if n >= UMBRAL_DIRECCION:
        plan = 'COMPRA'
    elif n <= -UMBRAL_DIRECCION:
        plan = 'VENTA'
    else:
        plan = None
    return dict(nota=round(n, 1), plan=plan, umbral=UMBRAL_DIRECCION,
                bloques={k: round(b[k] * PESOS_DIRECCION[k], 1) for k in PESOS_DIRECCION},
                crudos={k: round(b[k], 2) for k in PESOS_DIRECCION},
                vwap=vw, confirmacion=conf)


def flujo(sim, ventanas=(3, 5, 10, 15)):
    """Compras/ventas por ticks (subida o bajada del bid) en las ultimas ventanas de minutos."""
    t = tick(sim)
    if t is None:
        return None
    ult = t['time']
    with LOCK:
        tk = mt5.copy_ticks_range(sim, datetime.fromtimestamp(ult - 60 * max(ventanas) - 60, tz=pytz.UTC),
                                  datetime.fromtimestamp(ult + 1, tz=pytz.UTC), mt5.COPY_TICKS_ALL)
    if tk is None or len(tk) < 5:
        return None
    df = pd.DataFrame(tk)
    dirs = np.sign(np.diff(df['bid'].values)); tt = df['time'].values[1:]
    res = {}
    for v in ventanas:
        m = tt > ult - 60 * v
        up = int((dirs[m] > 0).sum()); dn = int((dirs[m] < 0).sum())
        res[v] = dict(compras=up, ventas=dn, neto=up - dn, pct_compra=round(up / (up + dn) * 100, 1) if up + dn else 50.0)
    m = (tt > ult - 600) & (tt <= ult - 300)                 # los 5 minutos anteriores a los ultimos 5
    up = int((dirs[m] > 0).sum()); dn = int((dirs[m] < 0).sum())
    res['prev5'] = dict(compras=up, ventas=dn, neto=up - dn, pct_compra=round(up / (up + dn) * 100, 1) if up + dn else 50.0)
    # minuto a minuto (ultimos 15)
    minutos = (tt // 60) * 60
    mm = pd.DataFrame({'min': minutos, 'd': dirs})
    mm = mm[mm['min'] > ult - 60 * 15]
    por_min = mm.groupby('min')['d'].agg(compras=lambda x: int((x > 0).sum()), ventas=lambda x: int((x < 0).sum()))
    por_min['neto'] = por_min['compras'] - por_min['ventas']
    por_min.index = a_uk(pd.to_datetime(por_min.index, unit='s'))
    res['por_minuto'] = por_min
    return res


def rangos(sim, precio):
    d = velas(sim, 'M5', 300)
    filas = []
    for nombre, n in [('1 hora', 12), ('2 horas', 24), ('4 horas', 48), ('24 horas', 288)]:
        x = d.tail(n)
        if len(x) == 0: continue
        hi, lo = float(x['high'].max()), float(x['low'].min())
        filas.append(dict(ventana=nombre, maximo=hi, minimo=lo,
                          posicion_pct=round((precio - lo) / (hi - lo) * 100, 1) if hi > lo else 50.0))
    return pd.DataFrame(filas)


def analisis_instrumento(sim):
    """Todo lo que el dashboard muestra de un instrumento."""
    cfg = INSTRUMENTOS[sim]
    t = tick(sim)
    if t is None:
        return None
    precio = t['bid']
    m5 = velas(sim, 'M5', 48)
    m15 = velas(sim, 'M15', 96)
    pf5, poc5 = perfil(m5, cfg['paso_m5'])
    pf15, poc15 = perfil(m15, cfg['paso_m15'])
    comprar, vender = niveles_operativos(pf5, precio)
    comprar15, vender15 = niveles_operativos(pf15, precio)
    sq1 = squeeze(velas(sim, 'M1', 150, cerradas=True))
    sq5 = squeeze(velas(sim, 'M5', 150, cerradas=True))
    r1 = velas(sim, 'M1', 60, cerradas=True); r5 = velas(sim, 'M5', 60, cerradas=True)
    fl = flujo(sim)
    tend = tendencia(sim)
    dirn = direccion(sim, tend)
    # tu setup de entrada (el mismo criterio que seguro.py)
    setup = None
    if sq1 and fl:
        f5 = fl[5]['pct_compra'] / 100; f_prev = fl['prev5']['pct_compra'] / 100
        setup = dict(
            compra=sq1['punto'] == 'verde' and sq1['barra'] == 'amarilla' and f5 >= 0.55 and f5 > f_prev,
            venta=sq1['punto'] == 'verde' and sq1['barra'] == 'azul oscuro' and (1 - f5) >= 0.55 and f5 < f_prev)
    return dict(simbolo=sim, nombre=cfg['nombre'], dec=cfg['dec'], tick=t, precio=precio,
                perfil_m5=pf5, poc_m5=poc5, perfil_m15=pf15, poc_m15=poc15,
                comprar=comprar, vender=vender, comprar_m15=comprar15, vender_m15=vender15,
                squeeze_m1=sq1, squeeze_m5=sq5,
                rsi_m1=float(rsi(r1['close']).iloc[-1]) if len(r1) > 15 else None,
                rsi_m5=float(rsi(r5['close']).iloc[-1]) if len(r5) > 15 else None,
                flujo=fl, tendencia=tend, direccion=dirn, rangos=rangos(sim, precio), setup=setup)


# ================================================================
# CUENTA E HISTORIAL
# ================================================================
def cuenta():
    with LOCK:
        i = mt5.account_info()
        pos = mt5.positions_get()
    if i is None:
        return None
    posiciones = pd.DataFrame([dict(simbolo=p.symbol, tipo='COMPRA' if p.type == 0 else 'VENTA', lotes=p.volume,
                                    entrada=p.price_open, actual=p.price_current, sl=p.sl or None, tp=p.tp or None,
                                    swap=p.swap, pnl=p.profit,
                                    abierta=a_uk([pd.to_datetime(p.time, unit='s')])[0]) for p in (pos or [])])
    return dict(login=i.login, balance=i.balance, equity=i.equity, margen=i.margin, libre=i.margin_free,
                nivel=i.margin_level, flotante=i.equity - i.balance, moneda=i.currency, posiciones=posiciones)


def historial(desde):
    """Depositos, operaciones cerradas (una fila por posicion) y curva de balance."""
    with LOCK:
        deals = mt5.history_deals_get(desde, datetime.now() + timedelta(days=2))
    if not deals:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
    d = pd.DataFrame([x._asdict() for x in deals])
    d['t'] = a_uk(pd.to_datetime(d['time'], unit='s'))
    d['neto'] = d['profit'] + d.get('commission', 0) + d.get('swap', 0) + d.get('fee', 0)
    balance = d[d['type'] == mt5.DEAL_TYPE_BALANCE][['t', 'profit', 'comment']].rename(columns={'profit': 'importe'})
    trades = d[d['type'].isin([mt5.DEAL_TYPE_BUY, mt5.DEAL_TYPE_SELL])]
    filas = []
    for pid, g in trades.groupby('position_id'):
        g = g.sort_values('t')
        ent = g[g['entry'] == 0]; sal = g[g['entry'].isin([1, 2, 3])]
        if len(sal) == 0: continue
        a = ent.iloc[0] if len(ent) else g.iloc[0]; c = sal.iloc[-1]
        com = str(c.get('comment', '')).lower()
        cierre = 'stop' if '[sl' in com else ('objetivo' if '[tp' in com else 'manual')
        filas.append(dict(abierta=a['t'], cerrada=c['t'], simbolo=a['symbol'], cierre=cierre,
                          comision=round(float(g.get('commission', pd.Series([0])).sum()), 2),
                          swap=round(float(g.get('swap', pd.Series([0])).sum()), 2),
                          tipo='COMPRA' if a['type'] == mt5.DEAL_TYPE_BUY else 'VENTA', lotes=a['volume'],
                          entrada=a['price'], salida=c['price'],
                          minutos=round((c['t'] - a['t']).total_seconds() / 60, 1),
                          pnl=round(g['neto'].sum(), 2), origen='bot' if a['magic'] not in (0, 99999999, 77777777) else 'manual'))
    ops = pd.DataFrame(filas).sort_values('cerrada') if filas else pd.DataFrame()
    mov = pd.concat([balance.rename(columns={'importe': 'cambio'})[['t', 'cambio']],
                     trades[trades['entry'].isin([1, 2, 3])][['t', 'neto']].rename(columns={'neto': 'cambio'})])
    mov = mov.sort_values('t')
    # el balance real: se parte del saldo de hoy y se resta lo que paso desde entonces
    with LOCK:
        info = mt5.account_info()
    base = (info.balance - float(mov['cambio'].sum())) if info else 0.0
    mov['balance'] = base + mov['cambio'].cumsum()
    mov['balance_inicial'] = base
    return balance, ops, mov


def resumen_pnl(ops, balance, equity):
    """P&L de hoy, semana, mes y total, en USD y en % sobre lo depositado."""
    ahora = datetime.now(UK).replace(tzinfo=None)
    hoy = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
    semana = hoy - timedelta(days=hoy.weekday())
    mes = hoy.replace(day=1)
    depositado = float(balance['importe'].sum()) if len(balance) else 0.0
    res = dict(depositado=depositado)
    for nombre, ini in [('hoy', hoy), ('semana', semana), ('mes', mes)]:
        x = ops[ops['cerrada'] >= ini]['pnl'].sum() if len(ops) else 0.0
        res[nombre] = float(x)
    res['total'] = equity - depositado
    res['total_pct'] = res['total'] / depositado * 100 if depositado else 0.0
    base = equity - res['hoy'] if equity else 0
    res['hoy_pct'] = res['hoy'] / base * 100 if base else 0.0
    if len(ops):
        g = ops[ops['pnl'] > 0]['pnl']; p = ops[ops['pnl'] < 0]['pnl']
        res.update(ops=len(ops), aciertos=round(len(g) / len(ops) * 100, 1),
                   gana_media=round(g.mean(), 2) if len(g) else 0, pierde_media=round(p.mean(), 2) if len(p) else 0,
                   pf=round(g.sum() / -p.sum(), 2) if len(p) and p.sum() < 0 else None,
                   mejor=round(ops['pnl'].max(), 2), peor=round(ops['pnl'].min(), 2))
    return res
