# -*- coding: utf-8 -*-
# ================================================================
# SIMULADOR DEL BOT â€” que haria AHORA sin ejecutar nada
#
# Corre exactamente la logica del bot v15 sobre los datos
# actuales y muestra la decision, pero NO envia ninguna orden.
#
# Uso:
#   python bot_simular.py           -> los 3 instrumentos del bot
#   python bot_simular.py oro       -> solo XAUUSD
#   python bot_simular.py detalle   -> con todos los indicadores
# ================================================================

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import sys
from datetime import datetime
import pytz

UK_TZ = pytz.timezone('Europe/London')
ET_TZ = pytz.timezone('America/New_York')
MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'

# ---- parametros identicos al bot v15 ----
VIX_MAX       = 25.0
MAGIC         = 20260608
CAPITAL_BASE  = 8_000
LOTES_BASE    =  0.042
LOTES_MAX     = 5.0
META_DIARIA   =  999999
STOP_DIARIO   = 200
PCT_COMPOUND  = 0.40
LOTES_POR_SIM = {'XAUUSD': 1.0, 'US30': 10.0, 'NAS100': 10.0}
D1_R, D1_L    = 5, 10
BARRAS_H1     = 250
BARRAS_D1     = 60
SL_MULT       = 2.0
TP_MULT       = 3.0
MAX_TRADES    = 3

BREAKOUT = ('NAS100', 'US30')
S1 = {
    'instrumentos': ['XAUUSD', 'US30', 'NAS100'],
    'spreads':     {'XAUUSD': 18.0, 'US30': 2.0, 'NAS100': 1.0},
    'valor_punto': {'XAUUSD': 100.0, 'US30': 1.0, 'NAS100': 1.0},
}

ALIAS = {'ORO':'XAUUSD','GOLD':'XAUUSD','DOW':'US30','NASDAQ':'NAS100','NAS':'NAS100'}

args = [a.upper() for a in sys.argv[1:]]
DETALLE = 'DETALLE' in args
filtro = [ALIAS.get(a, a) for a in args if a != 'DETALLE']
instrumentos = [s for s in S1['instrumentos'] if not filtro or s in filtro]

if not mt5.initialize(MT5_PATH):
    print('Error MT5'); raise SystemExit


def datos_h1(sim):
    mt5.symbol_select(sim, True)
    r = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_H1, 0, BARRAS_H1)
    if r is None or len(r) < 210: return None
    df = pd.DataFrame(r)
    df['time'] = pd.to_datetime(df['time'], unit='s', utc=True)
    df = df.set_index('time')
    c, h, l = df['close'], df['high'], df['low']
    df['SMA20'] = c.rolling(20).mean()
    df['SMA200'] = c.rolling(200).mean()
    d = c.diff()
    g = d.where(d > 0, 0.0).rolling(14).mean()
    p = (-d.where(d < 0, 0.0)).rolling(14).mean()
    df['RSI'] = 100 - (100/(1 + g/p.replace(0, 1e-10)))
    tr = pd.concat([h-l, (h-c.shift()).abs(), (l-c.shift()).abs()], axis=1).max(axis=1)
    df['ATR'] = tr.rolling(14).mean()
    return df.dropna()


def tendencia_d1(sim):
    r = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_D1, 0, BARRAS_D1)
    if r is None or len(r) < D1_L + 5: return 'NEUTRO', None, None, None
    df = pd.DataFrame(r)
    c = df['close']
    sr = c.rolling(D1_R).mean().iloc[-1]
    sl = c.rolling(D1_L).mean().iloc[-1]
    px = float(c.iloc[-1])
    if px > sr and px > sl: return 'BUY', px, sr, sl
    if px < sr and px < sl: return 'SELL', px, sr, sl
    return 'NEUTRO', px, sr, sl


