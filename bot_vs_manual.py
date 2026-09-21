# -*- coding: utf-8 -*-
# ================================================================
# BOT vs MANUAL — comparacion sobre el mismo periodo
#
# Simula el bot v15 desde el 07/09/2026 con las reglas exactas
# y lo compara contra las operaciones manuales reales.
#
# Uso:  python bot_vs_manual.py
# ================================================================

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import pytz

MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'
UK = pytz.timezone('Europe/London')
ET = pytz.timezone('America/New_York')
INICIO = datetime(2026, 9, 7, tzinfo=pytz.UTC)
DEPOSITOS = 10500.0

# --- configuracion del bot v15 ---
LOTES_BASE = 0.042
MULT       = {'XAUUSD': 1.0, 'US30': 10.0, 'NAS100': 10.0}
VP         = {'XAUUSD': 100.0, 'US30': 1.0, 'NAS100': 1.0}
SPREAD     = {'XAUUSD': 23.0, 'US30': 2.3, 'NAS100': 1.3}
SL_MULT    = 2.0
TP_MULT    = 3.0
MAX_TRADES = 3
STOP_DIARIO = 200
HORA_INI, HORA_FIN = 9, 16
BREAKOUT = ('US30', 'NAS100')

if not mt5.initialize(MT5_PATH):
    print('Error MT5'); raise SystemExit

# ================================================================
# 1. SIMULACION DEL BOT
# ================================================================
H1 = {}; D1 = {}
desde = INICIO - timedelta(days=40)
hasta = datetime.now(pytz.UTC)

for s in MULT:
    mt5.symbol_select(s, True)
    r1 = mt5.copy_rates_range(s, mt5.TIMEFRAME_H1, desde, hasta)
    rd = mt5.copy_rates_range(s, mt5.TIMEFRAME_D1, desde - timedelta(days=30), hasta)
    if r1 is None or rd is None:
        print('Sin datos para ' + s); continue
    h = pd.DataFrame(r1); h['time'] = pd.to_datetime(h['time'], unit='s', utc=True)
    h = h.set_index('time').sort_index()
    c, hi, lo = h['close'], h['high'], h['low']
    h['SMA20'] = c.rolling(20).mean()
    h['SMA200'] = c.rolling(200).mean()
    dl = c.diff()
    g = dl.where(dl > 0, 0.0).rolling(14).mean()
    p_ = (-dl.where(dl < 0, 0.0)).rolling(14).mean()
    h['RSI'] = 100 - (100 / (1 + g / p_.replace(0, 1e-10)))
    tr = pd.concat([hi - lo, (hi - c.shift()).abs(), (lo - c.shift()).abs()], axis=1).max(axis=1)
    h['ATR'] = tr.rolling(14).mean()
    h['MAX3'] = hi.shift(1).rolling(3).max()
    h['MIN3'] = lo.shift(1).rolling(3).min()
    H1[s] = h.dropna()

    d = pd.DataFrame(rd); d['time'] = pd.to_datetime(d['time'], unit='s', utc=True)
    d = d.set_index('time').sort_index()
    cd = d['close']
    d['R'] = cd.rolling(5).mean(); d['L'] = cd.rolling(10).mean()
    d = d.dropna()
    D1[s] = d.apply(lambda r: 'BUY' if (r['close'] > r['R'] and r['close'] > r['L'])
                    else ('SELL' if (r['close'] < r['R'] and r['close'] < r['L']) else 'NEUTRO'), axis=1)


def senal(sim, f, tend):
    cl = float(f['close']); atr = float(f['ATR']); ap = atr / cl * 100
    if sim in BREAKOUT:
        if ap > 2.0: return None
        if tend == 'BUY' and cl > float(f['MAX3']): return 'BUY'
        if tend == 'SELL' and cl < float(f['MIN3']): return 'SELL'
        return None
    if ap > 1.5 or ap < 0.1: return None
    if tend == 'BUY' and cl > float(f['SMA20']) and cl > float(f['SMA200']) and 55 < float(f['RSI']) < 85:
        return 'BUY'
    if tend == 'SELL' and cl < float(f['SMA20']) and cl < float(f['SMA200']) and 25 < float(f['RSI']) < 45:
        return 'SELL'
    return None


