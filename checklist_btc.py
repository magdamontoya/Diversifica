# -*- coding: utf-8 -*-
# ================================================================
# CHECKLIST BITCOIN — calibrado para un activo 24/7 y volatil
#
# Diferencias con el checklist normal:
#   - Timeframes M15 / H1 / H4  (no M1 / M5)
#   - Niveles por PERFIL DE VOLUMEN, no por 10 barras
#   - Zonas amplias (+-0.3%) en vez de puntos exactos
#   - Correlacion con NAS100 y dolar
#   - Contexto de sesion (Asia / Europa / EEUU)
#
# Uso:  python checklist_btc.py
#       python checklist_btc.py eth
# ================================================================

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import sys
from datetime import datetime
import pytz

UK = pytz.timezone('Europe/London')
MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'

ALIAS = {'BTC':'BTCUSD', 'ETH':'ETHUSD', 'SOL':'SOLUSD', 'XRP':'XRPUSD'}
arg = sys.argv[1].upper() if len(sys.argv) > 1 else 'BTC'
SIM = ALIAS.get(arg, arg if '.' in arg else arg + 'UST.cfd')

if not mt5.initialize(MT5_PATH):
    print('Error MT5'); raise SystemExit
if not mt5.symbol_select(SIM, True):
    print('Simbolo no encontrado: ' + SIM); mt5.shutdown(); raise SystemExit

tick = mt5.symbol_info_tick(SIM)
precio = float(tick.bid)
ahora = datetime.now(UK)


# ================================================================
def indicadores(tf, n=300):
    r = mt5.copy_rates_from_pos(SIM, tf, 0, n)
    if r is None or len(r) < 60: return None
    d = pd.DataFrame(r)
    c, h, l = d['close'], d['high'], d['low']
    ma10 = c.rolling(10).mean(); ma20 = c.rolling(20).mean(); ma50 = c.rolling(50).mean()
    dl = c.diff()
    g = dl.where(dl>0,0.0).rolling(14).mean(); p = (-dl.where(dl<0,0.0)).rolling(14).mean()
    rsi = 100-(100/(1+g/p.replace(0,1e-10)))
    e12 = c.ewm(span=12,adjust=False).mean(); e26 = c.ewm(span=26,adjust=False).mean()
    macd = e12-e26; sig = macd.ewm(span=9,adjust=False).mean()
    ll = l.rolling(14).min(); hh = h.rolling(14).max()
    st = (c-ll)/(hh-ll).replace(0,1e-10)*100
    ao = c.rolling(5).mean()-c.rolling(34).mean()
    tr = pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    atr = tr.rolling(14).mean()
    n_ = (int(ma10.iloc[-1] > ma20.iloc[-1]) + int(rsi.iloc[-1] > 30) +
          int(macd.iloc[-1] > sig.iloc[-1]) + int(st.iloc[-1] > 50) + int(ao.iloc[-1] > 0))
    return {'n':n_, 'rsi':float(rsi.iloc[-1]), 'macd':float(macd.iloc[-1]),
            'sig':float(sig.iloc[-1]), 'stoch':float(st.iloc[-1]), 'ao':float(ao.iloc[-1]),
            'ma10':float(ma10.iloc[-1]), 'ma20':float(ma20.iloc[-1]),
            'ma50':float(ma50.iloc[-1]) if pd.notna(ma50.iloc[-1]) else 0,
            'atr':float(atr.iloc[-1]), 'atr_pct':float(atr.iloc[-1])/float(c.iloc[-1])*100}


def perfil_volumen(dias=7, paso_pct=0.25):
    velas = dias * 24
    r = mt5.copy_rates_from_pos(SIM, mt5.TIMEFRAME_H1, 0, velas)
    if r is None: return None
    d = pd.DataFrame(r)
    paso = precio * paso_pct / 100
    lo = float(d['low'].min()); hi = float(d['high'].max())
    niv = np.arange(np.floor(lo/paso)*paso, np.ceil(hi/paso)*paso + paso, paso)
    perf = {round(n,1):0.0 for n in niv}
    for _, v in d.iterrows():
        l_, h_ = float(v['low']), float(v['high'])
        vol = float(v['tick_volume'])
        dentro = [n for n in perf if l_ <= n <= h_]
        if not dentro: continue
        pn = vol/len(dentro)
        for n in dentro: perf[n] += pn
    return perf, paso


