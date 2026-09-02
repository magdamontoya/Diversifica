from claves import NEWSAPI_KEY
# -*- coding: utf-8 -*-
import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import yfinance as yf
import requests
from datetime import datetime
import pytz

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')
UK_TZ = pytz.timezone('Europe/London')
ET_TZ = pytz.timezone('America/New_York')

print('=' * 65)
print('XAUUSD - ANALISIS PROFUNDO v2')
print(datetime.now(UK_TZ).strftime('%Y-%m-%d %H:%M:%S UK'))
print('=' * 65)

# ================================================================
# DATOS
# ================================================================
mt5.symbol_select('XAUUSD', True)
rates_h1  = mt5.copy_rates_from_pos('XAUUSD', mt5.TIMEFRAME_H1,  0, 250)
rates_m5  = mt5.copy_rates_from_pos('XAUUSD', mt5.TIMEFRAME_M5,  0, 100)
rates_m1  = mt5.copy_rates_from_pos('XAUUSD', mt5.TIMEFRAME_M1,  0, 30)
rates_d1  = mt5.copy_rates_from_pos("XAUUSD", mt5.TIMEFRAME_D1,  0, 250)
tick      = mt5.symbol_info_tick('XAUUSD')
precio    = float(tick.bid)

# ================================================================
# INDICADORES H1
# ================================================================
df_h1 = pd.DataFrame(rates_h1)
c = df_h1['close']; h = df_h1['high']; l = df_h1['low']
v = df_h1['tick_volume']

df_h1['SMA20']  = c.rolling(20).mean()
df_h1['SMA50']  = c.rolling(50).mean()
df_h1['SMA200'] = c.rolling(200).mean()

delta = c.diff()
gain  = delta.where(delta>0,0.0).rolling(14).mean()
loss  = (-delta.where(delta<0,0.0)).rolling(14).mean()
df_h1['RSI'] = 100-(100/(1+gain/loss.replace(0,1e-10)))

tr = pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
df_h1['ATR'] = tr.rolling(14).mean()

df_h1['BB_UP']  = c.rolling(20).mean() + c.rolling(20).std()*2
df_h1['BB_DN']  = c.rolling(20).mean() - c.rolling(20).std()*2
df_h1['BB_MID'] = c.rolling(20).mean()
df_h1['BB_W']   = (df_h1['BB_UP'] - df_h1['BB_DN']) / df_h1['BB_MID'] * 100

# VWAP H1
df_h1['VWAP'] = (c * v).cumsum() / v.cumsum()

# Volumen relativo
df_h1['VOL_MA20'] = v.rolling(20).mean()
df_h1['VOL_REL']  = v / df_h1['VOL_MA20']

df_h1 = df_h1.dropna()
h1 = df_h1.iloc[-1]

rsi_h1    = round(float(h1['RSI']),1)
atr_h1    = float(h1['ATR'])
sma20     = float(h1['SMA20'])
sma50     = float(h1['SMA50'])
sma200    = float(h1['SMA200'])
bb_up     = round(float(h1['BB_UP']),2)
bb_dn     = round(float(h1['BB_DN']),2)
bb_mid    = round(float(h1['BB_MID']),2)
bb_w      = round(float(h1['BB_W']),3)
pct_b     = round((precio-bb_dn)/(bb_up-bb_dn)*100,1) if (bb_up-bb_dn)!=0 else 50
vwap      = round(float(h1['VWAP']),2)
vol_rel   = round(float(h1['VOL_REL']),2)
vol_nivel = 'ALTO' if vol_rel>1.5 else 'BAJO' if vol_rel<0.5 else 'NORMAL'

cambio_1h = round((precio-float(df_h1.iloc[-2]['close']))/float(df_h1.iloc[-2]['close'])*100,3)
cambio_4h = round((precio-float(df_h1.iloc[-5]['close']))/float(df_h1.iloc[-5]['close'])*100,3)

# Linear Regression H1
x = np.arange(20)
m_h1 = round(float(np.polyfit(x, df_h1['close'].values[-20:], 1)[0]),4)
lr_h1 = 'SUBE' if m_h1>0 else 'BAJA'

# ================================================================
# INDICADORES M5
# ================================================================
df_m5 = pd.DataFrame(rates_m5)
c5 = df_m5['close']; v5 = df_m5['tick_volume']

delta5 = c5.diff()
gain5  = delta5.where(delta5>0,0.0).rolling(14).mean()
loss5  = (-delta5.where(delta5<0,0.0)).rolling(14).mean()
df_m5['RSI'] = 100-(100/(1+gain5/loss5.replace(0,1e-10)))

