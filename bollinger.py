import MetaTrader5 as mt5
import pandas as pd

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')

for sim in ['XAUUSD', 'GER40', 'NAS100']:
    mt5.symbol_select(sim, True)
    rates = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_M5, 0, 60)
    df = pd.DataFrame(rates)
    
    # Bollinger Bands 20 periodos, 2 desviaciones
    df['SMA20'] = df['close'].rolling(20).mean()
    df['STD']   = df['close'].rolling(20).std()
    df['BB_UP'] = df['SMA20'] + (df['STD'] * 2)
    df['BB_DN'] = df['SMA20'] - (df['STD'] * 2)
    df['BB_W']  = (df['BB_UP'] - df['BB_DN']) / df['SMA20'] * 100  # ancho %
    
    r = df.iloc[-1]
    precio  = float(r['close'])
    bb_up   = round(float(r['BB_UP']), 2)
    bb_mid  = round(float(r['SMA20']), 2)
    bb_dn   = round(float(r['BB_DN']), 2)
    bb_w    = round(float(r['BB_W']), 3)
    
    # Posicion del precio en las bandas
    pct_b = round((precio - float(r['BB_DN'])) / (float(r['BB_UP']) - float(r['BB_DN'])) * 100, 1)
    
    if pct_b > 80:   zona = 'BANDA SUPERIOR — sobrecomprado ⚠️'
    elif pct_b < 20: zona = 'BANDA INFERIOR — sobrevendido ⚡'
    else:            zona = 'ZONA MEDIA — neutral'
    
    print(sim + ' @ ' + str(round(precio,2)))
    print('  BB Superior: ' + str(bb_up))
    print('  BB Media:    ' + str(bb_mid))
    print('  BB Inferior: ' + str(bb_dn))
    print('  Ancho BB:    ' + str(bb_w) + '%')
    print('  %B:          ' + str(pct_b) + '% — ' + zona)
    print()

mt5.shutdown()
