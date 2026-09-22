import MetaTrader5 as mt5
import pandas as pd
import os

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')

simbolos = ['XAUUSD', 'GER40', 'NAS100', 'SpotBrent', 'SpotCrude', 'NatGas']
os.makedirs('C:/diversifica/data_m5', exist_ok=True)

for sim in simbolos:
    mt5.symbol_select(sim, True)
    rates = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_M5, 0, 288)  # 24h de M5
    if rates is None or len(rates) == 0:
        print(sim + ': sin datos')
        continue
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s', utc=True)
    df.to_csv('C:/diversifica/data_m5/' + sim + '_M5.csv', index=False)
    print(sim + ': ' + str(len(df)) + ' velas M5')

mt5.shutdown()
print('Listo!')
