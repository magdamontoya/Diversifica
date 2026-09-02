import MetaTrader5 as mt5
import pandas as pd
import time
from datetime import datetime

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')

def get_rsi(rates, periodo=14):
    df = pd.DataFrame(rates)
    delta = df['close'].diff()
    gain = delta.where(delta>0,0.0).rolling(periodo).mean()
    loss = (-delta.where(delta<0,0.0)).rolling(periodo).mean()
    rsi = 100-(100/(1+gain/loss.replace(0,1e-10)))
    return round(float(rsi.iloc[-1]),1)

def get_tend_15m(sim):
    rates = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_M15, 0, 30)
    if rates is None: return 'NEUTRO'
    df = pd.DataFrame(rates)
    df['SMA5']  = df['close'].rolling(5).mean()
    df['SMA10'] = df['close'].rolling(10).mean()
    df = df.dropna()
    r = df.iloc[-1]
    c=float(r['close']); s5=float(r['SMA5']); s10=float(r['SMA10'])
    if c>s5 and c>s10: return 'BUY'
    if c<s5 and c<s10: return 'SELL'
    return 'NEUTRO'

def get_velas_m1(sim):
    rates = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_M1, 0, 5)
    if rates is None: return []
    df = pd.DataFrame(rates)
    return ['↑' if df.iloc[i]['close']>df.iloc[i]['open'] else '↓' for i in range(len(df))]

print('Monitoreando XAUUSD y NAS100 — Ctrl+C para detener\n')

while True:
    try:
        hora = datetime.now().strftime('%H:%M:%S')
        linea = hora + ' | '

        for sim in ['XAUUSD', 'NAS100']:
            mt5.symbol_select(sim, True)
            tick  = mt5.symbol_info_tick(sim)
            precio = float(tick.bid)
            rates_m1 = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_M1, 0, 20)
            rsi = get_rsi(rates_m1) if rates_m1 is not None else 50
            tend = get_tend_15m(sim)
            velas = get_velas_m1(sim)
            linea += (sim + ':' + str(round(precio,2)) +
                     ' 15m:' + tend +
                     ' RSI:' + str(rsi) +
                     ' ' + ''.join(velas) + ' | ')

        print(linea, end='\r')
        time.sleep(3)

    except KeyboardInterrupt:
        print('\nDetenido')
        break

mt5.shutdown()
