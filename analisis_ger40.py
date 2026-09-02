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
print('GER40 - ANALISIS PROFUNDO')
print(datetime.now(UK_TZ).strftime('%Y-%m-%d %H:%M:%S UK'))
print('=' * 65)

mt5.symbol_select('GER40', True)
rates_h1 = mt5.copy_rates_from_pos('GER40', mt5.TIMEFRAME_H1,  0, 250)
rates_m5 = mt5.copy_rates_from_pos('GER40', mt5.TIMEFRAME_M5,  0, 100)
rates_m1 = mt5.copy_rates_from_pos('GER40', mt5.TIMEFRAME_M1,  0, 30)
rates_d1 = mt5.copy_rates_from_pos('GER40', mt5.TIMEFRAME_D1,  0, 50)
tick     = mt5.symbol_info_tick('GER40')
precio   = float(tick.bid)

# H1
df_h1 = pd.DataFrame(rates_h1)
c=df_h1['close']; h=df_h1['high']; l=df_h1['low']; v=df_h1['tick_volume']
df_h1['SMA20']  = c.rolling(20).mean()
df_h1['SMA50']  = c.rolling(50).mean()
df_h1['SMA200'] = c.rolling(200).mean()
delta=c.diff()
gain=delta.where(delta>0,0.0).rolling(14).mean()
loss=(-delta.where(delta<0,0.0)).rolling(14).mean()
df_h1['RSI']=100-(100/(1+gain/loss.replace(0,1e-10)))
tr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
df_h1['ATR']=tr.rolling(14).mean()
df_h1['BB_UP']=c.rolling(20).mean()+c.rolling(20).std()*2
df_h1['BB_DN']=c.rolling(20).mean()-c.rolling(20).std()*2
df_h1['BB_MID']=c.rolling(20).mean()
df_h1['VWAP']=(c*v).cumsum()/v.cumsum()
df_h1['VOL_MA20']=v.rolling(20).mean()
df_h1['VOL_REL']=v/df_h1['VOL_MA20']
df_h1=df_h1.dropna()
h1=df_h1.iloc[-1]
rsi_h1=round(float(h1['RSI']),1)
atr=float(h1['ATR'])
sma20=float(h1['SMA20']); sma50=float(h1['SMA50']); sma200=float(h1['SMA200'])
bb_up=round(float(h1['BB_UP']),2); bb_dn=round(float(h1['BB_DN']),2); bb_mid=round(float(h1['BB_MID']),2)
bb_w=round((float(h1['BB_UP'])-float(h1['BB_DN']))/float(h1['BB_MID'])*100,3)
pct_b=round((precio-bb_dn)/(bb_up-bb_dn)*100,1) if (bb_up-bb_dn)!=0 else 50
vwap=round(float(h1['VWAP']),2)
vol_rel=round(float(h1['VOL_REL']),2)
vol_nivel='ALTO' if vol_rel>1.5 else 'BAJO' if vol_rel<0.5 else 'NORMAL'
cambio_1h=round((precio-float(df_h1.iloc[-2]['close']))/float(df_h1.iloc[-2]['close'])*100,3)
cambio_4h=round((precio-float(df_h1.iloc[-5]['close']))/float(df_h1.iloc[-5]['close'])*100,3)
m_h1=round(float(np.polyfit(np.arange(20),df_h1['close'].values[-20:],1)[0]),4)
lr_h1='SUBE' if m_h1>0 else 'BAJA'

