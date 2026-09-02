import MetaTrader5 as mt5
import pandas as pd

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')

for sim in ['SpotBrent', 'SpotCrude', 'NatGas']:
    mt5.symbol_select(sim, True)
    rates_m5 = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_M5, 0, 60)
    rates_d1 = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_D1, 0, 15)
    
    df = pd.DataFrame(rates_m5)
    n = 3
    resistencias = []
    soportes = []
    for i in range(n, len(df)-n):
        h = float(df.iloc[i]['high']); l = float(df.iloc[i]['low'])
        if all(h >= float(df.iloc[i+j]['high']) for j in range(-n,n+1) if j!=0):
            resistencias.append(round(h,3))
        if all(l <= float(df.iloc[i+j]['low']) for j in range(-n,n+1) if j!=0):
            soportes.append(round(l,3))
    
    df_d1 = pd.DataFrame(rates_d1)
    df_d1['SMA5']  = df_d1['close'].rolling(5).mean()
    df_d1['SMA10'] = df_d1['close'].rolling(10).mean()
    d1 = df_d1.iloc[-1]
    close_d1 = float(d1['close'])
    if close_d1 > float(d1['SMA5']) and close_d1 > float(d1['SMA10']): tend = 'BUY'
    elif close_d1 < float(d1['SMA5']) and close_d1 < float(d1['SMA10']): tend = 'SELL'
    else: tend = 'NEUTRO'
    
    precio = float(df.iloc[-1]['close'])
    cambio_1h = (precio - float(df.iloc[-12]['close'])) / float(df.iloc[-12]['close']) * 100
    
    print(sim + ' | Precio:' + str(precio) + ' | D1:' + tend + ' | Cambio1h:' + str(round(cambio_1h,2)) + '%')
    print('  Resistencias: ' + str(sorted(set(resistencias))[-4:]))
    print('  Soportes:     ' + str(sorted(set(soportes))[:4]))
    print()

mt5.shutdown()
