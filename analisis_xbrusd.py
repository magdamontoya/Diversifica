from claves import NEWSAPI_KEY
# -*- coding: utf-8 -*-
import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import requests
from datetime import datetime
import pytz

SIMBOLO   = 'SpotBrent'
VALOR_PTO = 1000.0
mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')
UK_TZ = pytz.timezone('Europe/London')

print('=' * 65)
print('XBRUSD (BRENT) - ANALISIS PROFUNDO')
print(datetime.now(UK_TZ).strftime('%Y-%m-%d %H:%M:%S UK'))
print('=' * 65)

mt5.symbol_select(SIMBOLO, True)
rates_h1 = mt5.copy_rates_from_pos(SIMBOLO, mt5.TIMEFRAME_H1, 0, 250)
rates_m5 = mt5.copy_rates_from_pos(SIMBOLO, mt5.TIMEFRAME_M5, 0, 100)
rates_m1 = mt5.copy_rates_from_pos(SIMBOLO, mt5.TIMEFRAME_M1, 0, 30)
rates_d1 = mt5.copy_rates_from_pos(SIMBOLO, mt5.TIMEFRAME_D1, 0, 50)
tick   = mt5.symbol_info_tick(SIMBOLO)
info   = mt5.symbol_info(SIMBOLO)
precio = float(tick.bid)

# ---------------- H1 ----------------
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
df_h1['VOL_REL']=v/v.rolling(20).mean()
df_h1=df_h1.dropna()
h1=df_h1.iloc[-1]
rsi_h1=round(float(h1['RSI']),1)
atr=float(h1['ATR'])
sma20=float(h1['SMA20']); sma50=float(h1['SMA50']); sma200=float(h1['SMA200'])
bb_up=round(float(h1['BB_UP']),3); bb_dn=round(float(h1['BB_DN']),3); bb_mid=round(float(h1['BB_MID']),3)
pct_b=round((precio-bb_dn)/(bb_up-bb_dn)*100,1) if (bb_up-bb_dn)!=0 else 50
vwap=round(float(h1['VWAP']),3)
vol_rel=round(float(h1['VOL_REL']),2)
vol_niv='ALTO' if vol_rel>1.5 else 'BAJO' if vol_rel<0.5 else 'NORMAL'
cam_1h=round((precio-float(df_h1.iloc[-2]['close']))/float(df_h1.iloc[-2]['close'])*100,3)
cam_4h=round((precio-float(df_h1.iloc[-5]['close']))/float(df_h1.iloc[-5]['close'])*100,3)
m_h1=round(float(np.polyfit(np.arange(20),df_h1['close'].values[-20:],1)[0]),4)
lr_h1='SUBE' if m_h1>0 else 'BAJA'

# ---------------- M5 ----------------
df_m5=pd.DataFrame(rates_m5)
c5=df_m5['close']; v5=df_m5['tick_volume']
d5=c5.diff()
g5=d5.where(d5>0,0.0).rolling(14).mean()
l5=(-d5.where(d5<0,0.0)).rolling(14).mean()
df_m5['RSI']=100-(100/(1+g5/l5.replace(0,1e-10)))
df_m5['BB_UP']=c5.rolling(20).mean()+c5.rolling(20).std()*2
df_m5['BB_DN']=c5.rolling(20).mean()-c5.rolling(20).std()*2
df_m5['VWAP']=(c5*v5).cumsum()/v5.cumsum()
df_m5['dv']=(df_m5['close']-df_m5['open'])/(df_m5['high']-df_m5['low']+0.001)*df_m5['tick_volume']
df_m5=df_m5.dropna()
m5=df_m5.iloc[-1]
rsi_m5=round(float(m5['RSI']),1)
bb_up5=round(float(m5['BB_UP']),3); bb_dn5=round(float(m5['BB_DN']),3)
pct_b5=round((precio-bb_dn5)/(bb_up5-bb_dn5)*100,1) if (bb_up5-bb_dn5)!=0 else 50
vwap5=round(float(m5['VWAP']),3)
dv=round(float(df_m5['dv'].tail(5).sum()),0)
dv_dir='COMPRADORES' if dv>0 else 'VENDEDORES'
m_m5=round(float(np.polyfit(np.arange(20),df_m5['close'].values[-20:],1)[0]),4)
lr_m5='SUBE' if m_m5>0 else 'BAJA'