# M5
df_m5=pd.DataFrame(rates_m5)
c5=df_m5['close']; v5=df_m5['tick_volume']
delta5=c5.diff()
gain5=delta5.where(delta5>0,0.0).rolling(14).mean()
loss5=(-delta5.where(delta5<0,0.0)).rolling(14).mean()
df_m5['RSI']=100-(100/(1+gain5/loss5.replace(0,1e-10)))
df_m5['BB_UP']=c5.rolling(20).mean()+c5.rolling(20).std()*2
df_m5['BB_DN']=c5.rolling(20).mean()-c5.rolling(20).std()*2
df_m5['VWAP']=(c5*v5).cumsum()/v5.cumsum()
df_m5['delta_vol']=(df_m5['close']-df_m5['open'])/(df_m5['high']-df_m5['low']+0.0001)*df_m5['tick_volume']
df_m5['VOL_REL']=v5/v5.rolling(20).mean()
df_m5=df_m5.dropna()
m5=df_m5.iloc[-1]
rsi_m5=round(float(m5['RSI']),1)
bb_up_m5=round(float(m5['BB_UP']),2); bb_dn_m5=round(float(m5['BB_DN']),2)
pct_b_m5=round((precio-bb_dn_m5)/(bb_up_m5-bb_dn_m5)*100,1) if (bb_up_m5-bb_dn_m5)!=0 else 50
vwap_m5=round(float(m5['VWAP']),2)
vol_rel_m5=round(float(m5['VOL_REL']),2)
delta_vol_5=round(float(df_m5['delta_vol'].tail(5).sum()),0)
delta_dir='COMPRADORES' if delta_vol_5>0 else 'VENDEDORES'
m_m5=round(float(np.polyfit(np.arange(20),df_m5['close'].values[-20:],1)[0]),4)
lr_m5='SUBE' if m_m5>0 else 'BAJA'

# D1
df_d1=pd.DataFrame(rates_d1)
c1=df_d1['close']
df_d1['SMA5']=c1.rolling(5).mean()
df_d1['SMA10']=c1.rolling(10).mean()
df_d1['SMA50']=c1.rolling(50).mean()
delta_d=c1.diff()
gain_d=delta_d.where(delta_d>0,0.0).rolling(14).mean()
loss_d=(-delta_d.where(delta_d<0,0.0)).rolling(14).mean()
df_d1['RSI']=100-(100/(1+gain_d/loss_d.replace(0,1e-10)))
df_d1=df_d1.dropna()
d1=df_d1.iloc[-1]
rsi_d1=round(float(d1['RSI']),1)
c_d1=float(d1['close'])
s5=float(d1['SMA5']); s10=float(d1['SMA10']); s50=float(d1['SMA50'])
if c_d1>s5 and c_d1>s10 and c_d1>s50: tend_d1='ALCISTA FUERTE'
elif c_d1>s5 and c_d1>s10: tend_d1='ALCISTA'
elif c_d1<s5 and c_d1<s10 and c_d1<s50: tend_d1='BAJISTA FUERTE'
elif c_d1<s5 and c_d1<s10: tend_d1='BAJISTA'
else: tend_d1='LATERAL'
cambio_d1=round((c_d1-float(df_d1.iloc[-2]['close']))/float(df_d1.iloc[-2]['close'])*100,2) if len(df_d1)>=2 else 0.0
cambio_5d=round((c_d1-float(df_d1.iloc[-6]['close']))/float(df_d1.iloc[-6]['close'])*100,2) if len(df_d1)>=6 else 0.0

# S/R
n=3; res=[]; sop=[]
for i in range(n,len(df_m5)-n):
    hh=float(df_m5.iloc[i]['high']); ll=float(df_m5.iloc[i]['low'])
    if all(hh>=float(df_m5.iloc[i+j]['high']) for j in range(-n,n+1) if j!=0): res.append(round(hh,2))
    if all(ll<=float(df_m5.iloc[i+j]['low']) for j in range(-n,n+1) if j!=0): sop.append(round(ll,2))
res_top=sorted(set(res))[-3:]; sop_bot=sorted(set(sop))[:3]

# Velas M1
df_m1=pd.DataFrame(rates_m1)
velas=['S' if df_m1.iloc[i]['close']>df_m1.iloc[i]['open'] else 'B' for i in range(len(df_m1))]

# Score
pts_buy=0; pts_sell=0
if tend_d1 in ['ALCISTA','ALCISTA FUERTE']: pts_buy+=2
elif tend_d1 in ['BAJISTA','BAJISTA FUERTE']: pts_sell+=2
if precio>sma20: pts_buy+=1
else: pts_sell+=1
if precio>sma200: pts_buy+=1
else: pts_sell+=1
if precio>vwap: pts_buy+=1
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
if pts_buy>=6: senal='BUY FUERTE ? ('+str(pts_buy)+'/'+str(total)+')'
elif pts_buy>=4: senal='BUY MODERADO ('+str(pts_buy)+'/'+str(total)+')'
elif pts_sell>=6: senal='SELL FUERTE ? ('+str(pts_sell)+'/'+str(total)+')'
elif pts_sell>=4: senal='SELL MODERADO ('+str(pts_sell)+'/'+str(total)+')'
else: senal='NEUTRO'
if rsi_h1>85: senal='OVERBOUGHT - esperar correccion'
if rsi_h1<20: senal='OVERSOLD - posible rebote'