def obtener_vix():
    try:
        import yfinance as yf
        d = yf.download('^VIX', period='5d', interval='1d',
                        progress=False, auto_adjust=True)
        if not d.empty:
            if isinstance(d.columns, pd.MultiIndex):
                d.columns = d.columns.get_level_values(0)
            return float(d['Close'].iloc[-1])
    except Exception:
        pass
    return 18.0


def calcular_lotes(balance, sim=None):
    f = max(1.0, 1.0 + PCT_COMPOUND*(balance/CAPITAL_BASE - 1.0))
    m = LOTES_POR_SIM.get(sim, 1.0) if sim else 1.0
    return round(min(LOTES_BASE*f*m, LOTES_MAX*m), 2)


def senal_tendencia(df, sim, tend):
    r = df.iloc[-1]
    close = float(r['close'])
    sma20 = float(r['SMA20']); sma200 = float(r['SMA200'])
    rsi = float(r['RSI']); atr = float(r['ATR'])
    ap = atr/close*100
    motivos = []
    if sim == 'XAUUSD':
        if ap > 1.5: return 'NEUTRO', ['ATR ' + str(round(ap,3)) + '% > 1.5% (volatilidad alta)']
        if ap < 0.1: return 'NEUTRO', ['ATR ' + str(round(ap,3)) + '% < 0.1% (sin movimiento)']
    else:
        if ap > 2.0: return 'NEUTRO', ['ATR ' + str(round(ap,3)) + '% > 2.0%']
    if tend == 'BUY':
        c1 = close > sma20; c2 = close > sma200; c3 = 55 < rsi < 85
        if c1 and c2 and c3: return 'BUY', []
        if not c1: motivos.append('precio ' + str(round(close,2)) + ' < SMA20 ' + str(round(sma20,2)))
        if not c2: motivos.append('precio < SMA200 ' + str(round(sma200,2)))
        if not c3: motivos.append('RSI ' + str(round(rsi,1)) + ' fuera de 55-85')
        return 'NEUTRO', motivos
    elif tend == 'SELL':
        c1 = close < sma20; c2 = close < sma200; c3 = 25 < rsi < 45
        if c1 and c2 and c3: return 'SELL', []
        if not c1: motivos.append('precio ' + str(round(close,2)) + ' > SMA20 ' + str(round(sma20,2)))
        if not c2: motivos.append('precio > SMA200 ' + str(round(sma200,2)))
        if not c3: motivos.append('RSI ' + str(round(rsi,1)) + ' fuera de 25-45')
        return 'NEUTRO', motivos
    return 'NEUTRO', ['tendencia D1 NEUTRO']


def senal_breakout(df, tend):
    r = df.iloc[-1]
    close = float(r['close']); atr = float(r['ATR'])
    ap = atr/close*100
    if ap > 2.0: return 'NEUTRO', ['ATR ' + str(round(ap,3)) + '% > 2.0%'], None, None
    rh = float(df.iloc[-4:-1]['high'].max())
    rl = float(df.iloc[-4:-1]['low'].min())
    if tend == 'BUY':
        if close > rh: return 'BUY', [], rh, rl
        return 'NEUTRO', ['precio ' + str(round(close,2)) + ' no rompe max3h ' + str(round(rh,2)) +
                          '  (faltan ' + str(round(rh-close,2)) + ')'], rh, rl
    elif tend == 'SELL':
        if close < rl: return 'SELL', [], rh, rl
        return 'NEUTRO', ['precio ' + str(round(close,2)) + ' no rompe min3h ' + str(round(rl,2)) +
                          '  (faltan ' + str(round(close-rl,2)) + ')'], rh, rl
    return 'NEUTRO', ['tendencia D1 NEUTRO'], rh, rl


# ================================================================
info = mt5.account_info()
balance = info.balance
ahora_uk = datetime.now(UK_TZ)
ahora_et = datetime.now(ET_TZ)