def sesion_actual():
    h = ahora.hour
    if 0 <= h < 8:   return 'ASIA', 478
    if 8 <= h < 14:  return 'EUROPA', 553
    if 14 <= h < 21: return 'EEUU', 639
    return 'NOCHE', 438


# ================================================================
m15 = indicadores(mt5.TIMEFRAME_M15)
h1  = indicadores(mt5.TIMEFRAME_H1)
h4  = indicadores(mt5.TIMEFRAME_H4)
d1  = indicadores(mt5.TIMEFRAME_D1, 120)

print('=' * 74)
print('CHECKLIST BITCOIN — ' + SIM + '   ' + str(round(precio,2)) + '   ' + ahora.strftime('%H:%M UK'))
print('=' * 74)

# ---------------- 1. TENDENCIA MULTI-TIMEFRAME ----------------
print('')
print('1. TENDENCIA  (el mayor manda)')
print('-' * 74)
peso = 0; total = 0
for nom, x, w in [('D1 ', d1, 4), ('H4 ', h4, 3), ('H1 ', h1, 2), ('M15', m15, 1)]:
    if x is None: continue
    dir_ = 'ALCISTA' if x['n'] >= 4 else ('BAJISTA' if x['n'] <= 1 else 'MIXTO  ')
    peso += (1 if x['n'] >= 4 else (-1 if x['n'] <= 1 else 0)) * w
    total += w
    print('  ' + nom + '  ' + str(x['n']) + '/5  ' + dir_ +
          '   RSI ' + str(round(x['rsi'],1)).rjust(5) +
          '  MACD ' + ('>' if x['macd'] > x['sig'] else '<') +
          '  Stoch ' + str(round(x['stoch'],1)).rjust(5) +
          '  ATR ' + str(round(x['atr_pct'],2)) + '%')
score = peso/total*100 if total else 0
print('')
if score > 40:    ver = 'ALCISTA'
elif score < -40: ver = 'BAJISTA'
else:             ver = 'SIN DIRECCION CLARA'
print('  >>> SESGO PONDERADO: ' + ver + '   (' + str(round(score)) + ')')

# ---------------- 2. NIVELES POR VOLUMEN ----------------
print('')
print('2. NIVELES REALES  (perfil de volumen 7 dias)')
print('-' * 74)
pv = perfil_volumen()
if pv:
    perf, paso = pv
    poc = max(perf, key=perf.get)
    maxv = perf[poc]
    arriba = sorted([(n,v) for n,v in perf.items() if n > precio], key=lambda x:-x[1])[:3]
    abajo  = sorted([(n,v) for n,v in perf.items() if n < precio], key=lambda x:-x[1])[:3]
    print('  POC (precio mas negociado): ' + str(round(poc,0)) +
          '   (' + ('+' if poc>precio else '') + str(round((poc/precio-1)*100,2)) + '%)')
    print('')
    print('  RESISTENCIAS (donde hay oferta):')
    for n,v in sorted(arriba, key=lambda x:-x[0]):
        print('    ' + str(round(n,0)).rjust(9) + '  vol ' + str(int(v)).rjust(7) +
              '  (+' + str(round((n/precio-1)*100,2)) + '%)  fuerza ' + str(round(v/maxv*100)) + '%')
    print('  >>> PRECIO ' + str(round(precio,0)))
    print('  SOPORTES (donde hay demanda):')
    for n,v in sorted(abajo, key=lambda x:-x[0]):
        print('    ' + str(round(n,0)).rjust(9) + '  vol ' + str(int(v)).rjust(7) +
              '  (' + str(round((n/precio-1)*100,2)) + '%)  fuerza ' + str(round(v/maxv*100)) + '%')