# ---------------- D1 ----------------
df_d1=pd.DataFrame(rates_d1)
c1=df_d1['close']
df_d1['SMA5']=c1.rolling(5).mean()
df_d1['SMA10']=c1.rolling(10).mean()
df_d1['SMA50']=c1.rolling(50).mean()
dd=c1.diff()
gd=dd.where(dd>0,0.0).rolling(14).mean()
ld=(-dd.where(dd<0,0.0)).rolling(14).mean()
df_d1['RSI']=100-(100/(1+gd/ld.replace(0,1e-10)))
df_d1=df_d1.dropna()
d1=df_d1.iloc[-1]
rsi_d1=round(float(d1['RSI']),1)
cd=float(d1['close']); s5=float(d1['SMA5']); s10=float(d1['SMA10']); s50=float(d1['SMA50'])
if cd>s5 and cd>s10 and cd>s50: tend='ALCISTA FUERTE'
elif cd>s5 and cd>s10: tend='ALCISTA'
elif cd<s5 and cd<s10 and cd<s50: tend='BAJISTA FUERTE'
elif cd<s5 and cd<s10: tend='BAJISTA'
else: tend='LATERAL'
cam_d1=round((cd-float(df_d1.iloc[-2]['close']))/float(df_d1.iloc[-2]['close'])*100,2) if len(df_d1)>=2 else 0

# ---------------- S/R ----------------
n=3; res=[]; sop=[]
for i in range(n,len(df_m5)-n):
    hh=float(df_m5.iloc[i]['high']); ll=float(df_m5.iloc[i]['low'])
    if all(hh>=float(df_m5.iloc[i+j]['high']) for j in range(-n,n+1) if j!=0): res.append(round(hh,3))
    if all(ll<=float(df_m5.iloc[i+j]['low']) for j in range(-n,n+1) if j!=0): sop.append(round(ll,3))
res_t=sorted(set(res))[-3:]; sop_b=sorted(set(sop))[:3]

df_m1=pd.DataFrame(rates_m1)
velas=['S' if df_m1.iloc[i]['close']>df_m1.iloc[i]['open'] else 'B' for i in range(len(df_m1))]

# ---------------- SCORE ----------------
pb=0; ps=0
if tend in ['ALCISTA','ALCISTA FUERTE']: pb+=2
elif tend in ['BAJISTA','BAJISTA FUERTE']: ps+=2
if precio>sma20: pb+=1
else: ps+=1
if precio>sma200: pb+=1
else: ps+=1
if precio>vwap: pb+=1
else: ps+=1
if 55<rsi_h1<80: pb+=1
elif 20<rsi_h1<45: ps+=1
if lr_h1=='SUBE': pb+=1
else: ps+=1
if lr_m5=='SUBE': pb+=1
else: ps+=1
if pct_b<20: pb+=1
elif pct_b>80: ps+=1
if dv_dir=='COMPRADORES': pb+=1
else: ps+=1
tot=pb+ps
if pb>=6: sig='BUY FUERTE ('+str(pb)+'/'+str(tot)+')'
elif pb>=4: sig='BUY MODERADO ('+str(pb)+'/'+str(tot)+')'
elif ps>=6: sig='SELL FUERTE ('+str(ps)+'/'+str(tot)+')'
elif ps>=4: sig='SELL MODERADO ('+str(ps)+'/'+str(tot)+')'
else: sig='NEUTRO'
if rsi_h1>80: sig='OVERBOUGHT - esperar correccion'
if rsi_h1<20: sig='OVERSOLD - posible rebote'
if rsi_m5<15: sig='OVERSOLD EXTREMO M5 - rebote inminente'
if rsi_m5>85: sig='OVERBOUGHT EXTREMO M5 - correccion inminente'

if ps>=6 and lr_h1=='BAJA' and lr_m5=='BAJA': dec='SELL AGRESIVO - 0.3+ lotes'
elif ps>=4 and lr_m5=='BAJA': dec='SELL MODERADO - 0.1-0.2 lotes'
elif pb>=6 and lr_h1=='SUBE': dec='BUY AGRESIVO - 0.3+ lotes'
elif pb>=4: dec='BUY MODERADO - 0.1-0.2 lotes'
else: dec='ESPERAR'

sl_s=round(precio+atr*2,3); tp_s=round(precio-atr*3,3)
sl_b=round(precio-atr*2,3); tp_b=round(precio+atr*3,3)
gan=round(atr*3*0.3*VALOR_PTO,2); per=round(atr*2*0.3*VALOR_PTO,2)

