# -*- coding: utf-8 -*-
import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import yfinance as yf
import json
import os
from datetime import datetime
import pytz

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')
UK_TZ = pytz.timezone('Europe/London')

print('=' * 65)
print('DIVERSIFICA â€” ANALISIS COMPLETO v2')
print(datetime.now(UK_TZ).strftime('%Y-%m-%d %H:%M:%S UK'))
print('=' * 65)

def get_rsi(rates, p=14):
    df = pd.DataFrame(rates)
    d = df['close'].diff()
    g = d.where(d>0,0.0).rolling(p).mean()
    l = (-d.where(d<0,0.0)).rolling(p).mean()
    return round(float((100-(100/(1+g/l.replace(0,1e-10)))).iloc[-1]),1)

def get_bb(rates, p=20):
    df = pd.DataFrame(rates)
    sma = df['close'].rolling(p).mean()
    std = df['close'].rolling(p).std()
    up  = sma + std*2
    dn  = sma - std*2
    c   = float(df['close'].iloc[-1])
    u   = float(up.iloc[-1]); d2 = float(dn.iloc[-1])
    pct = round((c-d2)/(u-d2)*100,1) if (u-d2) != 0 else 50
    return round(u,3), round(float(sma.iloc[-1]),3), round(d2,3), pct

def get_linear_regression(rates, p=20):
    df = pd.DataFrame(rates).tail(p)
    x = np.arange(len(df))
    y = df['close'].values
    m, b = np.polyfit(x, y, 1)
    ultimo = float(y[-1])
    pred   = m * (len(df)-1) + b
    tendencia = 'SUBE' if m > 0 else 'BAJA'
    return round(m, 4), round(pred, 3), tendencia

def get_volumen_ratio(rates):
    df = pd.DataFrame(rates)
    vol_actual  = float(df['tick_volume'].iloc[-1])
    vol_promedio = float(df['tick_volume'].rolling(20).mean().iloc[-1])
    ratio = round(vol_actual/vol_promedio, 2) if vol_promedio > 0 else 1.0
    nivel = 'ALTO âš¡' if ratio > 1.5 else 'BAJO âš ï¸' if ratio < 0.5 else 'NORMAL'
    return ratio, nivel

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
    'NAS100': {'filling': 1, 'vp': 10.0,   'lotes': 0.10},
    'XAUUSD': {'filling': 0, 'vp': 100.0,  'lotes': 0.05},
    'GER40':  {'filling': 1, 'vp': 11.55,  'lotes': 0.05},
}

for sim, cfg in INSTRUMENTOS.items():
    mt5.symbol_select(sim, True)

    rates_h1 = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_H1, 0, 250)
    rates_m5 = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_M5, 0, 60)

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
    bb_up_h1, bb_mid_h1, bb_dn_h1, pct_b_h1 = get_bb(rates_h1)
    tend_d1 = get_tend_d1(sim)
    velas   = get_velas_m1(sim)
    res, sop = get_sr_m5(sim)
    vol_ratio, vol_nivel = get_volumen_ratio(rates_h1)
    lr_slope, lr_pred, lr_tend = get_linear_regression(rates_h1, 20)
    lr_slope_m5, lr_pred_m5, lr_tend_m5 = get_linear_regression(rates_m5, 20) if rates_m5 is not None else (0,0,'NEUTRO')

    cambio_1h = round((close-float(df_h1.iloc[-2]['close']))/float(df_h1.iloc[-2]['close'])*100,3)
    cambio_4h = round((close-float(df_h1.iloc[-5]['close']))/float(df_h1.iloc[-5]['close'])*100,3)

    sl_dist = atr * 2.0
    tp_dist = atr * 3.0
    sl_buy  = round(close - sl_dist, 3)
    tp_buy  = round(close + tp_dist, 3)
    sl_sell = round(close + sl_dist, 3)
    tp_sell = round(close - tp_dist, 3)
    gan_tp  = round(tp_dist * cfg['vp'] * cfg['lotes'], 2)
    per_sl  = round(sl_dist * cfg['vp'] * cfg['lotes'], 2)

    # SeÃ±al combinada
    puntos_buy = 0; puntos_sell = 0
    if tend_d1 == 'BUY': puntos_buy += 2
    elif tend_d1 == 'SELL': puntos_sell += 2
    if close > sma20: puntos_buy += 1
    else: puntos_sell += 1
    if close > sma200: puntos_buy += 1
    else: puntos_sell += 1
    if 55 < rsi_h1 < 80: puntos_buy += 1
    elif 20 < rsi_h1 < 45: puntos_sell += 1
    if lr_tend == 'SUBE': puntos_buy += 1
    elif lr_tend == 'BAJA': puntos_sell += 1
    if lr_tend_m5 == 'SUBE': puntos_buy += 1
    elif lr_tend_m5 == 'BAJA': puntos_sell += 1
    if pct_b < 20: puntos_buy += 1
    elif pct_b > 80: puntos_sell += 1

    total = puntos_buy + puntos_sell
    if puntos_buy >= 5: senal = 'BUY FUERTE âœ… (' + str(puntos_buy) + '/' + str(total) + ')'
    elif puntos_buy >= 3: senal = 'BUY MODERADO (' + str(puntos_buy) + '/' + str(total) + ')'
    elif puntos_sell >= 5: senal = 'SELL FUERTE âœ… (' + str(puntos_sell) + '/' + str(total) + ')'
    elif puntos_sell >= 3: senal = 'SELL MODERADO (' + str(puntos_sell) + '/' + str(total) + ')'
    else: senal = 'NEUTRO'
    if rsi_h1 > 85: senal = 'OVERBOUGHT â€” esperar correccion'
    if rsi_h1 < 20: senal = 'OVERSOLD â€” posible rebote BUY'

    print()
    print('-' * 65)
    print('  ' + sim + ' | Bid:' + str(round(bid,3)) + ' Ask:' + str(round(ask,3)))
    print('  Cambio 1h:' + str(cambio_1h) + '% | Cambio 4h:' + str(cambio_4h) + '%')
    print('-' * 65)
    print('  TENDENCIA D1:    ' + tend_d1)
    print('  RSI H1:          ' + str(rsi_h1) + ' | RSI M5: ' + str(rsi_m5))
    print('  SMA20 H1:        ' + str(round(sma20,3)) + ' | SMA200 H1: ' + str(round(sma200,3)))
    print('  ATR H1:          ' + str(atr_pct) + '%')
    print()
    print('  BB H1:           UP:' + str(bb_up_h1) + ' MID:' + str(bb_mid_h1) + ' DN:' + str(bb_dn_h1) + ' | %B:' + str(pct_b_h1) + '%')
    print('  BB M5:           UP:' + str(bb_up) + ' MID:' + str(bb_mid) + ' DN:' + str(bb_dn) + ' | %B:' + str(pct_b) + '%')
    print()
    print('  LR H1 (20):      Slope:' + str(lr_slope) + ' | Tendencia:' + lr_tend)
    print('  LR M5 (20):      Slope:' + str(lr_slope_m5) + ' | Tendencia:' + lr_tend_m5)
    print()
    print('  VOLUMEN H1:      ' + str(vol_ratio) + 'x ' + vol_nivel)
    print('  VELAS M1:        ' + ' '.join(velas))
    print()
    print('  RESISTENCIAS M5: ' + str(res))
    print('  SOPORTES M5:     ' + str(sop))
    print()
    print('  SL/TP BUY:       SL:' + str(sl_buy) + ' TP:' + str(tp_buy) + ' | +$' + str(gan_tp) + ' / -$' + str(per_sl))
    print('  SL/TP SELL:      SL:' + str(sl_sell) + ' TP:' + str(tp_sell) + ' | +$' + str(gan_tp) + ' / -$' + str(per_sl))
    print()
    print('  >>> SENAL:       ' + senal)

