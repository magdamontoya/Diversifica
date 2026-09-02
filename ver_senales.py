import MetaTrader5 as mt5
import pandas as pd
import pytz
from datetime import datetime

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')

UK_TZ = pytz.timezone('Europe/London')
ET_TZ = pytz.timezone('America/New_York')

simbolos = ['XAUUSD', 'GER40', 'NAS100']

for sim in simbolos:
    mt5.symbol_select(sim, True)
    rates_h1 = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_H1, 0, 250)
    rates_d1 = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_D1, 0, 15)
    
    df = pd.DataFrame(rates_h1)
    c = df['close']; h = df['high']; l = df['low']
    df['SMA20']  = c.rolling(20).mean()
    df['SMA200'] = c.rolling(200).mean()
    delta = c.diff()
    gain = delta.where(delta>0,0.0).rolling(14).mean()
    loss = (-delta.where(delta<0,0.0)).rolling(14).mean()
    df['RSI'] = 100-(100/(1+gain/loss.replace(0,1e-10)))
    tr = pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    df['ATR'] = tr.rolling(14).mean()
    
    df_d1 = pd.DataFrame(rates_d1)
    df_d1['SMA5']  = df_d1['close'].rolling(5).mean()
    df_d1['SMA10'] = df_d1['close'].rolling(10).mean()
    d1 = df_d1.iloc[-1]
    close_d1 = float(d1['close'])
    sma5 = float(d1['SMA5']); sma10 = float(d1['SMA10'])
    if close_d1>sma5 and close_d1>sma10: tend = 'BUY'
    elif close_d1<sma5 and close_d1<sma10: tend = 'SELL'
    else: tend = 'NEUTRO'
    
    r = df.iloc[-1]
    close = float(r['close'])
    sma20 = float(r['SMA20']); sma200 = float(r['SMA200'])
    rsi = float(r['RSI']); atr = float(r['ATR'])
    atr_pct = atr/close*100
    
    print(sim + ' | Close:' + str(round(close,2)) + 
          ' | D1:' + tend + 
          ' | RSI:' + str(round(rsi,1)) + 
          ' | ATR%:' + str(round(atr_pct,3)) +
          ' | SMA20:' + str(round(sma20,2)) + 
          ' | SMA200:' + str(round(sma200,2)))

mt5.shutdown()
