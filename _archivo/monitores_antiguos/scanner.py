import MetaTrader5 as mt5
import pandas as pd
import pytz
from datetime import datetime

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')

ET_TZ = pytz.timezone('America/New_York')

simbolos = ['XAUUSD', 'GER40', 'NAS100', 'SpotBrent', 'SpotCrude', 'NatGas', 
            'EURUSD', 'GBPUSD', 'USDJPY', 'USDCHF']

print('SCANNER DE OPORTUNIDADES')
print('=' * 80)

for sim in simbolos:
    try:
        mt5.symbol_select(sim, True)
        
        rates_m5 = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_M5, 0, 60)
        rates_h1 = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_H1, 0, 50)
        rates_d1 = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_D1, 0, 15)
        
        if rates_m5 is None or rates_h1 is None or rates_d1 is None:
            continue

        df_m5 = pd.DataFrame(rates_m5)
        df_h1 = pd.DataFrame(rates_h1)
        df_d1 = pd.DataFrame(rates_d1)

        # D1 tendencia
        df_d1['SMA5']  = df_d1['close'].rolling(5).mean()
        df_d1['SMA10'] = df_d1['close'].rolling(10).mean()
        d1 = df_d1.iloc[-1]
        c_d1 = float(d1['close'])
        if c_d1 > float(d1['SMA5']) and c_d1 > float(d1['SMA10']): tend = 'BUY'
        elif c_d1 < float(d1['SMA5']) and c_d1 < float(d1['SMA10']): tend = 'SELL'
        else: tend = 'NEUTRO'

        # H1 indicadores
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

        h1 = df_h1.iloc[-1]
        precio  = float(h1['close'])
        sma20   = float(h1['SMA20'])
        sma200  = float(h1['SMA200'])
        rsi     = float(h1['RSI'])
        atr     = float(h1['ATR'])
        atr_pct = atr/precio*100

        # Cambio ultima hora
        cambio_1h = (precio - float(df_h1.iloc[-2]['close'])) / float(df_h1.iloc[-2]['close']) * 100

        # Squeeze momentum M5
        df_m5['delta'] = df_m5['close'].diff()
        gain_m5 = df_m5['delta'].where(df_m5['delta']>0,0.0).rolling(14).mean()
        loss_m5 = (-df_m5['delta'].where(df_m5['delta']<0,0.0)).rolling(14).mean()
        df_m5['RSI'] = 100-(100/(1+gain_m5/loss_m5.replace(0,1e-10)))
        rsi_m5 = float(df_m5['RSI'].iloc[-1])

        # Senal
        senal = 'NEUTRO'
        if tend == 'BUY' and precio > sma20 and precio > sma200 and 55 < rsi < 85:
            senal = 'BUY ✅'
        elif tend == 'SELL' and precio < sma20 and precio < sma200 and 25 < rsi < 45:
            senal = 'SELL ✅'
        elif tend == 'BUY' and rsi < 35:
            senal = 'BUY OVERSOLD ⚡'
        elif tend == 'SELL' and rsi > 65:
            senal = 'SELL OVERBOUGHT ⚡'

        print(sim + ' | ' + str(round(precio,4)) + 
              ' | D1:' + tend + 
              ' | RSI:' + str(round(rsi,1)) + 
              ' | ATR%:' + str(round(atr_pct,3)) +
              ' | 1h:' + str(round(cambio_1h,2)) + '%' +
              ' | ' + senal)

    except Exception as e:
        print(sim + ' | Error: ' + str(e))

mt5.shutdown()
print('=' * 80)