trades = []; abiertos = []; pnl_dia = {}
todas = sorted(set().union(*[set(H1[s].index) for s in H1]))
todas = [t for t in todas if t >= INICIO]

for ts in todas:
    et = ts.tz_convert(ET); dia = et.date()
    pnl_dia.setdefault(dia, 0.0)
    sig = []
    for t in abiertos:
        df = H1[t['sim']]
        if ts not in df.index:
            sig.append(t); continue
        b = df.loc[ts]; hi_, lo_ = float(b['high']), float(b['low']); cerr = False
        if t['dir'] == 'BUY':
            if lo_ <= t['sl']: t['out'], t['res'] = t['sl'], 'SL'; cerr = True
            elif hi_ >= t['tp']: t['out'], t['res'] = t['tp'], 'TP'; cerr = True
        else:
            if hi_ >= t['sl']: t['out'], t['res'] = t['sl'], 'SL'; cerr = True
            elif lo_ <= t['tp']: t['out'], t['res'] = t['tp'], 'TP'; cerr = True
        if cerr:
            d_ = (t['out'] - t['ent']) if t['dir'] == 'BUY' else (t['ent'] - t['out'])
            t['pnl'] = d_ * VP[t['sim']] * t['lotes'] - SPREAD[t['sim']] * t['lotes']
            t['cierre'] = ts
            pnl_dia[dia] += t['pnl']; trades.append(t)
        else:
            sig.append(t)
    abiertos = sig

    if et.hour == HORA_FIN and abiertos:
        for t in abiertos:
            df = H1[t['sim']]
            pc = float(df.loc[ts]['close']) if ts in df.index else t['ent']
            d_ = (pc - t['ent']) if t['dir'] == 'BUY' else (t['ent'] - pc)
            t['out'], t['res'] = pc, 'CIERRE'
            t['pnl'] = d_ * VP[t['sim']] * t['lotes'] - SPREAD[t['sim']] * t['lotes']
            t['cierre'] = ts
            pnl_dia[dia] += t['pnl']; trades.append(t)
        abiertos = []
        continue

    if et.weekday() >= 5 or not (HORA_INI <= et.hour < HORA_FIN): continue
    if pnl_dia[dia] <= -STOP_DIARIO: continue
    ab = {t['sim'] for t in abiertos}
    if len(ab) >= MAX_TRADES: continue

    for sim in MULT:
        if sim in ab: continue
        df = H1[sim]
        if ts not in df.index: continue
        f = df.loc[ts]; d1 = D1[sim]
        pr = d1.index[d1.index <= ts]
        if len(pr) == 0: continue
        dr = senal(sim, f, d1.loc[pr[-1]])
        if dr is None: continue
        cl = float(f['close']); atr = float(f['ATR'])
        sld, tpd = atr * SL_MULT, atr * TP_MULT
        lotes = LOTES_BASE * MULT[sim]
        abiertos.append({
            'sim': sim, 'dir': dr, 'apertura': ts, 'ent': cl, 'lotes': round(lotes, 2),
            'sl': cl - sld if dr == 'BUY' else cl + sld,
            'tp': cl + tpd if dr == 'BUY' else cl - tpd,
            'pnl': 0.0, 'res': None, 'cierre': None,
        })
        ab.add(sim)

for t in abiertos:
    pc = float(H1[t['sim']]['close'].iloc[-1])
    d_ = (pc - t['ent']) if t['dir'] == 'BUY' else (t['ent'] - pc)
    t['out'], t['res'] = pc, 'ABIERTA'
    t['pnl'] = d_ * VP[t['sim']] * t['lotes'] - SPREAD[t['sim']] * t['lotes']
    t['cierre'] = H1[t['sim']].index[-1]
    trades.append(t)