df_m5['BB_UP'] = c5.rolling(20).mean() + c5.rolling(20).std()*2
df_m5['BB_DN'] = c5.rolling(20).mean() - c5.rolling(20).std()*2

# VWAP M5
df_m5['VWAP'] = (c5 * v5).cumsum() / v5.cumsum()

# Delta volumen (compradores vs vendedores)
df_m5['delta_vol'] = (df_m5['close'] - df_m5['open']) / (df_m5['high'] - df_m5['low'] + 0.0001) * df_m5['tick_volume']
df_m5['VOL_MA20'] = v5.rolling(20).mean()
df_m5['VOL_REL']  = v5 / df_m5['VOL_MA20']

df_m5 = df_m5.dropna()
m5 = df_m5.iloc[-1]

rsi_m5    = round(float(m5['RSI']),1)
bb_up_m5  = round(float(m5['BB_UP']),2)
bb_dn_m5  = round(float(m5['BB_DN']),2)
pct_b_m5  = round((precio-bb_dn_m5)/(bb_up_m5-bb_dn_m5)*100,1) if (bb_up_m5-bb_dn_m5)!=0 else 50
vwap_m5   = round(float(m5['VWAP']),2)
vol_rel_m5= round(float(m5['VOL_REL']),2)

# Delta volumen acumulado ultimas 5 velas
delta_vol_5 = round(float(df_m5['delta_vol'].tail(5).sum()),0)
delta_dir   = 'COMPRADORES' if delta_vol_5>0 else 'VENDEDORES'

# LR M5
m_m5 = round(float(np.polyfit(np.arange(20), df_m5['close'].values[-20:], 1)[0]),4)
lr_m5 = 'SUBE' if m_m5>0 else 'BAJA'

# Velas M1
df_m1 = pd.DataFrame(rates_m1)
velas = ['S' if df_m1.iloc[i]['close']>df_m1.iloc[i]['open'] else 'B' for i in range(len(df_m1))]
velas_str = ' '.join(velas[-10:])

# ================================================================
# D1 INDICADORES
# ================================================================
df_d1 = pd.DataFrame(rates_d1)
c1 = df_d1['close']
df_d1['SMA5']   = c1.rolling(5).mean()
df_d1['SMA10']  = c1.rolling(10).mean()
df_d1['SMA20']  = c1.rolling(20).mean()
df_d1['SMA50']  = c1.rolling(50).mean()
df_d1['SMA200'] = c1.rolling(200).mean()
delta_d = c1.diff()
gain_d  = delta_d.where(delta_d>0,0.0).rolling(14).mean()
loss_d  = (-delta_d.where(delta_d<0,0.0)).rolling(14).mean()
df_d1['RSI'] = 100-(100/(1+gain_d/loss_d.replace(0,1e-10)))
df_d1 = df_d1.dropna()
d1 = df_d1.iloc[-1]

rsi_d1  = round(float(d1['RSI']),1)
sma5_d1 = float(d1['SMA5'])
sma10_d1= float(d1['SMA10'])
sma50_d1= float(d1['SMA50'])
sma200_d1=float(d1['SMA200'])

if float(d1['close'])>sma5_d1 and float(d1['close'])>sma10_d1 and float(d1['close'])>sma50_d1: tend_d1='ALCISTA FUERTE'
elif float(d1['close'])>sma5_d1 and float(d1['close'])>sma10_d1: tend_d1='ALCISTA'
elif float(d1['close'])<sma5_d1 and float(d1['close'])<sma10_d1 and float(d1['close'])<sma50_d1: tend_d1='BAJISTA FUERTE'
elif float(d1['close'])<sma5_d1 and float(d1['close'])<sma10_d1: tend_d1='BAJISTA'
else: tend_d1='LATERAL'

cambio_d1 = round((float(d1['close'])-float(df_d1.iloc[-2]['close']))/float(df_d1.iloc[-2]['close'])*100,2)
cambio_5d = round((float(d1['close'])-float(df_d1.iloc[-6]['close']))/float(df_d1.iloc[-6]['close'])*100,2)

# ================================================================
# S/R M5
# ================================================================
n=3; res=[]; sop=[]
for i in range(n,len(df_m5)-n):
    hh=float(df_m5.iloc[i]['high']); ll=float(df_m5.iloc[i]['low'])
    if all(hh>=float(df_m5.iloc[i+j]['high']) for j in range(-n,n+1) if j!=0): res.append(round(hh,2))
    if all(ll<=float(df_m5.iloc[i+j]['low']) for j in range(-n,n+1) if j!=0): sop.append(round(ll,2))
