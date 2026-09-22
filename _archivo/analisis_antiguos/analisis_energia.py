# -*- coding: utf-8 -*-
import MetaTrader5 as mt5
import pandas as pd
import yfinance as yf
import json
import os
from datetime import datetime
import pytz

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')

UK_TZ = pytz.timezone('Europe/London')

print('=' * 65)
print('DIVERSIFICA — ANALISIS ENERGIA')
print(datetime.now(UK_TZ).strftime('%Y-%m-%d %H:%M:%S UK'))
print('=' * 65)

def get_rsi(rates, p=14):
    df = pd.DataFrame(rates)
    d = df['close'].diff()
    g = d.where(d>0,0.0).rolling(p).mean()
    l = (-d.where(d<0,0.0)).rolling(p).mean()
    return round(float((100-(100/(1+g/l.replace(0,1e-10)))).iloc[-1]),1)

def get_bb(rates):
    df = pd.DataFrame(rates)
    sma = df['close'].rolling(20).mean()
    std = df['close'].rolling(20).std()
    up  = sma + std*2
    dn  = sma - std*2
    c   = float(df['close'].iloc[-1])
    pct = round((c-float(dn.iloc[-1]))/(float(up.iloc[-1])-float(dn.iloc[-1]))*100,1)
    return round(float(up.iloc[-1]),3), round(float(sma.iloc[-1]),3), round(float(dn.iloc[-1]),3), pct

def get_sr_m5(sim):
    rates = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_M5, 0, 60)
    if rates is None: return [], []
    df = pd.DataFrame(rates)
    n=3; r=[]; s=[]
    for i in range(n, len(df)-n):
        h=float(df.iloc[i]['high']); l=float(df.iloc[i]['low'])
        if all(h>=float(df.iloc[i+j]['high']) for j in range(-n,n+1) if j!=0): r.append(round(h,3))
        if all(l<=float(df.iloc[i+j]['low']) for j in range(-n,n+1) if j!=0): s.append(round(l,3))
    return sorted(set(r))[-3:], sorted(set(s))[:3]

def get_tend_d1(sim):
    rates = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_D1, 0, 15)
    if rates is None: return 'NEUTRO'
    df = pd.DataFrame(rates)
    df['s5']  = df['close'].rolling(5).mean()
    df['s10'] = df['close'].rolling(10).mean()
    df = df.dropna()
    r = df.iloc[-1]
    c=float(r['close']); s5=float(r['s5']); s10=float(r['s10'])
    if c>s5 and c>s10: return 'BUY'
    if c<s5 and c<s10: return 'SELL'
    return 'NEUTRO'

def get_velas_m1(sim):
    rates = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_M1, 0, 5)
    if rates is None: return []
    df = pd.DataFrame(rates)
    return ['S' if df.iloc[i]['close']>df.iloc[i]['open'] else 'B' for i in range(len(df))]

INSTRUMENTOS = {
    'SpotBrent': {'vp': 1000.0},
    'SpotCrude': {'vp': 1000.0},
    'NatGas': {'vp': 10000.0},
}

