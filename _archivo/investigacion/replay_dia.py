# -*- coding: utf-8 -*-
# ================================================================
# REPLAY DEL DIA — v15 BASE vs MEJORAS
#
# Reproduce lo que habria hecho el bot HOY (o los ultimos N dias)
# con la configuracion actual y con las mejoras validadas,
# usando datos reales de MT5 Pepperstone.
#
# Uso:
#   python replay_dia.py           -> hoy
#   python replay_dia.py 5         -> ultimos 5 dias
#   python replay_dia.py 20        -> ultimos 20 dias
# ================================================================

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import sys
from datetime import datetime, timedelta
import pytz

MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'
UK = pytz.timezone('Europe/London')
ET = pytz.timezone('America/New_York')
DIAS = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 1

VP   = {'XAUUSD':100.0, 'US30':1.0, 'NAS100':1.0, 'US500':1.0, 'SpotBrent':100.0, 'GER40':1.16}
SPR  = {'XAUUSD':23.0,  'US30':2.3, 'NAS100':1.3, 'US500':0.4, 'SpotBrent':5.2,   'GER40':1.04}
MULT = {'XAUUSD':1.0,   'US30':10.0,'NAS100':10.0,'US500':10.0,'SpotBrent':10.0,  'GER40':8.6}
BREAKOUT = ('NAS100','US30','US500','GER40')

# ---------------- CONFIGURACIONES ----------------
CONFIGS = {
    'v15 ACTUAL': {
        'instrumentos': ['XAUUSD','US30','NAS100'],
        'sl_mult': 2.0, 'tp_mult': 3.0, 'max_trades': 3,
        'meta': 300.0, 'stop': 200.0,
        'hora_ini': 9, 'hora_fin': 16,
        'lotes': 0.042, 'vix_max': 25.0,
    },
    'v16 SL3/TP3': {
        'instrumentos': ['XAUUSD','US30','NAS100'],
        'sl_mult': 3.0, 'tp_mult': 3.0, 'max_trades': 3,
        'meta': 1e9, 'stop': 200.0,
        'hora_ini': 9, 'hora_fin': 16,
        'lotes': 0.028, 'vix_max': None,
    },
    'v16 + 6 instrumentos': {
        'instrumentos': ['XAUUSD','US30','NAS100','US500','GER40','SpotBrent'],
        'sl_mult': 3.0, 'tp_mult': 3.0, 'max_trades': 3,
        'meta': 1e9, 'stop': 200.0,
        'hora_ini': 9, 'hora_fin': 16,
        'lotes': 0.028, 'vix_max': None,
    },
    'v16 + hora_fin 17': {
        'instrumentos': ['XAUUSD','US30','NAS100','US500','GER40','SpotBrent'],
        'sl_mult': 3.0, 'tp_mult': 3.0, 'max_trades': 3,
        'meta': 1e9, 'stop': 200.0,
        'hora_ini': 9, 'hora_fin': 17,
        'lotes': 0.028, 'vix_max': None,
    },
}

if not mt5.initialize(MT5_PATH):
    print('Error MT5'); raise SystemExit

hasta = datetime.now(pytz.UTC)
desde = hasta - timedelta(days=DIAS + 25)   # margen para indicadores

# ---------------- DATOS ----------------
def cargar(sim):
    r1 = mt5.copy_rates_range(sim, mt5.TIMEFRAME_H1, desde, hasta)
    rd = mt5.copy_rates_range(sim, mt5.TIMEFRAME_D1, desde - timedelta(days=30), hasta)
    if r1 is None or rd is None or len(r1) < 60: return None, None
    h = pd.DataFrame(r1); h['time'] = pd.to_datetime(h['time'], unit='s', utc=True)
    h = h.set_index('time').sort_index()
    c, hi, lo = h['close'], h['high'], h['low']
    h['SMA20'] = c.rolling(20).mean(); h['SMA200'] = c.rolling(200).mean()
    dl = c.diff()
    g = dl.where(dl>0,0.0).rolling(14).mean(); p = (-dl.where(dl<0,0.0)).rolling(14).mean()
    h['RSI'] = 100-(100/(1+g/p.replace(0,1e-10)))
    tr = pd.concat([hi-lo,(hi-c.shift()).abs(),(lo-c.shift()).abs()],axis=1).max(axis=1)
    h['ATR'] = tr.rolling(14).mean()
    h['MAX3'] = hi.shift(1).rolling(3).max()
    h['MIN3'] = lo.shift(1).rolling(3).min()
    h = h.dropna()

    d = pd.DataFrame(rd); d['time'] = pd.to_datetime(d['time'], unit='s', utc=True)
    d = d.set_index('time').sort_index()
    cd = d['close']
    d['R'] = cd.rolling(5).mean(); d['L'] = cd.rolling(10).mean()
    d = d.dropna()
    def cls(r):
        if r['close']>r['R'] and r['close']>r['L']: return 'BUY'
        if r['close']<r['R'] and r['close']<r['L']: return 'SELL'
        return 'NEUTRO'
    return h, d.apply(cls, axis=1)

