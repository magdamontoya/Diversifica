import MetaTrader5 as mt5
import pandas as pd
mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')
mt5.symbol_select('TXN.US.cfd', True)
rates = mt5.copy_rates_from_pos('TXN.US.cfd', mt5.TIMEFRAME_M5, 0, 60)
df = pd.DataFrame(rates)
n=3; r=[]; s=[]
for i in range(n,len(df)-n):
    h=float(df.iloc[i]['high']); l=float(df.iloc[i]['low'])
    if all(h>=float(df.iloc[i+j]['high']) for j in range(-n,n+1) if j!=0): r.append(round(h,2))
    if all(l<=float(df.iloc[i+j]['low']) for j in range(-n,n+1) if j!=0): s.append(round(l,2))
tick=mt5.symbol_info_tick('TXN.US.cfd')
info=mt5.symbol_info('TXN.US.cfd')
print('Precio:', float(df.iloc[-1]['close']))
print('Ask:', tick.ask, '| Bid:', tick.bid)
print('Min lote:', info.volume_min)
print('Resistencias:', sorted(set(r))[-3:])
print('Soportes:', sorted(set(s))[:3])
mt5.shutdown()
