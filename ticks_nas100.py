import MetaTrader5 as mt5
import pandas as pd

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')
mt5.symbol_select('NAS100', True)

# M1 ultimos 30 minutos
rates_m1 = mt5.copy_rates_from_pos('NAS100', mt5.TIMEFRAME_M1, 0, 30)
df = pd.DataFrame(rates_m1)
df['time'] = pd.to_datetime(df['time'], unit='s')

n = 3
resistencias = []
soportes = []
for i in range(n, len(df)-n):
    h = float(df.iloc[i]['high']); l = float(df.iloc[i]['low'])
    if all(h >= float(df.iloc[i+j]['high']) for j in range(-n,n+1) if j!=0):
        resistencias.append(round(h,2))
    if all(l <= float(df.iloc[i+j]['low']) for j in range(-n,n+1) if j!=0):
        soportes.append(round(l,2))

precio = float(df.iloc[-1]['close'])
maximo = round(df['high'].max(),2)
minimo = round(df['low'].min(),2)
cambio = (precio - float(df.iloc[0]['open'])) / float(df.iloc[0]['open']) * 100

print('Precio actual: ' + str(precio))
print('Maximo 30min: ' + str(maximo))
print('Minimo 30min: ' + str(minimo))
print('Cambio 30min: ' + str(round(cambio,2)) + '%')
print('Resistencias M1: ' + str(sorted(set(resistencias))[-3:]))
print('Soportes M1:     ' + str(sorted(set(soportes))[:3]))

# Ticks ultimos 100
ticks = mt5.copy_ticks_from_pos('NAS100', 0, 100, mt5.COPY_TICKS_ALL)
if ticks is not None:
    df_t = pd.DataFrame(ticks)
    print('Ultimo tick bid: ' + str(round(float(df_t['bid'].iloc[-1]),2)))
    print('Ultimo tick ask: ' + str(round(float(df_t['ask'].iloc[-1]),2)))
    print('Max bid 100 ticks: ' + str(round(float(df_t['bid'].max()),2)))
    print('Min bid 100 ticks: ' + str(round(float(df_t['bid'].min()),2)))

mt5.shutdown()
