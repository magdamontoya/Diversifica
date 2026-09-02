
import MetaTrader5 as mt5
import pandas as pd
from datetime import datetime
import os

mt5.initialize("C:/Program Files/Doo Technology MetaTrader 5/terminal64.exe")

SIMBOLOS = [
    "BTCUST","ETHUST","SOLUST","XRPUST","ADAUST","DOGEUST","BCHUST","TRXUST",
    "XAUUSD","XAGUSD","XTIUSD","XBRUSD",
    "EURUSD","GBPUSD","USDJPY","USDCHF","USDCAD","AUDUSD","NZDUSD",
    "NAS100","SP500","US30","UK100","GER40"
]

os.makedirs("C:/diversifica/datos", exist_ok=True)

for simbolo in SIMBOLOS:
    mt5.symbol_select(simbolo, True)
    rates = mt5.copy_rates_from_pos(simbolo, mt5.TIMEFRAME_M15, 0, 5000)
    if rates is not None and len(rates) > 0:
        df = pd.DataFrame(rates)
        df["time"] = pd.to_datetime(df["time"], unit="s")
        df.to_csv(f"C:/diversifica/datos/{simbolo}.csv", index=False)
        print(f"OK {simbolo}: {len(df)} velas")
    else:
        print(f"Sin datos: {simbolo}")

mt5.shutdown()
print("Exportacion completa")

