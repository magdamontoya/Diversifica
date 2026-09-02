import MetaTrader5 as mt5
import pandas as pd

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')

for sim in ['NAS100', 'UK100', 'GOOG.US.cfd']:
    mt5.symbol_select(sim, True)
    rates = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_M5, 0, 60)
    df = pd.DataFrame(rates)
    n=3; r=[]; s=[]
    for i in range(n,len(df)-n):
        h=float(df.iloc[i]['high']); l=float(df.iloc[i]['low'])
        if all(h>=float(df.iloc[i+j]['high']) for j in range(-n,n+1) if j!=0): r.append(round(h,2))
        if all(l<=float(df.iloc[i+j]['low']) for j in range(-n,n+1) if j!=0): s.append(round(l,2))
    tick = mt5.symbol_info_tick(sim)
    info = mt5.symbol_info(sim)
    precio = float(df.iloc[-1]['close'])
    cambio = round((precio-float(df.iloc[0]['open']))/float(df.iloc[0]['open'])*100,2)
    print(sim + ' @ ' + str(round(precio,2)) + ' | Cambio5h:' + str(cambio) + '%')
    print('  Ask:' + str(tick.ask) + ' | Min lote:' + str(info.volume_min))
    print('  Resistencias: ' + str(sorted(set(r))[-3:]))
    print('  Soportes:     ' + str(sorted(set(s))[:3]))
    print()

mt5.shutdown()
