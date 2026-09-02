import MetaTrader5 as mt5
import pandas as pd
import os

MT5_PATH = "C:/Program Files/Doo Technology MetaTrader 5/terminal64.exe"
mt5.initialize(MT5_PATH)

SIMBOLOS = ["XAUUSD", "GER40", "USDCHF", "GBPUSD", "BTCUST", "ETHUST",
            "EURUSD", "USDCAD", "SP500", "NAS100"]

os.makedirs("C:/diversifica/datos_5y", exist_ok=True)

for sim in SIMBOLOS:
    mt5.symbol_select(sim, True)
    rates = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_H1, 0, 43800)
    if rates is None or len(rates) == 0:
        print(f"  {sim}: sin datos")
        continue
    df = pd.DataFrame(rates)
    df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
    df.to_csv(f"C:/diversifica/datos_5y/{sim}.csv", index=False)
    print(f"  {sim}: {len(df)} velas | {df['time'].iloc[0].date()} a {df['time'].iloc[-1].date()}")

mt5.shutdown()
print("Listo")
