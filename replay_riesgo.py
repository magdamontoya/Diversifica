# -*- coding: utf-8 -*-
# ================================================================
# REPLAY — LOTAJE POR RIESGO FIJO
#
# Cambio clave: el lotaje se calcula desde el riesgo en dolares,
# no desde un multiplicador por instrumento.
#
#   lotes = RIESGO / (SL_mult * ATR * valor_punto)
#
# Asi cada instrumento arriesga lo mismo y el tamaño se adapta
# a la volatilidad del momento.
#
# Uso:
#   python replay_riesgo.py           -> hoy
#   python replay_riesgo.py 20        -> ultimos 20 dias
#   python replay_riesgo.py 90        -> ultimos 90 dias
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
VMIN = {'XAUUSD':0.01,  'US30':0.10,'NAS100':0.10,'US500':0.10,'SpotBrent':0.01,  'GER40':0.10}
VSTEP= {'XAUUSD':0.01,  'US30':0.10,'NAS100':0.10,'US500':0.10,'SpotBrent':0.01,  'GER40':0.10}
BREAKOUT = ('NAS100','US30','US500','GER40')

# ---------------- CONFIGURACIONES ----------------
# riesgo = dolares que se arriesgan en CADA trade (si toca el SL)
CONFIGS = {
    'v15 (SL2/TP3, meta 300)': {
        'instrumentos': ['XAUUSD','US30','NAS100'],
        'sl_mult': 2.0, 'tp_mult': 3.0, 'max_trades': 3,
        'meta': 300.0, 'stop': 200.0, 'hora_ini': 9, 'hora_fin': 16,
        'riesgo': 130.0,
    },
    'v16 (SL3/TP3, sin meta)': {
        'instrumentos': ['XAUUSD','US30','NAS100'],
        'sl_mult': 3.0, 'tp_mult': 3.0, 'max_trades': 3,
        'meta': 1e9, 'stop': 200.0, 'hora_ini': 9, 'hora_fin': 16,
        'riesgo': 130.0,
    },
    'v16 + 6 instrumentos': {
        'instrumentos': ['XAUUSD','US30','NAS100','US500','GER40','SpotBrent'],
        'sl_mult': 3.0, 'tp_mult': 3.0, 'max_trades': 3,
        'meta': 1e9, 'stop': 200.0, 'hora_ini': 9, 'hora_fin': 16,
        'riesgo': 130.0,
    },
    'v16 solo oro + US30': {
        'instrumentos': ['XAUUSD','US30'],
        'sl_mult': 3.0, 'tp_mult': 3.0, 'max_trades': 2,
        'meta': 1e9, 'stop': 200.0, 'hora_ini': 9, 'hora_fin': 16,
        'riesgo': 130.0,
    },
    'v16 riesgo 200': {
        'instrumentos': ['XAUUSD','US30','NAS100'],
        'sl_mult': 3.0, 'tp_mult': 3.0, 'max_trades': 3,
        'meta': 1e9, 'stop': 400.0, 'hora_ini': 9, 'hora_fin': 16,
        'riesgo': 200.0,
    },
}

if not mt5.initialize(MT5_PATH):
    print('Error MT5'); raise SystemExit

hasta = datetime.now(pytz.UTC)
desde = hasta - timedelta(days=DIAS + 25)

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
print('=' * 90)
print('REPLAY CON LOTAJE POR RIESGO — ULTIMOS ' + str(DIAS) + ' DIA(S)')
print('=' * 90)
for s in TODOS:
    if not mt5.symbol_select(s, True): continue
    h, d = cargar(s)
    if h is None: continue
    H1[s], D1[s] = h, d
    print(s.ljust(11) + str(len(h)).rjust(5) + ' velas H1')
mt5.shutdown()
if not H1: raise SystemExit('Sin datos')

corte = hasta - timedelta(days=DIAS)


def calcular_lotes(sim, atr, sl_mult, riesgo):
    """Lotes para que tocar el SL cueste exactamente 'riesgo' dolares."""
    perdida_por_lote = sl_mult * atr * VP[sim]
    if perdida_por_lote <= 0: return 0.0
    l = riesgo / perdida_por_lote
    step = VSTEP[sim]
    l = round(round(l / step) * step, 2)
    return max(l, 0.0) if l >= VMIN[sim] else 0.0


