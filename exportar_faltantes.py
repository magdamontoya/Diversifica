
import MetaTrader5 as mt5
import pandas as pd
import os

mt5.initialize("C:/Program Files/Doo Technology MetaTrader 5/terminal64.exe")

SIMBOLOS = ["AUS200", "EU50", "FRA40", "HK50"]

for simbolo in SIMBOLOS:
    mt5.symbol_select(simbolo, True)
    rates = mt5.copy_rates_from_pos(simbolo, mt5.TIMEFRAME_H1, 0, 17520)
    if rates is not None and len(rates) > 0:
        df = pd.DataFrame(rates)
        df["time"] = pd.to_datetime(df["time"], unit="s")
        df.to_csv(f"C:/diversifica/datos2/{simbolo}.csv", index=False)
        print(f"OK {simbolo}: {len(df)} velas")
    else:
        print(f"Sin datos: {simbolo}")

mt5.shutdown()
print("Completado")