# NOTICIAS
print()
print('=' * 65)
print('NOTICIAS RECIENTES')
print('=' * 65)
try:
    import requests
    from claves import NEWSAPI_KEY
    queries = {
        'NAS100/Tech': 'nasdaq technology stocks market today',
        'XAUUSD/Gold': 'gold price market today',
        'GER40/DAX':   'DAX germany stock market today',
    }
    for nombre, query in queries.items():
        r = requests.get('https://newsapi.org/v2/everything',
            params={'q': query, 'language': 'en', 'sortBy': 'publishedAt',
                    'pageSize': 2, 'apiKey': NEWSAPI_KEY}, timeout=10)
        data = r.json()
        print()
        print('  [' + nombre + ']')
        if data.get('status') == 'ok':
            for a in data['articles'][:2]:
                print('    - ' + a['title'][:75])
        else:
            print('    Error: ' + data.get('message',''))
except Exception as e:
    print('  Error noticias: ' + str(e))

# CONTEXTO MACRO
print()
print('=' * 65)
print('CONTEXTO MACRO')
print('=' * 65)
try:
    vix = yf.download('^VIX', period='2d', interval='1h', progress=False, auto_adjust=True)
    if isinstance(vix.columns, pd.MultiIndex): vix.columns = vix.columns.get_level_values(0)
    vix_v = round(float(vix['Close'].iloc[-1]),2)
    vix_c = round((float(vix['Close'].iloc[-1])-float(vix['Close'].iloc[-2]))/float(vix['Close'].iloc[-2])*100,2)
    print('  VIX: ' + str(vix_v) + ' (' + str(vix_c) + '%) | ' + ('SUBE â€” cautela' if vix_c>0 else 'BAJA â€” risk on'))
except: print('  VIX: error')
try:
    dxy = yf.download('DX-Y.NYB', period='2d', interval='1h', progress=False, auto_adjust=True)
    if isinstance(dxy.columns, pd.MultiIndex): dxy.columns = dxy.columns.get_level_values(0)
    dxy_v = round(float(dxy['Close'].iloc[-1]),3)
    dxy_c = round((float(dxy['Close'].iloc[-1])-float(dxy['Close'].iloc[-2]))/float(dxy['Close'].iloc[-2])*100,3)
    print('  DXY: ' + str(dxy_v) + ' (' + str(dxy_c) + '%) | ' + ('Dolar sube' if dxy_c>0 else 'Dolar baja â€” favorece mercados'))
except: print('  DXY: error')

# POSICIONES ABIERTAS
print()
print('=' * 65)
print('POSICIONES ABIERTAS')
print('=' * 65)
pos = mt5.positions_get()
if pos:
    pnl_total = 0
    for p in pos:
        tipo = 'BUY' if p.type==0 else 'SELL'
        print('  ' + p.symbol + ' | ' + tipo + ' | Vol:' + str(p.volume) +
              ' | Entrada:' + str(round(p.price_open,3)) +
              ' | Actual:' + str(round(p.price_current,3)) +
              ' | P&L:$' + str(round(p.profit,2)))
        pnl_total += p.profit
    print('  TOTAL P&L: $' + str(round(pnl_total,2)))
else:
    print('  Sin posiciones abiertas')

mt5.shutdown()
print()
print('=' * 65)