print('')
print('PRECIO:       Bid:'+str(precio)+' Ask:'+str(tick.ask)+' | Spread:'+str(round(tick.ask-tick.bid,3)))
print('CAMBIO:       1h:'+str(cam_1h)+'% | 4h:'+str(cam_4h)+'% | 1d:'+str(cam_d1)+'%')
print('')
print('TENDENCIA D1: '+tend+' | RSI D1:'+str(rsi_d1))
print('SMA D1:       SMA5:'+str(round(s5,3))+' SMA10:'+str(round(s10,3))+' SMA50:'+str(round(s50,3)))
print('')
print('RSI:          H1:'+str(rsi_h1)+' | M5:'+str(rsi_m5))
print('SMA H1:       20:'+str(round(sma20,3))+' 50:'+str(round(sma50,3))+' 200:'+str(round(sma200,3)))
print('ATR H1:       '+str(round(atr/precio*100,3))+'%  ('+str(round(atr,3))+' USD)')
print('')
print('BB H1:        UP:'+str(bb_up)+' MID:'+str(bb_mid)+' DN:'+str(bb_dn)+' | %B:'+str(pct_b)+'%')
print('BB M5:        UP:'+str(bb_up5)+' DN:'+str(bb_dn5)+' | %B:'+str(pct_b5)+'%')
print('')
print('LR H1:        '+lr_h1+' (slope:'+str(m_h1)+')')
print('LR M5:        '+lr_m5+' (slope:'+str(m_m5)+')')
print('')
print('VWAP H1:      '+str(vwap)+' | Precio '+('SOBRE' if precio>vwap else 'BAJO')+' VWAP')
print('VWAP M5:      '+str(vwap5))
print('')
print('VOLUMEN H1:   '+str(vol_rel)+'x '+vol_niv)
print('DELTA VOL M5: '+str(int(dv))+' | '+dv_dir)
print('')
print('VELAS M1:     '+' '.join(velas[-10:]))
print('')
print('RESISTENCIAS: '+str(res_t))
print('SOPORTES:     '+str(sop_b))
print('')
print('SL/TP BUY:    SL:'+str(sl_b)+' TP:'+str(tp_b)+' | +'+str(gan)+' / -'+str(per)+' USD (0.3 lotes)')
print('SL/TP SELL:   SL:'+str(sl_s)+' TP:'+str(tp_s)+' | +'+str(gan)+' / -'+str(per)+' USD (0.3 lotes)')
print('')
print('SCORE:        BUY:'+str(pb)+' SELL:'+str(ps)+' | '+sig)
print('LOTES:        '+dec)
print('')
print('POSICIONES XBRUSD:')
pos=mt5.positions_get(symbol=SIMBOLO)
if pos:
    for p in pos:
        t='BUY' if p.type==0 else 'SELL'
        print('  '+t+' Vol:'+str(p.volume)+' @ '+str(round(p.price_open,3))+' P&L:'+str(round(p.profit,2)))
    print('  TOTAL: '+str(round(sum(p.profit for p in pos),2))+' USD')
else:
    print('  Sin posiciones')

print('')
print('SPREAD BRENT-WTI:')
try:
    mt5.symbol_select('SpotCrude', True)
    tw = mt5.symbol_info_tick('SpotCrude')
    if tw is not None:
        sp = round(precio - tw.bid, 3)
        print('  XBRUSD:'+str(precio)+' | XTIUSD:'+str(tw.bid)+' | Spread:'+str(sp))
except Exception as e:
    print('  Error: '+str(e))

print('')
print('NOTICIAS BRENT:')
try:
    r=requests.get('https://newsapi.org/v2/everything',
        params={'q':'Brent crude oil price','language':'en',
                'sortBy':'publishedAt','pageSize':3,
                'apiKey':NEWSAPI_KEY},timeout=10)
    dd2=r.json()
    if dd2.get('status')=='ok':
        for a in dd2['articles'][:3]:
            print('  - '+a['title'][:75])
except: print('  Error noticias')

mt5.shutdown()
print('')
print('=' * 65)

# ================================================================
# FLUJO DE ORDENES DETALLADO
# ================================================================
try:
    import MetaTrader5 as mt5_d
    import pandas as pd_d
    mt5_d.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')
    mt5_d.symbol_select('SpotBrent', True)

    r5 = mt5_d.copy_rates_from_pos('SpotBrent', mt5_d.TIMEFRAME_M5, 0, 60)
    d5 = pd_d.DataFrame(r5)
    d5['dv'] = (d5['close']-d5['open'])/((d5['high']-d5['low']).replace(0,0.001))*d5['tick_volume']
    dv5 = int(d5['dv'].tail(5).sum())
    dv10 = int(d5['dv'].tail(10).sum())
    vwap5 = float((d5['close']*d5['tick_volume']).cumsum().iloc[-1] / d5['tick_volume'].cumsum().iloc[-1])

    rh = mt5_d.copy_rates_from_pos('SpotBrent', mt5_d.TIMEFRAME_H1, 0, 60)
    dh = pd_d.DataFrame(rh)
    vwaph = float((dh['close']*dh['tick_volume']).cumsum().iloc[-1] / dh['tick_volume'].cumsum().iloc[-1])

    tk = mt5_d.symbol_info_tick('SpotBrent')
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
    print('VWAP H1: ' + str(round(vwaph,3)) + ' | Precio ' + ('SOBRE' if pr > vwaph else 'BAJO') + ' VWAP')
    print('VWAP M5: ' + str(round(vwap5,3)) + ' | Precio ' + ('SOBRE' if pr > vwap5 else 'BAJO') + ' VWAP')
    print('')
    print('DELTA POR VELA M5 (ultimas 5):')
    for i in range(len(d5)-5, len(d5)):
        x = d5.iloc[i]
        s = 'COMPRA' if x['dv'] > 0 else 'VENTA '
        print('  ' + s + ' ' + str(int(x['dv'])).rjust(8) + ' | close ' + str(round(x['close'],3)))
    print('-' * 60)
    mt5_d.shutdown()
except Exception as e:
    print('Error flujo: ' + str(e))