TODOS = ['XAUUSD','US30','NAS100','US500','GER40','SpotBrent']
H1, D1 = {}, {}
print('=' * 84)
print('REPLAY — ULTIMOS ' + str(DIAS) + ' DIA(S)')
print('=' * 84)
for s in TODOS:
    if not mt5.symbol_select(s, True): continue
    h, d = cargar(s)
    if h is None: print(s.ljust(11) + 'sin datos'); continue
    H1[s], D1[s] = h, d
    print(s.ljust(11) + str(len(h)).rjust(5) + ' velas H1')
mt5.shutdown()

if not H1:
    print('Sin datos'); raise SystemExit

corte = hasta - timedelta(days=DIAS)


# ---------------- MOTOR ----------------
def senal(sim, fila, tend, p):
    close = float(fila['close']); atr = float(fila['ATR'])
    ap = atr/close*100
    if sim in BREAKOUT:
        if ap > 2.0: return None
        if tend=='BUY'  and close > float(fila['MAX3']): return 'BUY'
        if tend=='SELL' and close < float(fila['MIN3']): return 'SELL'
        return None
    if ap > 1.5 or ap < 0.1: return None
    s20,s200,rsi = float(fila['SMA20']), float(fila['SMA200']), float(fila['RSI'])
    if tend=='BUY'  and close>s20 and close>s200 and 55<rsi<85: return 'BUY'
    if tend=='SELL' and close<s20 and close<s200 and 25<rsi<45: return 'SELL'
    return None


def replay(p, detalle=False):
    inst = [s for s in p['instrumentos'] if s in H1]
    trades, abiertos = [], []
    pnl_dia = {}
    todas = sorted(set().union(*[set(H1[s].index) for s in inst]))
    todas = [t for t in todas if t >= corte]

    for ts in todas:
        et = ts.tz_convert(ET); dia = et.date()
        if dia not in pnl_dia: pnl_dia[dia] = 0.0

        siguen = []
        for t in abiertos:
            df = H1.get(t['sim'])
            if df is None or ts not in df.index: siguen.append(t); continue
            b = df.loc[ts]; hi, lo = float(b['high']), float(b['low'])
            cerr = False
            if t['dir']=='BUY':
                if lo<=t['sl']: t['out'],t['res'] = t['sl'],'SL'; cerr=True
                elif hi>=t['tp']: t['out'],t['res'] = t['tp'],'TP'; cerr=True
            else:
                if hi>=t['sl']: t['out'],t['res'] = t['sl'],'SL'; cerr=True
                elif lo<=t['tp']: t['out'],t['res'] = t['tp'],'TP'; cerr=True
            if cerr:
                dif = (t['out']-t['ent']) if t['dir']=='BUY' else (t['ent']-t['out'])
                t['pnl'] = dif*VP[t['sim']]*t['lotes'] - SPR[t['sim']]*t['lotes']
                t['hora_out'] = ts
                pnl_dia[dia] += t['pnl']; trades.append(t)
            else: siguen.append(t)
        abiertos = siguen

        if et.hour == p['hora_fin'] and abiertos:
            for t in abiertos:
                df = H1.get(t['sim'])
                pc = float(df.loc[ts]['close']) if (df is not None and ts in df.index) else t['ent']
                dif = (pc-t['ent']) if t['dir']=='BUY' else (t['ent']-pc)
                t['out'],t['res'] = pc,'CIERRE'
                t['pnl'] = dif*VP[t['sim']]*t['lotes'] - SPR[t['sim']]*t['lotes']
                t['hora_out'] = ts
                pnl_dia[dia] += t['pnl']; trades.append(t)
            abiertos = []
            continue

        if et.weekday() >= 5: continue
        if not (p['hora_ini'] <= et.hour < p['hora_fin']): continue
        if pnl_dia[dia] >= p['meta'] or pnl_dia[dia] <= -p['stop']: continue

        ab = {t['sim'] for t in abiertos}
        if len(ab) >= p['max_trades']: continue

        for sim in inst:
            if sim in ab: continue
            if len(ab) >= p['max_trades']: break
            df = H1[sim]
            if ts not in df.index: continue
            fila = df.loc[ts]
            d1 = D1.get(sim)
            if d1 is None: continue
            prev = d1.index[d1.index <= ts]
            if len(prev)==0: continue
            dr = senal(sim, fila, d1.loc[prev[-1]], p)
            if dr is None: continue
            lotes = round(p['lotes']*MULT[sim], 2)
            if lotes <= 0: continue
            close = float(fila['close']); atr = float(fila['ATR'])
            sld, tpd = atr*p['sl_mult'], atr*p['tp_mult']
            if tpd*VP[sim]*lotes <= SPR[sim]*lotes: continue
            abiertos.append({'sim':sim,'dir':dr,'hora':ts,'ent':close,
                'sl': close-sld if dr=='BUY' else close+sld,
                'tp': close+tpd if dr=='BUY' else close-tpd,
                'lotes':lotes,'pnl':0.0,'res':None})
            ab.add(sim)

    # abiertas al final
    for t in abiertos:
        df = H1.get(t['sim'])
        pc = float(df['close'].iloc[-1])
        dif = (pc-t['ent']) if t['dir']=='BUY' else (t['ent']-pc)
        t['out'],t['res'] = pc,'ABIERTA'
        t['pnl'] = dif*VP[t['sim']]*t['lotes'] - SPR[t['sim']]*t['lotes']
        t['hora_out'] = None
        trades.append(t)

    if not trades: return None, None
    return pd.DataFrame(trades), pnl_dia