def senal(sim, fila, tend):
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


def replay(p):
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
            dr = senal(sim, fila, d1.loc[prev[-1]])
            if dr is None: continue
            close = float(fila['close']); atr = float(fila['ATR'])
            lotes = calcular_lotes(sim, atr, p['sl_mult'], p['riesgo'])
            if lotes <= 0: continue
            sld, tpd = atr*p['sl_mult'], atr*p['tp_mult']
            if tpd*VP[sim]*lotes <= SPR[sim]*lotes: continue
            abiertos.append({'sim':sim,'dir':dr,'hora':ts,'ent':close,
                'sl': close-sld if dr=='BUY' else close+sld,
                'tp': close+tpd if dr=='BUY' else close-tpd,
                'lotes':lotes,'riesgo_real':round(sld*VP[sim]*lotes,2),
                'pnl':0.0,'res':None})
            ab.add(sim)

    for t in abiertos:
        df = H1.get(t['sim'])
        pc = float(df['close'].iloc[-1])
        dif = (pc-t['ent']) if t['dir']=='BUY' else (t['ent']-pc)
        t['out'],t['res'] = pc,'ABIERTA'
        t['pnl'] = dif*VP[t['sim']]*t['lotes'] - SPR[t['sim']]*t['lotes']
        trades.append(t)

    if not trades: return None
    return pd.DataFrame(trades)


resumen = []
for nombre, p in CONFIGS.items():
    t = replay(p)
    print('')
    print('=' * 90)
    print(nombre + '   |  riesgo $' + str(int(p['riesgo'])) + ' por trade')
    print('=' * 90)
    if t is None or len(t)==0:
        print('  No habria operado')
        resumen.append({'config':nombre,'trades':0,'PnL':0.0,'WR':0,'exp':0})
        continue
    print('  HORA UK      | SIMBOLO   | DIR  | LOTES | RIESGO | ENTRADA     | RES     | P&L')
    print('  ' + '-'*84)
    for _, r in t.iterrows():
        hh = r['hora'].tz_convert(UK).strftime('%d/%m %H:%M')
        print('  ' + hh.ljust(12) + ' | ' + r['sim'].ljust(9) + ' | ' + r['dir'].ljust(4) + ' | ' +
              str(r['lotes']).ljust(5) + ' | ' + str(round(r['riesgo_real'],0)).rjust(6) + ' | ' +
              str(round(r['ent'],2)).ljust(11) + ' | ' + str(r['res']).ljust(7) + ' | ' +
              str(round(r['pnl'],2)).rjust(9))
    print('  ' + '-'*84)
    gan = len(t[t['pnl']>0])
    print('  Trades: ' + str(len(t)) + ' | Ganadores: ' + str(gan) + '/' + str(len(t)) +
          ' (' + str(round(gan/len(t)*100,1)) + '%) | P&L: ' + str(round(t['pnl'].sum(),2)) +
          ' | expectativa ' + str(round(t['pnl'].mean(),2)))
    print('')
    print('  POR INSTRUMENTO')
    for s in sorted(t['sim'].unique()):
        g = t[t['sim']==s]
        w = len(g[g['pnl']>0])/len(g)*100
        print('    ' + s.ljust(11) + str(len(g)).rjust(3) + ' trades | WR ' + str(round(w,1)).rjust(5) +
              '% | ' + str(round(g['pnl'].sum(),2)).rjust(10) + ' | exp ' + str(round(g['pnl'].mean(),2)))
    resumen.append({'config':nombre,'trades':len(t),'PnL':round(t['pnl'].sum(),2),
                    'WR':round(gan/len(t)*100,1),'exp':round(t['pnl'].mean(),2)})

print('')
print('=' * 90)
print('COMPARATIVA')
print('=' * 90)
df = pd.DataFrame(resumen)
base = df[df['config'].str.startswith('v15')]['PnL'].values
if len(base): df['vs v15'] = (df['PnL'] - base[0]).round(2)
print(df.to_string(index=False))
print('')
print('Con riesgo fijo, la expectativa por trade SI es comparable entre configuraciones.')
print('=' * 90)