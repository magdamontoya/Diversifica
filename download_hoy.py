import MetaTrader5 as mt5
import pandas as pd
import os

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')
simbolos = ['XAUUSD', 'GER40', 'NAS100', 'SpotBrent', 'SpotCrude', 'NatGas']
os.makedirs('C:/diversifica/data_hoy', exist_ok=True)

for sim in simbolos:
    mt5.symbol_select(sim, True)
    # H1 ultimas 24 horas
    rates_h1 = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_H1, 0, 24)
    # D1 ultimos 15 dias
    rates_d1 = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_D1, 0, 15)
    if rates_h1 is not None:
        df_h1 = pd.DataFrame(rates_h1)
        df_h1['time'] = pd.to_datetime(df_h1['time'], unit='s', utc=True)
        df_h1.to_csv('C:/diversifica/data_hoy/' + sim + '_H1_hoy.csv', index=False)
    if rates_d1 is not None:
        df_d1 = pd.DataFrame(rates_d1)
        df_d1['time'] = pd.to_datetime(df_d1['time'], unit='s', utc=True)
        df_d1.to_csv('C:/diversifica/data_hoy/' + sim + '_D1_hoy.csv', index=False)
    print(sim + ' OK')

mt5.shutdown()