# ---------------- 3. ZONA DE ENTRADA ----------------
print('')
print('3. ZONA DE ENTRADA  (no un punto — una banda)')
print('-' * 74)
if h1:
    banda = precio * 0.003
    print('  Con ATR H1 de ' + str(round(h1["atr"],0)) + ' puntos, una entrada precisa no existe.')
    print('  Trabaja con bandas de +-' + str(round(banda,0)) + ' puntos (0.3%).')
    if pv:
        sop = sorted([n for n in perf if n < precio], key=lambda x: -perf[x])[:1]
        res = sorted([n for n in perf if n > precio], key=lambda x: -perf[x])[:1]
        if sop:
            z = sop[0]
            print('')
            print('  COMPRA:  zona ' + str(round(z-banda,0)) + ' - ' + str(round(z+banda,0)))
            print('           (soporte de volumen ' + str(round(z,0)) + ')')
        if res:
            z = res[0]
            print('  VENTA:   zona ' + str(round(z-banda,0)) + ' - ' + str(round(z+banda,0)))
            print('           (resistencia de volumen ' + str(round(z,0)) + ')')

# ---------------- 4. CONTEXTO CROSS-ASSET ----------------
print('')
print('4. CONTEXTO  (BTC se mueve con el riesgo, no solo?)')
print('-' * 74)
def cambio(s, horas=4):
    if not mt5.symbol_select(s, True): return None
    r = mt5.copy_rates_from_pos(s, mt5.TIMEFRAME_H1, 0, horas+2)
    if r is None or len(r) < horas+1: return None
    t2 = mt5.symbol_info_tick(s)
    return (t2.bid/float(pd.DataFrame(r)['close'].iloc[-(horas+1)])-1)*100

for s, et in [('NAS100','Nasdaq  '), ('US500','S&P500  '), ('XAUUSD','Oro     '),
              ('USDJPY','USDJPY  '), ('EURUSD','EURUSD  ')]:
    c = cambio(s)
    if c is None: continue
    print('  ' + et + ('{:+.2f}'.format(c)).rjust(8) + '%  (4h)')
cb = cambio(SIM)
print('  ' + 'BTC     ' + ('{:+.2f}'.format(cb)).rjust(8) + '%  (4h)')
print('')
nas = cambio('NAS100')
if nas is not None and cb is not None:
    if (nas > 0) == (cb > 0):
        print('  BTC y Nasdaq van JUNTOS -> modo riesgo normal')
    else:
        print('  BTC y Nasdaq DIVERGEN -> flujo propio de cripto')

# ---------------- 5. SESION Y VOLATILIDAD ESPERADA ----------------
print('')
print('5. SESION')
print('-' * 74)
ses, rango_medio = sesion_actual()
print('  Sesion actual: ' + ses)
print('  Rango medio por hora en esta sesion: ~' + str(rango_medio) + ' puntos')
if h1:
    print('  ATR H1 actual: ' + str(round(h1['atr'],0)) + ' puntos')
    if h1['atr'] > rango_medio*1.3:
        print('  >>> VOLATILIDAD ALTA para la hora — reduce tamano')
    elif h1['atr'] < rango_medio*0.7:
        print('  >>> Volatilidad baja — movimientos pequenos')

# ---------------- 6. POSICIONES ----------------
pos = mt5.positions_get(symbol=SIM)
if pos:
    print('')
    print('6. TUS POSICIONES')
    print('-' * 74)
    lg = sum(p.volume for p in pos if p.type==0)
    st = sum(p.volume for p in pos if p.type==1)
    fl = sum(p.profit for p in pos)
    neto = lg - st
    print('  Largos ' + str(round(lg,2)) + ' | Cortos ' + str(round(st,2)) +
          ' | NETO ' + str(round(neto,2)) + ' lotes')
    print('  Flotante: ' + str(round(fl,2)))
    print('  Cada 100 puntos: ' + str(round(abs(neto)*100,2)) + ' USD')
    i = mt5.symbol_info(SIM)
    print('  Swap por noche: ' + str(round(i.swap_long*lg + i.swap_short*st, 2)))
    if h1:
        print('  Movimiento tipico en 1h: ' + str(round(abs(neto)*h1['atr'],0)) + ' USD')
        print('  Movimiento tipico en 1 dia: ' + str(round(abs(neto)*h1['atr']*4,0)) + ' USD')

print('')
print('=' * 74)
mt5.shutdown()