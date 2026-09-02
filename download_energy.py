import MetaTrader5 as mt5
import pandas as pd
import os

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')

simbolos = ['SpotBrent', 'SpotCrude', 'NATGAS']
timeframe = mt5.TIMEFRAME_H1
barras = 50000

os.makedirs('C:/diversifica/data_energy', exist_ok=True)

for sim in simbolos:
    mt5.symbol_select(sim, True)
    rates = mt5.copy_rates_from_pos(sim, timeframe, 0, barras)
    if rates is None or len(rates) == 0:
        print(sim + ': sin datos')
        continue
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s', utc=True)
    df = df.rename(columns={'open':'Open','high':'High','low':'Low','close':'Close','tick_volume':'Volume'})
    df.to_csv('C:/diversifica/data_energy/' + sim + '_H1.csv', index=True)
    print(sim + ': ' + str(len(df)) + ' velas')

mt5.shutdown()
print('Listo!')