# Decision lotes
if pts_sell>=6 and lr_h1=='BAJA' and lr_m5=='BAJA': dec='SELL AGRESIVO - 0.15+ lotes'
elif pts_sell>=4 and lr_m5=='BAJA': dec='SELL MODERADO - 0.05-0.10 lotes'
elif pts_buy>=6 and lr_h1=='SUBE': dec='BUY AGRESIVO - 0.15+ lotes'
elif pts_buy>=4: dec='BUY MODERADO - 0.05-0.10 lotes'
else: dec='ESPERAR'

sl_buy=round(precio-atr*2,2); tp_buy=round(precio+atr*3,2)
sl_sell=round(precio+atr*2,2); tp_sell=round(precio-atr*3,2)
gan=round(atr*3*0.05*11.55,2); per=round(atr*2*0.05*11.55,2)

print()
print('PRECIO:       Bid:'+str(precio)+' Ask:'+str(tick.ask))
print('CAMBIO:       1h:'+str(cambio_1h)+'% | 4h:'+str(cambio_4h)+'% | 1d:'+str(cambio_d1)+'% | 5d:'+str(cambio_5d)+'%')
print()
print('TENDENCIA D1: '+tend_d1+' | RSI D1:'+str(rsi_d1))
print('SMA D1:       SMA5:'+str(round(s5,2))+' SMA10:'+str(round(s10,2))+' SMA50:'+str(round(s50,2)))
print()
print('RSI:          H1:'+str(rsi_h1)+' | M5:'+str(rsi_m5))
print('SMA H1:       20:'+str(round(sma20,2))+' 50:'+str(round(sma50,2))+' 200:'+str(round(sma200,2)))
print('ATR H1:       '+str(round(atr/precio*100,3))+'%')
print()
print('BB H1:        UP:'+str(bb_up)+' MID:'+str(bb_mid)+' DN:'+str(bb_dn)+' | %B:'+str(pct_b)+'% Width:'+str(bb_w)+'%')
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
print()
print('VELAS M1:     '+' '.join(velas[-10:]))
print()
print('RESISTENCIAS: '+str(res_top))
print('SOPORTES:     '+str(sop_bot))
print()
print('SL/TP BUY:    SL:'+str(sl_buy)+' TP:'+str(tp_buy)+' | +$'+str(gan)+' / -$'+str(per)+' (0.05 lotes)')
print('SL/TP SELL:   SL:'+str(sl_sell)+' TP:'+str(tp_sell)+' | +$'+str(gan)+' / -$'+str(per)+' (0.05 lotes)')
print()
print('SCORE:        BUY:'+str(pts_buy)+' SELL:'+str(pts_sell)+' | '+senal)
print('LOTES:        '+dec)
print()

# Noticias
print('NOTICIAS GER40/DAX:')
try:
    r=requests.get('https://newsapi.org/v2/everything',
        params={'q':'DAX GER40 germany stock market today','language':'en',
                'sortBy':'publishedAt','pageSize':3,
                'apiKey':NEWSAPI_KEY},timeout=10)
    data=r.json()
    if data.get('status')=='ok':
        for a in data['articles'][:3]:
            print('  - '+a['title'][:75])
except: print('  Error noticias')

# Posiciones
print()
print('POSICIONES GER40:')
pos=mt5.positions_get(symbol='GER40')
if pos:
    for p in pos:
        tipo='BUY' if p.type==0 else 'SELL'
        print('  '+tipo+' Vol:'+str(p.volume)+' @ '+str(round(p.price_open,2))+' P&L:$'+str(round(p.profit,2)))
    print('  TOTAL: $'+str(round(sum(p.profit for p in pos),2)))
else:
    print('  Sin posiciones')

mt5.shutdown()
print()
print('=' * 65)



