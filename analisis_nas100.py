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

print('=' * 65)
print('NAS100 - ANALISIS COMPLETO')
print(datetime.now(UK_TZ).strftime('%Y-%m-%d %H:%M:%S UK'))
print('=' * 65)

mt5.symbol_select('NAS100', True)
rates_h1 = mt5.copy_rates_from_pos('NAS100', mt5.TIMEFRAME_H1, 0, 250)
rates_m5 = mt5.copy_rates_from_pos('NAS100', mt5.TIMEFRAME_M5, 0, 60)
rates_m1 = mt5.copy_rates_from_pos('NAS100', mt5.TIMEFRAME_M1, 0, 10)
rates_d1 = mt5.copy_rates_from_pos('NAS100', mt5.TIMEFRAME_D1, 0, 20)
tick = mt5.symbol_info_tick('NAS100')

# D1
df_d1 = pd.DataFrame(rates_d1)
df_d1['SMA5']  = df_d1['close'].rolling(5).mean()
df_d1['SMA10'] = df_d1['close'].rolling(10).mean()
df_d1['SMA20'] = df_d1['close'].rolling(20).mean()
df_d1 = df_d1.dropna()
d1 = df_d1.iloc[-1]
c_d1 = float(d1['close'])
tend_d1 = 'BUY' if c_d1>float(d1['SMA5']) and c_d1>float(d1['SMA10']) else 'SELL' if c_d1<float(d1['SMA5']) and c_d1<float(d1['SMA10']) else 'NEUTRO'
cambio_d1 = round((c_d1-float(df_d1.iloc[-2]['close']))/float(df_d1.iloc[-2]['close'])*100,2) if len(df_d1)>=2 else 0.0
cambio_5d = round((c_d1-float(df_d1.iloc[-6]['close']))/float(df_d1.iloc[-6]['close'])*100,2) if len(df_d1)>=6 else 0.0

# H1
df_h1 = pd.DataFrame(rates_h1)
df_h1['SMA20']  = df_h1['close'].rolling(20).mean()
df_h1['SMA200'] = df_h1['close'].rolling(200).mean()
delta = df_h1['close'].diff()
gain = delta.where(delta>0,0.0).rolling(14).mean()
loss = (-delta.where(delta<0,0.0)).rolling(14).mean()
df_h1['RSI'] = 100-(100/(1+gain/loss.replace(0,1e-10)))
tr = pd.concat([df_h1['high']-df_h1['low'],
                (df_h1['high']-df_h1['close'].shift()).abs(),
                (df_h1['low']-df_h1['close'].shift()).abs()],axis=1).max(axis=1)
df_h1['ATR'] = tr.rolling(14).mean()
df_h1['BB_UP']  = df_h1['close'].rolling(20).mean() + df_h1['close'].rolling(20).std()*2
df_h1['BB_DN']  = df_h1['close'].rolling(20).mean() - df_h1['close'].rolling(20).std()*2
df_h1['BB_MID'] = df_h1['close'].rolling(20).mean()
df_h1 = df_h1.dropna()

h1 = df_h1.iloc[-1]
precio   = float(tick.bid)
rsi_h1   = round(float(h1['RSI']),1)
atr      = float(h1['ATR'])
sma20    = float(h1['SMA20'])
sma200   = float(h1['SMA200'])
bb_up    = round(float(h1['BB_UP']),2)
bb_dn    = round(float(h1['BB_DN']),2)
bb_mid   = round(float(h1['BB_MID']),2)
pct_b    = round((precio-float(h1['BB_DN']))/(float(h1['BB_UP'])-float(h1['BB_DN']))*100,1)
vol_ratio = round(float(h1['tick_volume'])/float(df_h1['tick_volume'].rolling(20).mean().iloc[-1]),2)
vol_nivel = 'ALTO' if vol_ratio>1.5 else 'BAJO' if vol_ratio<0.5 else 'NORMAL'
cambio_1h = round((precio-float(df_h1.iloc[-2]['close']))/float(df_h1.iloc[-2]['close'])*100,3)
cambio_4h = round((precio-float(df_h1.iloc[-5]['close']))/float(df_h1.iloc[-5]['close'])*100,3)

# Linear Regression
x = np.arange(20)
y_h1 = df_h1['close'].values[-20:]
m_h1 = round(float(np.polyfit(x,y_h1,1)[0]),4)
lr_h1 = 'SUBE' if m_h1>0 else 'BAJA'

