import MetaTrader5 as mt5
import pandas as pd

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')
mt5.symbol_select('NatGas', True)
rates = mt5.copy_rates_from_pos('NatGas', mt5.TIMEFRAME_H1, 0, 50000)
if rates is not None and len(rates) > 0:
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s', utc=True)
    df = df.rename(columns={'open':'Open','high':'High','low':'Low','close':'Close','tick_volume':'Volume'})
    df.to_csv('C:/diversifica/data_energy/XNGUSD_H1.csv', index=True)
    print('XNGUSD: ' + str(len(df)) + ' velas')
else:
    print('XNGUSD: sin datos')
mt5.shutdown()
