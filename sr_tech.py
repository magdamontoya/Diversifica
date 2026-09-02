import MetaTrader5 as mt5
import pandas as pd

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')

for sim in ['INTC.US.cfd', 'AMD.US.cfd', 'CSCO.US.cfd']:
    mt5.symbol_select(sim, True)
    rates = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_M5, 0, 60)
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
    
    print(sim + ' | Precio:' + str(precio) + ' | Cambio5h:' + str(round(cambio,2)) + '%')
    print('  Resistencias: ' + str(sorted(set(resistencias))[-3:]))
    print('  Soportes:     ' + str(sorted(set(soportes))[:3]))
    print()

mt5.shutdown()
