# -*- coding: utf-8 -*-
# ================================================================
# ¿ENTRO O NO? — Validador de entrada
#
# Construido desde los errores reales del 8/9/2026:
#   US30 BUY   -> entraste con RSI M5 en 80 (impulso agotado)
#   XAUUSD SELL-> entraste con el flujo ya equilibrado
#   Brent SELL -> contra D1 y H1 alcistas
#   BTC BUY    -> quedo desnudo con H1 girando bajista
#
# Uso:
#   python entro.py oro buy
#   python entro.py dow sell
#   python entro.py nasdaq buy
#   python entro.py                 -> escanea los 5 y dice donde SI se puede
# ================================================================

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import sys
from datetime import datetime
import pytz

MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'
UK = pytz.timezone('Europe/London')

ALIAS = {'ORO':'XAUUSD','GOLD':'XAUUSD','XAU':'XAUUSD',
         'DOW':'US30','US30':'US30',
         'NASDAQ':'NAS100','NAS':'NAS100','NAS100':'NAS100',
         'BRENT':'SpotBrent','SPOTBRENT':'SpotBrent',
         'BTC':'BTCUSD','BITCOIN':'BTCUSD','BTCUSD':'BTCUSD'}
TODOS = ['XAUUSD','US30','NAS100','SpotBrent','BTCUSD']
NOMBRES = {'XAUUSD':'Oro','US30':'Dow','NAS100':'Nasdaq','SpotBrent':'Brent','BTCUSD':'Bitcoin'}


def sesgo(sim, tf, n=250):
    r = mt5.copy_rates_from_pos(sim, tf, 0, n)
    if r is None or len(r) < 60: return 'NEUTRO', 0
    d = pd.DataFrame(r); c = d['close']
    ma10 = c.rolling(10).mean().iloc[-1]; ma20 = c.rolling(20).mean().iloc[-1]
    dl = c.diff()
    g = dl.where(dl>0,0.0).rolling(14).mean(); p = (-dl.where(dl<0,0.0)).rolling(14).mean()
    rsi = (100-(100/(1+g/p.replace(0,1e-10)))).iloc[-1]
    e12 = c.ewm(span=12,adjust=False).mean(); e26 = c.ewm(span=26,adjust=False).mean()
    mac = (e12-e26).iloc[-1]; sig = (e12-e26).ewm(span=9,adjust=False).mean().iloc[-1]
    ll = d['low'].rolling(14).min().iloc[-1]; hh = d['high'].rolling(14).max().iloc[-1]
    st = (c.iloc[-1]-ll)/((hh-ll) if hh!=ll else 1e-9)*100
    ao = (c.rolling(5).mean()-c.rolling(34).mean()).iloc[-1]
    n_ = int(ma10>ma20)+int(rsi>30)+int(mac>sig)+int(st>50)+int(ao>0)
    return ('ALCISTA' if n_>=4 else ('BAJISTA' if n_<=1 else 'MIXTO')), n_


def rsi_tf(sim, tf, n=100):
    r = mt5.copy_rates_from_pos(sim, tf, 0, n)
    if r is None or len(r) < 20: return 50.0
    c = pd.DataFrame(r)['close']
    dl = c.diff()
    g = dl.where(dl>0,0.0).rolling(14).mean(); p = (-dl.where(dl<0,0.0)).rolling(14).mean()
    return float((100-(100/(1+g/p.replace(0,1e-10)))).iloc[-1])


def flujo(sim, mins):
    r = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_M1, 0, mins+2)
    if r is None or len(r) < 3: return 50.0
    d = pd.DataFrame(r).tail(mins)
    rg = (d['high']-d['low']).replace(0,1e-9)
    comp = ((d['close']-d['low'])/rg*d['tick_volume']).sum()
    vend = ((d['high']-d['close'])/rg*d['tick_volume']).sum()
    tot = comp+vend
    return round(comp/tot*100,1) if tot else 50.0


def niveles(sim, horas=96, paso_pct=0.25):
    r = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_H1, 0, horas)
    if r is None or len(r) < 20: return None
    d = pd.DataFrame(r)
    t = mt5.symbol_info_tick(sim); precio = t.bid
    paso = precio*paso_pct/100
    lo, hi = float(d['low'].min()), float(d['high'].max())
    niv = np.arange(np.floor(lo/paso)*paso, np.ceil(hi/paso)*paso+paso, paso)
    perf = {round(n,4):0.0 for n in niv}
    for _, v in d.iterrows():
        l_, h_ = float(v['low']), float(v['high'])
        dentro = [n for n in perf if l_ <= n <= h_]
        if not dentro: continue
        pn = float(v['tick_volume'])/len(dentro)
        for n in dentro: perf[n] += pn
    maxv = max(perf.values()) if perf else 1
    if maxv == 0: return None
    out = [{'precio':n,'fuerza':round(v/maxv*100),'dist_pct':(n-precio)/precio*100} for n,v in perf.items()]
    return {'precio':precio,'niveles':out}