for sim, cfg in INSTRUMENTOS.items():
    mt5.symbol_select(sim, True)

    rates_h1 = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_H1, 0, 250)
    rates_m5 = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_M5, 0, 30)
    rates_m1 = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_M1, 0, 20)

    if rates_h1 is None: continue

    tick  = mt5.symbol_info_tick(sim)
    bid   = float(tick.bid)
    ask   = float(tick.ask)

    df_h1 = pd.DataFrame(rates_h1)
    df_h1['sma20']  = df_h1['close'].rolling(20).mean()
    df_h1['sma200'] = df_h1['close'].rolling(200).mean()
    tr = pd.concat([df_h1['high']-df_h1['low'],
                    (df_h1['high']-df_h1['close'].shift()).abs(),
                    (df_h1['low']-df_h1['close'].shift()).abs()],axis=1).max(axis=1)
    df_h1['atr'] = tr.rolling(14).mean()
    df_h1 = df_h1.dropna()

    if len(df_h1) == 0: continue

    h1      = df_h1.iloc[-1]
    close   = float(h1['close'])
    sma20   = float(h1['sma20'])
    sma200  = float(h1['sma200'])
    atr     = float(h1['atr'])
    atr_pct = round(atr/close*100,3)

    rsi_h1  = get_rsi(rates_h1)
    rsi_m5  = get_rsi(rates_m5) if rates_m5 is not None else 50
    bb_up, bb_mid, bb_dn, pct_b = get_bb(rates_m5) if rates_m5 is not None else (0,0,0,50)
    tend_d1 = get_tend_d1(sim)
    velas   = get_velas_m1(sim)
    res, sop = get_sr_m5(sim)

    cambio_1h = round((close-float(df_h1.iloc[-2]['close']))/float(df_h1.iloc[-2]['close'])*100,3)

    sl_dist = atr * 2.0
    tp_dist = atr * 3.0
    sl_buy  = round(close - sl_dist, 3)
    tp_buy  = round(close + tp_dist, 3)
    sl_sell = round(close + sl_dist, 3)
    tp_sell = round(close - tp_dist, 3)

    senal = 'NEUTRO'
    if tend_d1=='BUY' and close>sma20 and close>sma200 and 55<rsi_h1<85: senal='BUY ✅'
    elif tend_d1=='SELL' and close<sma20 and close<sma200 and 25<rsi_h1<45: senal='SELL ✅'
    elif rsi_h1 < 30: senal='OVERSOLD REBOTE BUY?'
    elif rsi_h1 > 75: senal='OVERBOUGHT REBOTE SELL?'

    print()
    print('-' * 65)
    print('  ' + sim + ' | Bid:' + str(bid) + ' Ask:' + str(ask) + ' | Cambio 1h:' + str(cambio_1h) + '%')
    print('-' * 65)
    print('  TENDENCIA D1:   ' + tend_d1)
    print('  RSI H1:         ' + str(rsi_h1) + ' | RSI M5: ' + str(rsi_m5))
    print('  SMA20/200 H1:   ' + str(round(sma20,3)) + ' / ' + str(round(sma200,3)))
    print('  ATR H1:         ' + str(atr_pct) + '%')
    print('  BB M5:          UP:' + str(bb_up) + ' MID:' + str(bb_mid) + ' DN:' + str(bb_dn) + ' | %B:' + str(pct_b) + '%')
    print('  VELAS M1:       ' + ' '.join(velas))
    print()
    print('  RESISTENCIAS:   ' + str(res))
    print('  SOPORTES:       ' + str(sop))
    print()
    print('  SL/TP BUY:      SL:' + str(sl_buy) + ' | TP:' + str(tp_buy))
    print('  SL/TP SELL:     SL:' + str(sl_sell) + ' | TP:' + str(tp_sell))
    print()
    print('  >>> SENAL:      ' + senal)

# FINBERT
print()
print('=' * 65)
print('FINBERT NEWS — ENERGIA')
print('=' * 65)
ctx_path = 'C:/diversifica/energy_context.json'
if os.path.exists(ctx_path):
    with open(ctx_path, 'r') as f:
        ctx = json.load(f)
    print('Fecha: ' + ctx.get('fecha','') + ' ' + ctx.get('hora',''))
    print('DXY: ' + ctx.get('dxy',{}).get('sesgo','N/A') + ' | EIA: ' + ctx.get('eia',{}).get('sesgo','N/A'))
    print()
    for sim in ['SpotBrent','SpotCrude','NatGas']:
        c = ctx.get(sim,{})
        sesgo = c.get('sesgo_final','N/A')
        conf  = c.get('confianza',0)
        op    = 'SI' if c.get('operar') else 'NO'
        tops  = c.get('top_titulares',[])
        print('  ' + sim + ': ' + sesgo + ' (' + str(round(conf,2)) + ') | Operar:' + op)
        for t in tops[:2]:
            print('    - ' + t[:70])
else:
    print('  Sin contexto — corre finbert_news.py primero')

# MACRO
print()
print('=' * 65)
print('CONTEXTO MACRO')
print('=' * 65)
try:
    vix = yf.download('^VIX', period='2d', interval='1h', progress=False, auto_adjust=True)
    if isinstance(vix.columns, pd.MultiIndex): vix.columns = vix.columns.get_level_values(0)
    vix_v = round(float(vix['Close'].iloc[-1]),2)
    vix_c = round((float(vix['Close'].iloc[-1])-float(vix['Close'].iloc[-2]))/float(vix['Close'].iloc[-2])*100,2)
    print('  VIX: ' + str(vix_v) + ' (' + str(vix_c) + '%) | ' + ('SUBE' if vix_c>0 else 'BAJA'))
except: print('  VIX: error')
try:
    dxy = yf.download('DX-Y.NYB', period='2d', interval='1h', progress=False, auto_adjust=True)
    if isinstance(dxy.columns, pd.MultiIndex): dxy.columns = dxy.columns.get_level_values(0)
    dxy_v = round(float(dxy['Close'].iloc[-1]),3)
    dxy_c = round((float(dxy['Close'].iloc[-1])-float(dxy['Close'].iloc[-2]))/float(dxy['Close'].iloc[-2])*100,3)
    print('  DXY: ' + str(dxy_v) + ' (' + str(dxy_c) + '%) | ' + ('Dolar sube' if dxy_c>0 else 'Dolar baja'))
except: print('  DXY: error')

mt5.shutdown()
print()
print('=' * 65)
