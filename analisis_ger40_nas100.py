import MetaTrader5 as mt5
import pandas as pd
import yfinance as yf

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')

for sim, entrada in [('GER40', 26235.34), ('NAS100', 29566.73)]:
    print('ANALISIS ' + sim)
    print('=' * 50)
    mt5.symbol_select(sim, True)
    rates_h1 = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_H1, 0, 50)
    rates_m5 = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_M5, 0, 30)
    rates_d1 = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_D1, 0, 10)
    df_h1 = pd.DataFrame(rates_h1)
    df_m5 = pd.DataFrame(rates_m5)
    df_d1 = pd.DataFrame(rates_d1)
    delta = df_h1['close'].diff()
    gain = delta.where(delta>0,0.0).rolling(14).mean()
    loss = (-delta.where(delta<0,0.0)).rolling(14).mean()
    df_h1['RSI'] = 100-(100/(1+gain/loss.replace(0,1e-10)))
    rsi_h1 = round(float(df_h1['RSI'].iloc[-1]),1)
    delta_m5 = df_m5['close'].diff()
    gain_m5 = delta_m5.where(delta_m5>0,0.0).rolling(14).mean()
    loss_m5 = (-delta_m5.where(delta_m5<0,0.0)).rolling(14).mean()
    df_m5['RSI'] = 100-(100/(1+gain_m5/loss_m5.replace(0,1e-10)))
    rsi_m5 = round(float(df_m5['RSI'].iloc[-1]),1)
    df_d1['SMA5']  = df_d1['close'].rolling(5).mean()
    df_d1['SMA10'] = df_d1['close'].rolling(10).mean()
    d1 = df_d1.dropna().iloc[-1]
    tend_d1 = 'BUY' if float(d1['close'])>float(d1['SMA5']) and float(d1['close'])>float(d1['SMA10']) else 'SELL' if float(d1['close'])<float(d1['SMA5']) and float(d1['close'])<float(d1['SMA10']) else 'NEUTRO'
    velas_m5 = ['SUBE' if df_m5.iloc[i]['close']>df_m5.iloc[i]['open'] else 'BAJA' for i in range(-5,0)]
    precio = float(df_h1.iloc[-1]['close'])
    cambio_1h = round((precio-float(df_h1.iloc[-2]['close']))/float(df_h1.iloc[-2]['close'])*100,3)
    cambio_4h = round((precio-float(df_h1.iloc[-5]['close']))/float(df_h1.iloc[-5]['close'])*100,3)
    diff_entrada = round(precio - entrada, 2)
    print('Precio actual: ' + str(round(precio,2)) + ' | vs entrada: ' + str(diff_entrada))
    print('Cambio 1h: ' + str(cambio_1h) + '%')
    print('Cambio 4h: ' + str(cambio_4h) + '%')
    print('RSI H1: ' + str(rsi_h1) + ' | RSI M5: ' + str(rsi_m5))
    print('D1: ' + tend_d1)
    print('Velas M5: ' + ' → '.join(velas_m5))
    señales_bull = 0; señales_bear = 0
    if tend_d1 == 'BUY': señales_bull += 1
    if rsi_h1 > 50: señales_bull += 1
    else: señales_bear += 1
    if cambio_1h > 0: señales_bull += 1
    else: señales_bear += 1
    if velas_m5[-1] == 'SUBE' and velas_m5[-2] == 'SUBE': señales_bull += 1
    else: señales_bear += 1
    if señales_bull > señales_bear:
        print('CONCLUSION: BULLISH ' + str(señales_bull) + '/' + str(señales_bull+señales_bear) + ' — PROMEDIAR ✅')
    elif señales_bear > señales_bull:
        print('CONCLUSION: BEARISH ' + str(señales_bear) + '/' + str(señales_bull+señales_bear) + ' — NO PROMEDIAR ❌')
    else:
        print('CONCLUSION: NEUTRAL — esperar')
    print()

mt5.shutdown()