print('=' * 74)
print('SIMULACION DEL BOT v15 â€” que haria AHORA')
print(ahora_uk.strftime('%A %d/%m/%Y  %H:%M:%S UK') + '   (' + ahora_et.strftime('%H:%M ET') + ')')
print('=' * 74)
print('NO SE ENVIA NINGUNA ORDEN â€” solo simulacion')
print('')

# ---- filtros globales ----
print('FILTROS GLOBALES')
print('-' * 74)
bloqueado = False

fin_semana = ahora_uk.weekday() >= 5
if fin_semana:
    print('  [X] FIN DE SEMANA â€” el bot no opera')
    bloqueado = True
else:
    print('  [OK] Dia habil')

if ahora_et.hour >= 16:
    print('  [X] Son las ' + ahora_et.strftime('%H:%M') + ' ET â€” pasada la hora de cierre (16:00)')
    print('       El bot CERRARIA todas las posiciones y no abriria nuevas')
    bloqueado = True
elif ahora_et.hour < 9:
    print('  [X] Son las ' + ahora_et.strftime('%H:%M') + ' ET â€” antes de apertura (09:00)')
    print('       El bot solo cerraria posiciones overnight')
    bloqueado = True
else:
    print('  [OK] Horario operativo (09:00-16:00 ET)')

vix = obtener_vix()
if vix > VIX_MAX:
    print('  [X] VIX ' + str(round(vix,2)) + ' > ' + str(VIX_MAX) + ' â€” no opera')
    bloqueado = True
else:
    print('  [OK] VIX ' + str(round(vix,2)) + ' (max ' + str(VIX_MAX) + ')')

# P&L del dia
hoy = ahora_uk.date()
inicio = datetime(hoy.year, hoy.month, hoy.day, tzinfo=UK_TZ)
deals = mt5.history_deals_get(inicio, ahora_uk)
pnl_cerrado = sum(d.profit for d in deals if d.entry != 0) if deals else 0.0
pos_all = mt5.positions_get()
pnl_flot = sum(p.profit for p in pos_all if p.symbol in S1['instrumentos']) if pos_all else 0.0
pnl_total = pnl_cerrado + pnl_flot

print('  P&L hoy: cerrado ' + str(round(pnl_cerrado,2)) + ' | flotante ' + str(round(pnl_flot,2)) +
      ' | total ' + str(round(pnl_total,2)))
if pnl_total >= META_DIARIA:
    print('  [X] Meta diaria (' + str(META_DIARIA) + ') alcanzada â€” no mas trades')
    bloqueado = True
elif pnl_cerrado <= -STOP_DIARIO:
    print('  [X] Stop diario (-' + str(STOP_DIARIO) + ') alcanzado â€” no mas trades')
    bloqueado = True
else:
    print('  [OK] Dentro de limites (meta ' + str(META_DIARIA) + ' / stop -' + str(STOP_DIARIO) + ')')

# posiciones del bot
pos_bot = [p for p in pos_all if p.magic == MAGIC] if pos_all else []
sims_ab = {p.symbol for p in pos_bot}
print('  Posiciones del bot abiertas: ' + str(len(pos_bot)) + '/' + str(MAX_TRADES))
for p in pos_bot:
    t = 'BUY' if p.type == 0 else 'SELL'
    print('     ' + p.symbol + ' ' + t + ' ' + str(p.volume) + ' @ ' +
          str(round(p.price_open,2)) + '  P&L ' + str(round(p.profit,2)))

print('')
print('  Balance: ' + str(round(balance,2)))
print('  Lotes por instrumento:')
for _s in S1['instrumentos']:
    print('     ' + _s.ljust(9) + str(calcular_lotes(balance, _s)))

# ---- analisis por instrumento ----
print('')
print('=' * 74)
print('DECISION POR INSTRUMENTO')
print('=' * 74)