bot = pd.DataFrame(trades)
if len(bot):
    bot = bot.sort_values('apertura').reset_index(drop=True)
    bot['uk'] = bot['apertura'].dt.tz_convert(UK)
    bot['dia'] = bot['uk'].dt.date
    bot['minutos'] = (bot['cierre'] - bot['apertura']).dt.total_seconds() / 60
    bot['acum'] = bot['pnl'].cumsum()
    bot['dd'] = bot['acum'] - bot['acum'].cummax()

# ================================================================
# 2. OPERACIONES MANUALES REALES
# ================================================================
deals = mt5.history_deals_get(INICIO, datetime.now(pytz.UTC) + timedelta(hours=6))
d = pd.DataFrame([{
    'position': x.position_id, 'time': x.time, 'type': x.type, 'entry': x.entry,
    'symbol': x.symbol, 'volume': x.volume, 'price': x.price,
    'profit': x.profit, 'commission': x.commission, 'swap': x.swap,
} for x in deals]) if deals else pd.DataFrame()

ops = []
if len(d):
    d['dt'] = pd.to_datetime(d['time'], unit='s', utc=True)
    d = d[d['volume'] > 0]
    for pid, g in d.groupby('position'):
        g = g.sort_values('dt')
        ab_ = g[g['entry'] == 0]; ci = g[g['entry'] == 1]
        if len(ab_) == 0 or len(ci) == 0: continue
        a = ab_.iloc[0]; c = ci.iloc[-1]
        ops.append({
            'sim': a['symbol'], 'dir': 'BUY' if a['type'] == 0 else 'SELL',
            'lotes': a['volume'], 'apertura': a['dt'], 'cierre': c['dt'],
            'ent': a['price'], 'out': c['price'],
            'minutos': (c['dt'] - a['dt']).total_seconds() / 60,
            'pnl': g['profit'].sum() + g['commission'].sum() + g['swap'].sum(),
        })

man = pd.DataFrame(ops)
if len(man):
    man = man.sort_values('apertura').reset_index(drop=True)
    man['uk'] = man['apertura'].dt.tz_convert(UK)
    man['dia'] = man['uk'].dt.date
    man['acum'] = man['pnl'].cumsum()
    man['dd'] = man['acum'] - man['acum'].cummax()

info = mt5.account_info()
pos = mt5.positions_get()
flot = sum(p.profit for p in pos) if pos else 0.0

# ================================================================
# RESULTADOS
# ================================================================
print('#' * 78)
print('BOT v15  vs  OPERATIVA MANUAL')
print('Periodo: 07/09/2026 al ' + datetime.now(UK).strftime('%d/%m/%Y %H:%M'))
print('#' * 78)


def resumen(df, nombre, flotante=0.0):
    if df is None or len(df) == 0:
        print('')
        print(nombre + ': sin operaciones')
        return
    g = df[df['pnl'] > 0]; p = df[df['pnl'] <= 0]
    tot = df['pnl'].sum()
    print('')
    print(nombre)
    print('-' * 78)
    print('  Operaciones:        ' + str(len(df)))
    print('  Ganadoras:          ' + str(len(g)) + '  (' + str(round(len(g)/len(df)*100,1)) + '%)')
    print('  P&L realizado:      ' + str(round(tot, 2)))
    if flotante:
        print('  Flotante abierto:   ' + str(round(flotante, 2)))
        print('  P&L REAL:           ' + str(round(tot + flotante, 2)))
    print('  Retorno sobre ' + str(int(DEPOSITOS)) + ':  ' + str(round((tot + flotante)/DEPOSITOS*100, 2)) + '%')
    print('  Media por operacion:' + str(round(df['pnl'].mean(), 2)).rjust(9))
    if len(g): print('  Ganancia media:     ' + str(round(g['pnl'].mean(), 2)))
    if len(p): print('  Perdida media:      ' + str(round(p['pnl'].mean(), 2)))
    print('  Mejor:              ' + str(round(df['pnl'].max(), 2)))
    print('  Peor:               ' + str(round(df['pnl'].min(), 2)))
    print('  Drawdown maximo:    ' + str(round(df['dd'].min(), 2)))
    print('  Duracion mediana:   ' + str(round(df['minutos'].median(), 1)) + ' min')
    print('  Duracion maxima:    ' + str(round(df['minutos'].max()/60, 1)) + ' horas')
    if len(p) and p['pnl'].sum() != 0:
        print('  Profit factor:      ' + str(round(g['pnl'].sum()/abs(p['pnl'].sum()), 2)))


