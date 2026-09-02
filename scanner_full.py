import MetaTrader5 as mt5
import pandas as pd

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')

symbols = mt5.symbols_get()
resultados = []

for s in symbols:
    sim = s.name
    try:
        mt5.symbol_select(sim, True)
        rates_h1 = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_H1, 0, 30)
        rates_d1 = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_D1, 0, 15)
        if rates_h1 is None or len(rates_h1) < 20: continue
        if rates_d1 is None or len(rates_d1) < 12: continue

        df_h1 = pd.DataFrame(rates_h1)
        df_d1 = pd.DataFrame(rates_d1)

        df_d1['SMA5']  = df_d1['close'].rolling(5).mean()
        df_d1['SMA10'] = df_d1['close'].rolling(10).mean()
        df_d1 = df_d1.dropna()
        if len(df_d1) == 0: continue
        d1 = df_d1.iloc[-1]
        c_d1 = float(d1['close'])
        if c_d1 > float(d1['SMA5']) and c_d1 > float(d1['SMA10']): tend = 'BUY'
        elif c_d1 < float(d1['SMA5']) and c_d1 < float(d1['SMA10']): tend = 'SELL'
        else: tend = 'NEUTRO'

        delta = df_h1['close'].diff()
        gain = delta.where(delta>0,0.0).rolling(10).mean()
        loss = (-delta.where(delta<0,0.0)).rolling(10).mean()
        df_h1['RSI'] = 100-(100/(1+gain/loss.replace(0,1e-10)))
        tr = pd.concat([df_h1['high']-df_h1['low'],
                       (df_h1['high']-df_h1['close'].shift()).abs(),
                       (df_h1['low']-df_h1['close'].shift()).abs()],axis=1).max(axis=1)
        df_h1['ATR'] = tr.rolling(10).mean()
        df_h1 = df_h1.dropna()
        if len(df_h1) < 3: continue

        h1 = df_h1.iloc[-1]
        precio   = float(h1['close'])
        rsi      = float(h1['RSI'])
        atr_pct  = float(h1['ATR'])/precio*100
        cambio1h = (precio - float(df_h1.iloc[-2]['close'])) / float(df_h1.iloc[-2]['close']) * 100

        senal = ''; score = 0
        if tend == 'BUY'  and 55 < rsi < 80: senal = 'BUY ✅';         score = 3
        elif tend == 'SELL' and 20 < rsi < 45: senal = 'SELL ✅';       score = 3
        elif tend == 'SELL' and rsi < 20:       senal = 'REBOTE BUY ⚡'; score = 2
        elif tend == 'BUY'  and rsi > 80:       senal = 'REBOTE SELL ⚡';score = 2
        elif rsi < 15:                           senal = 'OVERSOLD ⚠️';  score = 1
        elif rsi > 85:                           senal = 'OVERBOUGHT ⚠️';score = 1

        if score > 0:
            resultados.append({'sim':sim,'precio':precio,'tend':tend,
                'rsi':round(rsi,1),'atr_pct':round(atr_pct,3),
                'cambio1h':round(cambio1h,2),'senal':senal,'score':score})
    except:
        continue

mt5.shutdown()
resultados = sorted(resultados, key=lambda x: x['score'], reverse=True)
print('OPORTUNIDADES: ' + str(len(resultados)))
print('=' * 85)
for r in resultados:
    print(r['sim'] + ' | ' + str(r['precio']) +
          ' | D1:' + r['tend'] +
          ' | RSI:' + str(r['rsi']) +
          ' | ATR%:' + str(r['atr_pct']) +
          ' | 1h:' + str(r['cambio1h']) + '%' +
          ' | ' + r['senal'])
print('=' * 85)