# ---------------- EJECUTAR ----------------
resumen = []
for nombre, p in CONFIGS.items():
    t, pd_dia = replay(p)
    print('')
    print('=' * 84)
    print(nombre)
    print('  lotes base ' + str(p['lotes']) + ' | SL ' + str(p['sl_mult']) + 'xATR | TP ' + str(p['tp_mult']) +
          'xATR | horario ' + str(p['hora_ini']) + '-' + str(p['hora_fin']) + ' ET' +
          (' | meta ' + str(int(p['meta'])) if p['meta'] < 1e8 else ' | sin meta'))
    print('=' * 84)
    if t is None or len(t) == 0:
        print('  No habria operado')
        resumen.append({'config':nombre,'trades':0,'PnL':0.0,'WR':0})
        continue
    print('  HORA UK      | SIMBOLO   | DIR  | LOTES | ENTRADA     | SALIDA      | RES     | P&L')
    print('  ' + '-'*80)
    for _, r in t.iterrows():
        hh = r['hora'].tz_convert(UK).strftime('%d/%m %H:%M')
        print('  ' + hh.ljust(12) + ' | ' + r['sim'].ljust(9) + ' | ' + r['dir'].ljust(4) + ' | ' +
              str(r['lotes']).ljust(5) + ' | ' + str(round(r['ent'],2)).ljust(11) + ' | ' +
              str(round(r['out'],2)).ljust(11) + ' | ' + str(r['res']).ljust(7) + ' | ' +
              str(round(r['pnl'],2)).rjust(9))
    print('  ' + '-'*80)
    gan = len(t[t['pnl']>0])
    print('  Trades: ' + str(len(t)) + ' | Ganadores: ' + str(gan) + '/' + str(len(t)) +
          ' | P&L: ' + str(round(t['pnl'].sum(),2)))
    print('')
    for s in sorted(t['sim'].unique()):
        g = t[t['sim']==s]
        print('    ' + s.ljust(11) + str(len(g)).rjust(3) + ' trades | ' + str(round(g['pnl'].sum(),2)).rjust(10))
    resumen.append({'config':nombre,'trades':len(t),'PnL':round(t['pnl'].sum(),2),
                    'WR':round(gan/len(t)*100,1)})

print('')
print('=' * 84)
print('COMPARATIVA')
print('=' * 84)
df = pd.DataFrame(resumen)
base = df[df['config']=='v15 ACTUAL']['PnL'].values
if len(base):
    df['vs v15'] = (df['PnL'] - base[0]).round(2)
print(df.to_string(index=False))
print('')
print('Tu resultado manual hoy: consultalo con ver_trades_hoy.py')
print('=' * 84)