resumen(bot, 'BOT v15  (0.042 base, SL 2xATR, TP 3xATR)')
resumen(man, 'MANUAL  (operativa real)', flot)

# --- comparacion directa ---
print('')
print('=' * 78)
print('COMPARACION')
print('=' * 78)
tb = bot['pnl'].sum() if len(bot) else 0.0
tm = man['pnl'].sum() if len(man) else 0.0
print('  ' + 'CONCEPTO'.ljust(26) + 'BOT'.rjust(15) + 'MANUAL'.rjust(15) + 'DIFERENCIA'.rjust(15))
print('  ' + '-' * 72)
def fila(nombre, a, b, dec=2):
    dif = a - b
    print('  ' + nombre.ljust(26) + str(round(a,dec)).rjust(15) + str(round(b,dec)).rjust(15) + str(round(dif,dec)).rjust(15))

fila('Operaciones', len(bot) if len(bot) else 0, len(man) if len(man) else 0, 0)
fila('P&L realizado', tb, tm)
fila('P&L real (con flotante)', tb, tm + flot)
if len(bot) and len(man):
    fila('Win rate %', len(bot[bot['pnl']>0])/len(bot)*100, len(man[man['pnl']>0])/len(man)*100, 1)
    fila('Media por operacion', bot['pnl'].mean(), man['pnl'].mean())
    fila('Drawdown maximo', bot['dd'].min(), man['dd'].min())
    fila('Duracion mediana min', bot['minutos'].median(), man['minutos'].median(), 1)

# --- por dia ---
print('')
print('P&L POR DIA')
print('-' * 78)
db = bot.groupby('dia')['pnl'].sum() if len(bot) else pd.Series(dtype=float)
dm = man.groupby('dia')['pnl'].sum() if len(man) else pd.Series(dtype=float)
dias = sorted(set(list(db.index) + list(dm.index)))
print('  ' + 'DIA'.ljust(14) + 'BOT'.rjust(13) + 'MANUAL'.rjust(13) + '  MEJOR')
for x in dias:
    b_ = db.get(x, 0.0); m_ = dm.get(x, 0.0)
    mejor = 'bot' if b_ > m_ else ('manual' if m_ > b_ else '=')
    print('  ' + x.strftime('%d/%m %a').ljust(14) + str(round(b_,2)).rjust(13) + str(round(m_,2)).rjust(13) + '  ' + mejor)
print('  ' + '-' * 60)
print('  ' + 'TOTAL'.ljust(14) + str(round(tb,2)).rjust(13) + str(round(tm,2)).rjust(13))

# --- operaciones del bot ---
if len(bot):
    print('')
    print('OPERACIONES QUE HABRIA HECHO EL BOT')
    print('-' * 78)
    print('  FECHA        SIMBOLO  DIR   LOTES  ENTRADA     SALIDA      RES      P&L')
    for _, r in bot.iterrows():
        print('  ' + r['uk'].strftime('%d/%m %H:%M') + '  ' + r['sim'].ljust(8) +
              r['dir'].ljust(6) + str(r['lotes']).ljust(7) +
              str(round(r['ent'],2)).ljust(12) + str(round(r['out'],2)).ljust(12) +
              str(r['res']).ljust(9) + str(round(r['pnl'],2)).rjust(9))

print('')
print('#' * 78)
print('CUENTA REAL')
print('  Balance ' + str(round(info.balance,2)) + ' | Equity ' + str(round(info.equity,2)) +
      ' | Depositos ' + str(int(DEPOSITOS)))
print('#' * 78)
mt5.shutdown()