import MetaTrader5 as mt5
import pandas as pd

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')
mt5.symbol_select('MAR.US.cfd', True)

rates = mt5.copy_rates_from_pos('MAR.US.cfd', mt5.TIMEFRAME_M5, 0, 60)
df = pd.DataFrame(rates)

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
cambio = (precio - float(df.iloc[0]['open'])) / float(df.iloc[0]['open']) * 100

info = mt5.symbol_info('MAR.US.cfd')
tick = mt5.symbol_info_tick('MAR.US.cfd')

print('Precio actual: ' + str(precio))
print('Cambio 5h: ' + str(round(cambio,2)) + '%')
print('Ask: ' + str(tick.ask))
print('Bid: ' + str(tick.bid))
print('Min lote: ' + str(info.volume_min))
print('Resistencias: ' + str(sorted(set(resistencias))[-3:]))
print('Soportes:     ' + str(sorted(set(soportes))[:3]))

mt5.shutdown()