res_top = sorted(set(res))[-3:]
sop_bot = sorted(set(sop))[:3]

# ================================================================
# VOLUMEN CME FUTUROS
# ================================================================
vol_cme = 'N/A'; vol_cme_ratio = 0
try:
    gc = yf.download('GC=F', period='1d', interval='5m', progress=False, auto_adjust=True)
    if isinstance(gc.columns, pd.MultiIndex):
        gc.columns = gc.columns.get_level_values(0)
    if not gc.empty:
        vol_actual_cme = int(gc['Volume'].iloc[-1])
        vol_prom_cme   = int(gc['Volume'].mean())
        vol_cme_ratio  = round(vol_actual_cme/vol_prom_cme, 2) if vol_prom_cme>0 else 1.0
        vol_cme = str(vol_actual_cme) + ' | Promedio: ' + str(vol_prom_cme) + ' | Ratio: ' + str(vol_cme_ratio) + 'x'
        precio_cme = round(float(gc['Close'].iloc[-1]),2)
except Exception as e:
    vol_cme = 'Error: ' + str(e)

# ================================================================
# SHORT SQUEEZE DETECTOR
# ================================================================
squeeze_score = 0
squeeze_signals = []

if rsi_h1 < 30:
    squeeze_score += 2
    squeeze_signals.append('RSI H1 < 30 (' + str(rsi_h1) + ')')
if pct_b < 10:
    squeeze_score += 2
    squeeze_signals.append('BB H1 %B < 10% (' + str(pct_b) + '%)')
if vol_rel > 1.5:
    squeeze_score += 1
    squeeze_signals.append('Volumen alto ' + str(vol_rel) + 'x')
if lr_h1 == 'BAJA' and lr_m5 == 'SUBE':
    squeeze_score += 1
    squeeze_signals.append('LR H1 baja pero M5 sube - posible reversal')
if delta_vol_5 > 0 and rsi_m5 < 35:
    squeeze_score += 2
    squeeze_signals.append('Compradores entrando con RSI bajo')

if squeeze_score >= 5:
    squeeze = 'ALTO - posible short squeeze âš¡'
elif squeeze_score >= 3:
    squeeze = 'MODERADO - vigilar'
else:
    squeeze = 'BAJO'

# ================================================================
# SCORE COMBINADO BUY/SELL
# ================================================================
pts_buy=0; pts_sell=0

if tend_d1 in ['ALCISTA','ALCISTA FUERTE']: pts_buy+=2
elif tend_d1 in ['BAJISTA','BAJISTA FUERTE']: pts_sell+=2

if precio > sma20: pts_buy+=1
else: pts_sell+=1
if precio > sma200: pts_buy+=1
else: pts_sell+=1
if precio > vwap: pts_buy+=1
else: pts_sell+=1
if 55<rsi_h1<80: pts_buy+=1
elif 20<rsi_h1<45: pts_sell+=1
if lr_h1=='SUBE': pts_buy+=1
else: pts_sell+=1
if lr_m5=='SUBE': pts_buy+=1
else: pts_sell+=1
if pct_b<20: pts_buy+=1
elif pct_b>80: pts_sell+=1
if delta_dir=='COMPRADORES': pts_buy+=1
else: pts_sell+=1

total=pts_buy+pts_sell
if pts_buy>=6: senal='BUY FUERTE âœ… ('+str(pts_buy)+'/'+str(total)+')'
elif pts_buy>=4: senal='BUY MODERADO ('+str(pts_buy)+'/'+str(total)+')'
elif pts_sell>=6: senal='SELL FUERTE âœ… ('+str(pts_sell)+'/'+str(total)+')'
elif pts_sell>=4: senal='SELL MODERADO ('+str(pts_sell)+'/'+str(total)+')'
else: senal='NEUTRO'

if rsi_h1>85: senal='OVERBOUGHT extremo - esperar correccion'
if rsi_h1<15: senal='OVERSOLD extremo - posible rebote'

# ================================================================
# DECISION DE LOTES
# ================================================================
if pts_sell >= 6 and vol_rel > 1.2 and lr_h1 == 'BAJA' and lr_m5 == 'BAJA':
    decision_lotes = 'SELL AGRESIVO - 0.3+ lotes'
elif pts_sell >= 4 and lr_m5 == 'BAJA':
    decision_lotes = 'SELL MODERADO - 0.1-0.2 lotes'
elif pts_buy >= 6 and vol_rel > 1.2 and lr_h1 == 'SUBE':
    decision_lotes = 'BUY AGRESIVO - 0.3+ lotes'
elif pts_buy >= 4:
    decision_lotes = 'BUY MODERADO - 0.1-0.2 lotes'
