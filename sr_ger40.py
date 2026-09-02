import MetaTrader5 as mt5
import pandas as pd

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')
mt5.symbol_select('GER40', True)

rates = mt5.copy_rates_from_pos('GER40', mt5.TIMEFRAME_M1, 0, 120)
df = pd.DataFrame(rates)
df['time'] = pd.to_datetime(df['time'], unit='s')

# Swing highs y lows
resistencias = []
soportes = []
n = 3
for i in range(n, len(df)-n):
    h = float(df.iloc[i]['high'])
    l = float(df.iloc[i]['low'])
    if all(h >= float(df.iloc[i+j]['high']) for j in range(-n,n+1) if j!=0):
        resistencias.append(round(h,2))
    if all(l <= float(df.iloc[i+j]['low']) for j in range(-n,n+1) if j!=0):
        soportes.append(round(l,2))

precio_actual = float(df.iloc[-1]['close'])
print('Precio actual: ' + str(precio_actual))
print('Maximo 2h: ' + str(round(df['high'].max(),2)))
print('Minimo 2h: ' + str(round(df['low'].min(),2)))
print('Resistencias: ' + str(sorted(set(resistencias))[-5:]))
print('Soportes:     ' + str(sorted(set(soportes))[:5]))

mt5.shutdown()