acciones = []
for sim in instrumentos:
    print('')
    print('  ' + sim)
    print('  ' + '-' * 70)

    if sim in sims_ab:
        print('    Ya tiene posicion abierta â€” el bot no abriria otra')
        continue

    lotes = calcular_lotes(balance, sim)
    lotes = calcular_lotes(balance, sim)
    df = datos_h1(sim)
    if df is None:
        print('    Sin datos H1 suficientes')
        continue

    tend, px_d1, sr, sl_ = tendencia_d1(sim)
    r = df.iloc[-1]
    close = float(r['close']); atr = float(r['ATR'])
    tick = mt5.symbol_info_tick(sim)

    print('    Precio actual: ' + str(round(tick.bid,2)) + '  | cierre H1: ' + str(round(close,2)))
    print('    Tendencia D1: ' + tend + '   (cierre ' + str(round(px_d1,2)) +
          ' vs SMA5 ' + str(round(sr,2)) + ' / SMA10 ' + str(round(sl_,2)) + ')')

    if sim in BREAKOUT:
        d_, motivos, rh, rl = senal_breakout(df, tend)
        if rh is not None:
            print('    Rango 3h: [' + str(round(rl,2)) + ' - ' + str(round(rh,2)) + ']')
        print('    Logica: BREAKOUT')
    else:
        d_, motivos = senal_tendencia(df, sim, tend)
        print('    SMA20: ' + str(round(float(r['SMA20']),2)) +
              ' | SMA200: ' + str(round(float(r['SMA200']),2)) +
              ' | RSI: ' + str(round(float(r['RSI']),1)))
        print('    Logica: TENDENCIA')

    print('    ATR: ' + str(round(atr/close*100, 3)) + '%  (' + str(round(atr,2)) + ')')

    if d_ == 'NEUTRO':
        print('')
        print('    >>> NO OPERARIA')
        for m in motivos:
            print('        - ' + m)
    else:
        sld = atr*SL_MULT; tpd = atr*TP_MULT
        sl_p = close - sld if d_ == 'BUY' else close + sld
        tp_p = close + tpd if d_ == 'BUY' else close - tpd
        vp = S1['valor_punto'][sim]
        gan = round(tpd*vp*lotes, 2); per = round(sld*vp*lotes, 2)
        spr = S1['spreads'][sim]*lotes
        print('')
        if gan <= spr:
            print('    >>> NO OPERARIA â€” ganancia esperada ' + str(gan) +
                  ' <= spread ' + str(round(spr,2)))
        else:
            print('    >>> ABRIRIA ' + d_ + '  ' + str(lotes) + ' lotes')
            print('        Entrada: ' + str(round(close,2)))
            print('        SL: ' + str(round(sl_p,2)) + '   (-' + str(per) + ')')
            print('        TP: ' + str(round(tp_p,2)) + '   (+' + str(gan) + ')')
            acciones.append((sim, d_, lotes, close, sl_p, tp_p, gan, per))

# ---- resumen ----
print('')
print('=' * 74)
print('RESUMEN')
print('=' * 74)
if bloqueado:
    print('  El bot NO operaria ahora por los filtros globales.')
    if acciones:
        print('  (pero las senales tecnicas si estan: ' +
              ', '.join([a[0] + ' ' + a[1] for a in acciones]) + ')')
elif not acciones:
    print('  Sin senales â€” el bot no abriria nada en este momento.')
else:
    disp = MAX_TRADES - len(pos_bot)
    print('  Abriria ' + str(min(len(acciones), disp)) + ' posicion(es):')
    for sim, d_, lt, pr, slp, tpp, g, p_ in acciones[:disp]:
        print('    ' + sim.ljust(9) + d_.ljust(5) + str(lt) + ' lotes @ ' + str(round(pr,2)) +
              '  | SL ' + str(round(slp,2)) + ' TP ' + str(round(tpp,2)) +
              '  | +' + str(g) + ' / -' + str(p_))
    if len(acciones) > disp:
        print('    (' + str(len(acciones)-disp) + ' senal(es) mas, pero no hay cupo)')

print('=' * 74)
mt5.shutdown()