else:
    decision_lotes = 'ESPERAR - sin conviction clara'

# SL/TP
sl_buy  = round(precio - atr_h1*2, 2)
tp_buy  = round(precio + atr_h1*3, 2)
sl_sell = round(precio + atr_h1*2, 2)
tp_sell = round(precio - atr_h1*3, 2)
gan_01  = round(atr_h1*3*0.1*100, 2)
per_01  = round(atr_h1*2*0.1*100, 2)

# ================================================================
# OUTPUT
# ================================================================
print()
print('PRECIO:       Bid:'+str(precio)+' Ask:'+str(tick.ask))
print('CAMBIO:       1h:'+str(cambio_1h)+'% | 4h:'+str(cambio_4h)+'% | 1d:'+str(cambio_d1)+'% | 5d:'+str(cambio_5d)+'%')
print()
print('-' * 65)
print('TENDENCIA D1: '+tend_d1+' | RSI D1:'+str(rsi_d1))
print('SMA D1:       SMA50:'+str(round(sma50_d1,2))+' | SMA200:'+str(round(sma200_d1,2)))
print('-' * 65)
print('RSI:          H1:'+str(rsi_h1)+' | M5:'+str(rsi_m5))
print('SMA H1:       20:'+str(round(sma20,2))+' | 50:'+str(round(sma50,2))+' | 200:'+str(round(sma200,2)))
print('ATR H1:       '+str(round(atr_h1/precio*100,3))+'%')
print()
print('BB H1:        UP:'+str(bb_up)+' MID:'+str(bb_mid)+' DN:'+str(bb_dn)+' | %B:'+str(pct_b)+'% | Width:'+str(bb_w)+'%')
print('BB M5:        UP:'+str(bb_up_m5)+' DN:'+str(bb_dn_m5)+' | %B:'+str(pct_b_m5)+'%')
print()
print('LR H1:        '+lr_h1+' (slope:'+str(m_h1)+')')
print('LR M5:        '+lr_m5+' (slope:'+str(m_m5)+')')
print()
print('VWAP H1:      '+str(vwap)+' | Precio '+('SOBRE' if precio>vwap else 'BAJO')+' VWAP')
print('VWAP M5:      '+str(vwap_m5))
print()
print('VOLUMEN H1:   '+str(vol_rel)+'x '+vol_nivel)
print('DELTA VOL M5: '+str(int(delta_vol_5))+' | '+delta_dir+' dominan')
print('VOL CME GC=F: '+vol_cme)
print()
print('VELAS M1:     '+velas_str)
print()
print('RESISTENCIAS: '+str(res_top))
print('SOPORTES:     '+str(sop_bot))
print()
print('SL/TP BUY:    SL:'+str(sl_buy)+' TP:'+str(tp_buy)+' | +$'+str(gan_01)+' / -$'+str(per_01)+' (0.1 lotes)')
print('SL/TP SELL:   SL:'+str(sl_sell)+' TP:'+str(tp_sell)+' | +$'+str(gan_01)+' / -$'+str(per_01)+' (0.1 lotes)')
print()
print('-' * 65)
print('SHORT SQUEEZE: '+squeeze)
if squeeze_signals:
    for s in squeeze_signals:
        print('  - '+s)
print('-' * 65)
print('SCORE:        BUY:'+str(pts_buy)+' SELL:'+str(pts_sell)+' | '+senal)
print('LOTES:        '+decision_lotes)
print('-' * 65)

# POSICIONES
print()
print('POSICIONES XAUUSD:')
pos = mt5.positions_get(symbol='XAUUSD')
if pos:
    for p in pos:
        tipo='BUY' if p.type==0 else 'SELL'
        print('  '+tipo+' Vol:'+str(p.volume)+' @ '+str(round(p.price_open,2))+' P&L:$'+str(round(p.profit,2)))
    print('  TOTAL P&L: $'+str(round(sum(p.profit for p in pos),2)))
    print('  TOTAL LOTES: '+str(round(sum(p.volume for p in pos),2)))
else:
    print('  Sin posiciones')

# NOTICIAS
print()
print('NOTICIAS ORO:')
try:
    r = requests.get('https://newsapi.org/v2/everything',
        params={'q':'gold price XAU market today','language':'en',
                'sortBy':'publishedAt','pageSize':3,
                'apiKey':NEWSAPI_KEY},timeout=10)
    data = r.json()
    if data.get('status')=='ok':
        for a in data['articles'][:3]:
            print('  - '+a['title'][:75])
except: print('  Error noticias')

mt5.shutdown()
print()
print('=' * 65)