# M5
df_m5 = pd.DataFrame(rates_m5)
delta_m5 = df_m5['close'].diff()
gain_m5 = delta_m5.where(delta_m5>0,0.0).rolling(14).mean()
loss_m5 = (-delta_m5.where(delta_m5<0,0.0)).rolling(14).mean()
df_m5['RSI'] = 100-(100/(1+gain_m5/loss_m5.replace(0,1e-10)))
df_m5['BB_UP'] = df_m5['close'].rolling(20).mean() + df_m5['close'].rolling(20).std()*2
df_m5['BB_DN'] = df_m5['close'].rolling(20).mean() - df_m5['close'].rolling(20).std()*2
df_m5 = df_m5.dropna()
rsi_m5   = round(float(df_m5['RSI'].iloc[-1]),1)
bb_up_m5 = round(float(df_m5['BB_UP'].iloc[-1]),2)
bb_dn_m5 = round(float(df_m5['BB_DN'].iloc[-1]),2)
pct_b_m5 = round((precio-float(df_m5['BB_DN'].iloc[-1]))/(float(df_m5['BB_UP'].iloc[-1])-float(df_m5['BB_DN'].iloc[-1]))*100,1)
x_m5 = np.arange(20)
y_m5 = df_m5['close'].values[-20:]
m_m5 = round(float(np.polyfit(x_m5,y_m5,1)[0]),4)
lr_m5 = 'SUBE' if m_m5>0 else 'BAJA'

# S/R M5
n=3; res=[]; sop=[]
for i in range(n,len(df_m5)-n):
    h=float(df_m5.iloc[i]['high']); l=float(df_m5.iloc[i]['low'])
    if all(h>=float(df_m5.iloc[i+j]['high']) for j in range(-n,n+1) if j!=0): res.append(round(h,2))
    if all(l<=float(df_m5.iloc[i+j]['low']) for j in range(-n,n+1) if j!=0): sop.append(round(l,2))

# Velas M1
df_m1 = pd.DataFrame(rates_m1)
velas = ['S' if df_m1.iloc[i]['close']>df_m1.iloc[i]['open'] else 'B' for i in range(len(df_m1))]

# SL/TP
sl_buy  = round(precio - atr*2, 2)
tp_buy  = round(precio + atr*3, 2)
sl_sell = round(precio + atr*2, 2)
tp_sell = round(precio - atr*3, 2)
gan     = round(atr*3*0.10*10, 2)
per     = round(atr*2*0.10*10, 2)

# Señal
pts_buy=0; pts_sell=0
if tend_d1=='BUY': pts_buy+=2
elif tend_d1=='SELL': pts_sell+=2
if precio>sma20: pts_buy+=1
else: pts_sell+=1
if precio>sma200: pts_buy+=1
else: pts_sell+=1
if 55<rsi_h1<80: pts_buy+=1
elif 20<rsi_h1<45: pts_sell+=1
if lr_h1=='SUBE': pts_buy+=1
else: pts_sell+=1
if lr_m5=='SUBE': pts_buy+=1
else: pts_sell+=1
if pct_b<20: pts_buy+=1
elif pct_b>80: pts_sell+=1
total=pts_buy+pts_sell
if pts_buy>=5: senal='BUY FUERTE ? ('+str(pts_buy)+'/'+str(total)+')'
elif pts_buy>=3: senal='BUY MODERADO ('+str(pts_buy)+'/'+str(total)+')'
elif pts_sell>=5: senal='SELL FUERTE ? ('+str(pts_sell)+'/'+str(total)+')'
elif pts_sell>=3: senal='SELL MODERADO ('+str(pts_sell)+'/'+str(total)+')'
else: senal='NEUTRO'
if rsi_h1>80: senal='OVERBOUGHT — esperar correccion'
if rsi_h1<25: senal='OVERSOLD — posible rebote BUY'

print()
print('PRECIO:      Bid:'+str(precio)+' Ask:'+str(tick.ask))
print('CAMBIO:      1h:'+str(cambio_1h)+'% | 4h:'+str(cambio_4h)+'% | 1d:'+str(cambio_d1)+'% | 5d:'+str(cambio_5d)+'%')
print()
print('TENDENCIA D1: '+tend_d1+' | SMA5:'+str(round(float(d1['SMA5']),2))+' SMA10:'+str(round(float(d1['SMA10']),2)))
print('RSI:          H1:'+str(rsi_h1)+' | M5:'+str(rsi_m5))
print('SMA:          20:'+str(round(sma20,2))+' | 200:'+str(round(sma200,2)))
print('ATR H1:       '+str(round(atr/precio*100,3))+'%')
print()
print('BB H1:        UP:'+str(bb_up)+' MID:'+str(bb_mid)+' DN:'+str(bb_dn)+' | %B:'+str(pct_b)+'%')
print('BB M5:        UP:'+str(bb_up_m5)+' DN:'+str(bb_dn_m5)+' | %B:'+str(pct_b_m5)+'%')
print()
print('LR H1:        Slope:'+str(m_h1)+' | '+lr_h1)
print('LR M5:        Slope:'+str(m_m5)+' | '+lr_m5)
print()
print('VOLUMEN H1:   '+str(vol_ratio)+'x '+vol_nivel)
print('VELAS M1:     '+' '.join(velas[-5:]))
print()
print('RESISTENCIAS: '+str(sorted(set(res))[-3:]))
print('SOPORTES:     '+str(sorted(set(sop))[:3]))
print()
print('SL/TP BUY:    SL:'+str(sl_buy)+' TP:'+str(tp_buy)+' | +$'+str(gan)+' / -$'+str(per))
print('SL/TP SELL:   SL:'+str(sl_sell)+' TP:'+str(tp_sell)+' | +$'+str(gan)+' / -$'+str(per))
print()
print('>>> SENAL:    '+senal)