def atr_rel(sim):
    r = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_H1, 0, 250)
    if r is None or len(r) < 60: return 1.0
    d = pd.DataFrame(r); c,h,l = d['close'],d['high'],d['low']
    tr = pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    a = tr.rolling(14).mean()
    m = a.rolling(200).mean()
    if pd.isna(m.iloc[-1]) or m.iloc[-1] == 0: return 1.0
    return round(float(a.iloc[-1]/m.iloc[-1]), 2)


# ================================================================
# EVALUAR
# ================================================================
def evaluar(sim, direccion):
    """direccion: 'BUY' o 'SELL'. Devuelve dict con las 6 condiciones."""
    if not mt5.symbol_select(sim, True): return None
    nv = niveles(sim)
    if nv is None: return None
    precio = nv['precio']

    s_d1, n_d1 = sesgo(sim, mt5.TIMEFRAME_D1, 120)
    s_h1, n_h1 = sesgo(sim, mt5.TIMEFRAME_H1)
    rsi_m5  = rsi_tf(sim, mt5.TIMEFRAME_M5)
    rsi_h1  = rsi_tf(sim, mt5.TIMEFRAME_H1)
    f5  = flujo(sim, 5)
    f15 = flujo(sim, 15)
    ar  = atr_rel(sim)

    cerca = [n for n in nv['niveles'] if n['fuerza'] >= 70 and abs(n['dist_pct']) <= 0.35]
    sop = [n for n in cerca if n['dist_pct'] < 0]
    res = [n for n in cerca if n['dist_pct'] > 0]

    C = []   # (nombre, cumple, detalle)

    # 1 — nunca contra el D1
    if direccion == 'BUY':
        ok = s_d1 == 'ALCISTA'
        C.append(('1. D1 a favor', ok, 'D1 ' + s_d1 + (' -> permite compras' if ok else ' -> NO compres')))
    else:
        ok = s_d1 == 'BAJISTA'
        C.append(('1. D1 a favor', ok, 'D1 ' + s_d1 + (' -> permite ventas' if ok else ' -> NO vendas')))

    # 2 — H1 no contradice
    if direccion == 'BUY':
        ok = s_h1 != 'BAJISTA'
        C.append(('2. H1 no contradice', ok, 'H1 ' + s_h1))
    else:
        ok = s_h1 != 'ALCISTA'
        C.append(('2. H1 no contradice', ok, 'H1 ' + s_h1))

    # 3 — precio en el nivel, no en el medio
    if direccion == 'BUY':
        ok = len(sop) > 0
        det = ('soporte ' + str(round(max(sop,key=lambda x:x['fuerza'])['precio'],3)) +
               ' al ' + str(max(sop,key=lambda x:x['fuerza'])['fuerza']) + '%') if ok else 'sin soporte fuerte a menos de 0.35%'
        C.append(('3. Precio EN el nivel', ok, det))
    else:
        ok = len(res) > 0
        det = ('resistencia ' + str(round(max(res,key=lambda x:x['fuerza'])['precio'],3)) +
               ' al ' + str(max(res,key=lambda x:x['fuerza'])['fuerza']) + '%') if ok else 'sin resistencia fuerte a menos de 0.35%'
        C.append(('3. Precio EN el nivel', ok, det))

    # 4 — flujo a favor
    if direccion == 'BUY':
        ok = f5 >= 55
        C.append(('4. Flujo a favor', ok, 'flujo 5min ' + str(f5) + '% comprador'))
    else:
        ok = f5 <= 45
        C.append(('4. Flujo a favor', ok, 'flujo 5min ' + str(round(100-f5,1)) + '% vendedor'))

    # 5 — momentum NO agotado  (el error del US30 con RSI 80)
    if direccion == 'BUY':
        ok = rsi_m5 < 72
        C.append(('5. Momentum no agotado', ok, 'RSI M5 ' + str(round(rsi_m5,1)) + (' -> hay recorrido' if ok else ' -> SOBRECOMPRA, llegas tarde')))
    else:
        ok = rsi_m5 > 28
        C.append(('5. Momentum no agotado', ok, 'RSI M5 ' + str(round(rsi_m5,1)) + (' -> hay recorrido' if ok else ' -> SOBREVENTA, llegas tarde')))

    # 6 — volatilidad operable
    ok = 0.6 <= ar <= 1.6
    C.append(('6. Volatilidad normal', ok, 'ATR relativo ' + str(ar) +
              (' -> normal' if ok else (' -> DEMASIADO BAJA' if ar < 0.6 else ' -> DEMASIADO ALTA'))))

    cumple = sum(1 for _,o,_ in C if o)
    obligatorias = C[0][1] and C[4][1]      # D1 a favor + momentum no agotado

    if cumple >= 5 and obligatorias:
        veredicto, color = 'ENTRAR', 'SI'
    elif cumple == 4 and obligatorias:
        veredicto, color = 'ESPERAR — falta poco', 'CASI'
    else:
        veredicto, color = 'NO ENTRAR', 'NO'

    # objetivo y stop sugeridos
    objetivo = stop = None
    if direccion == 'BUY':
        arriba = sorted([n for n in nv['niveles'] if n['dist_pct'] > 0.1 and n['fuerza'] >= 60], key=lambda x: x['dist_pct'])
        abajo  = sorted([n for n in nv['niveles'] if n['dist_pct'] < -0.1 and n['fuerza'] >= 60], key=lambda x: -x['dist_pct'])
        if arriba: objetivo = arriba[0]['precio']
        if abajo:  stop = abajo[0]['precio']
    else:
        abajo  = sorted([n for n in nv['niveles'] if n['dist_pct'] < -0.1 and n['fuerza'] >= 60], key=lambda x: -x['dist_pct'])
        arriba = sorted([n for n in nv['niveles'] if n['dist_pct'] > 0.1 and n['fuerza'] >= 60], key=lambda x: x['dist_pct'])
        if abajo:  objetivo = abajo[0]['precio']
        if arriba: stop = arriba[0]['precio']

    return {'sim':sim,'dir':direccion,'precio':precio,'cond':C,'cumple':cumple,
            'veredicto':veredicto,'color':color,'objetivo':objetivo,'stop':stop,
            's_d1':s_d1,'s_h1':s_h1,'f5':f5,'f15':f15,'rsi_m5':rsi_m5,'atr_rel':ar}


def mostrar(r):
    print('')
    print('=' * 72)
    print(NOMBRES.get(r['sim'], r['sim']).upper() + '  ' + r['dir'] + '   precio ' + str(round(r['precio'], 3)))
    print('=' * 72)
    for nombre, ok, det in r['cond']:
        print(('  [OK] ' if ok else '  [NO] ') + nombre.ljust(26) + det)
    print('  ' + '-' * 68)
    print('  Cumple ' + str(r['cumple']) + '/6   >>>  ' + r['veredicto'])
    if r['color'] == 'SI':
        print('')
        if r['objetivo']: print('  Objetivo sugerido: ' + str(round(r['objetivo'], 3)))
        if r['stop']:     print('  Stop sugerido:     ' + str(round(r['stop'], 3)))
    print('=' * 72)


# ================================================================
# MAIN
# ================================================================
if not mt5.initialize(MT5_PATH):
    print('Error MT5'); raise SystemExit

args = sys.argv[1:]
print('')
print('¿ENTRO O NO?   ' + datetime.now(UK).strftime('%d/%m %H:%M UK'))

if len(args) >= 2:
    sim = ALIAS.get(args[0].upper(), args[0])
    d = 'BUY' if args[1].upper() in ('BUY','COMPRA','LARGO','LONG') else 'SELL'
    r = evaluar(sim, d)
    if r is None: print('Simbolo no valido: ' + sim)
    else: mostrar(r)
else:
    print('Escaneando los 5 instrumentos en ambas direcciones...')
    buenos = []
    casi = []
    for sim in TODOS:
        for d in ['BUY','SELL']:
            r = evaluar(sim, d)
            if r is None: continue
            if r['color'] == 'SI': buenos.append(r)
            elif r['color'] == 'CASI': casi.append(r)
    if buenos:
        print('')
        print('#' * 72)
        print('OPORTUNIDADES VALIDAS')
        print('#' * 72)
        for r in buenos: mostrar(r)
    else:
        print('')
        print('  Ninguna entrada cumple las condiciones ahora mismo.')
    if casi:
        print('')
        print('CERCA (falta 1 condicion):')
        for r in casi:
            falta = [n for n,o,_ in r['cond'] if not o]
            print('  ' + NOMBRES.get(r['sim'],r['sim']).ljust(9) + r['dir'].ljust(5) +
                  ' | falta: ' + ', '.join(f.split('. ')[1] for f in falta))
    print('')
    print('Regla: si no dice ENTRAR, no entras. Sin excepciones.')

mt5.shutdown()