# NOTICIAS
print()
print('=' * 65)
print('NOTICIAS NASDAQ')
print('=' * 65)
try:
    r = requests.get('https://newsapi.org/v2/everything',
        params={'q': 'nasdaq technology stocks market today',
                'language': 'en', 'sortBy': 'publishedAt',
                'pageSize': 4, 'apiKey': NEWSAPI_KEY},
        timeout=10)
    data = r.json()
    if data.get('status')=='ok':
        for a in data['articles'][:4]:
            print('  - '+a['title'][:75])
except: print('  Error noticias')

# POSICIONES
print()
print('=' * 65)
print('POSICIONES NAS100')
print('=' * 65)
pos = mt5.positions_get(symbol='NAS100')
if pos:
    for p in pos:
        tipo = 'BUY' if p.type==0 else 'SELL'
        print('  '+tipo+' Vol:'+str(p.volume)+' @ '+str(round(p.price_open,2))+' P&L:$'+str(round(p.profit,2)))
    print('  TOTAL P&L: $'+str(round(sum(p.profit for p in pos),2)))
else:
    print('  Sin posiciones')

mt5.shutdown()
print()
print('=' * 65)

# ================================================================
# DELTA DE VOLUMEN Y VWAP — anadido
# ================================================================
try:
    import MetaTrader5 as mt5_d
    import pandas as pd_d
    mt5_d.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')
    mt5_d.symbol_select('NAS100', True)

    r5 = mt5_d.copy_rates_from_pos('NAS100', mt5_d.TIMEFRAME_M5, 0, 60)
    d5 = pd_d.DataFrame(r5)
    d5['dv'] = (d5['close']-d5['open'])/((d5['high']-d5['low']).replace(0,0.001))*d5['tick_volume']
    dv5 = int(d5['dv'].tail(5).sum())
    dv10 = int(d5['dv'].tail(10).sum())
    vwap5 = float((d5['close']*d5['tick_volume']).cumsum().iloc[-1] / d5['tick_volume'].cumsum().iloc[-1])

    rh = mt5_d.copy_rates_from_pos('NAS100', mt5_d.TIMEFRAME_H1, 0, 60)
    dh = pd_d.DataFrame(rh)
    vwaph = float((dh['close']*dh['tick_volume']).cumsum().iloc[-1] / dh['tick_volume'].cumsum().iloc[-1])

    tk = mt5_d.symbol_info_tick('NAS100')
    pr = float(tk.bid)

    print('')
    print('-' * 60)
    print('FLUJO DE ORDENES')
    print('-' * 60)
    print('DELTA VOL M5 (5 velas):  ' + str(dv5) + ' | ' + ('COMPRADORES' if dv5 > 0 else 'VENDEDORES'))
    print('DELTA VOL M5 (10 velas): ' + str(dv10) + ' | ' + ('COMPRADORES' if dv10 > 0 else 'VENDEDORES'))
    if (dv5 > 0) != (dv10 > 0):
        print('  >>> GIRO en el flujo reciente')
    print('')
    print('VWAP H1: ' + str(round(vwaph,2)) + ' | Precio ' + ('SOBRE' if pr > vwaph else 'BAJO') + ' VWAP')
    print('VWAP M5: ' + str(round(vwap5,2)) + ' | Precio ' + ('SOBRE' if pr > vwap5 else 'BAJO') + ' VWAP')
    print('')
    print('DELTA POR VELA M5 (ultimas 5):')
    for i in range(len(d5)-5, len(d5)):
        x = d5.iloc[i]
        s = 'COMPRA' if x['dv'] > 0 else 'VENTA '
        print('  ' + s + ' ' + str(int(x['dv'])).rjust(8) + ' | close ' + str(round(x['close'],2)))
    print('-' * 60)
    mt5_d.shutdown()
except Exception as e:
    print('Error flujo: ' + str(e))

