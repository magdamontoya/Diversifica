# -*- coding: utf-8 -*-
import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime
import pytz

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')
UK_TZ = pytz.timezone('Europe/London')

print('=' * 65)
print('NAS100 D1  TENDENCIA Y CORRELACIONES')
print(datetime.now(UK_TZ).strftime('%Y-%m-%d %H:%M:%S UK'))
print('=' * 65)

# NAS100 D1 analisis completo
mt5.symbol_select('NAS100', True)
rates_d1 = mt5.copy_rates_from_pos('NAS100', mt5.TIMEFRAME_D1, 0, 50)
df = pd.DataFrame(rates_d1)
df['time'] = pd.to_datetime(df['time'], unit='s')

# Indicadores D1
c = df['close']
df['SMA5']  = c.rolling(5).mean()
df['SMA10'] = c.rolling(10).mean()
df['SMA20'] = c.rolling(20).mean()
df['SMA50'] = c.rolling(50).mean()
delta = c.diff()
gain = delta.where(delta>0,0.0).rolling(14).mean()
loss = (-delta.where(delta<0,0.0)).rolling(14).mean()
df['RSI'] = 100-(100/(1+gain/loss.replace(0,1e-10)))
tr = pd.concat([df['high']-df['low'],
                (df['high']-c.shift()).abs(),
                (df['low']-c.shift()).abs()],axis=1).max(axis=1)
df['ATR'] = tr.rolling(14).mean()
df = df.dropna()

r = df.iloc[-1]
precio = float(r['close'])
sma5   = float(r['SMA5'])
sma10  = float(r['SMA10'])
sma20  = float(r['SMA20'])
sma50  = float(r['SMA50'])
rsi    = round(float(r['RSI']),1)
atr    = round(float(r['ATR']),2)

# Tendencia
if precio > sma5 and precio > sma10 and precio > sma20: tend = 'ALCISTA FUERTE'
elif precio > sma5 and precio > sma10: tend = 'ALCISTA'
elif precio < sma5 and precio < sma10 and precio < sma20: tend = 'BAJISTA FUERTE'
elif precio < sma5 and precio < sma10: tend = 'BAJISTA'
else: tend = 'LATERAL'

# Ultimas 5 velas D1
velas_d1 = ['S' if df.iloc[i]['close']>df.iloc[i]['open'] else 'B' for i in range(len(df)-5, len(df))]

# Cambios
cambio_1d = round((precio-float(df.iloc[-2]['close']))/float(df.iloc[-2]['close'])*100,2)
cambio_5d = round((precio-float(df.iloc[-6]['close']))/float(df.iloc[-6]['close'])*100,2)
cambio_20d = round((precio-float(df.iloc[-21]['close']))/float(df.iloc[-21]['close'])*100,2)

print()
print('NAS100 D1:')
print('  Precio:    ' + str(round(precio,2)))
print('  Tendencia: ' + tend)
print('  RSI D1:    ' + str(rsi))
print('  ATR D1:    ' + str(atr))
print('  SMA5:      ' + str(round(sma5,2)))
print('  SMA10:     ' + str(round(sma10,2)))
print('  SMA20:     ' + str(round(sma20,2)))
print('  SMA50:     ' + str(round(sma50,2)))
print('  Velas D1:  ' + ' '.join(velas_d1))
print('  Cambio 1d: ' + str(cambio_1d) + '%')
print('  Cambio 5d: ' + str(cambio_5d) + '%')
print('  Cambio 20d:' + str(cambio_20d) + '%')

# CORRELACIONES D1
print()
print('=' * 65)
print('CORRELACIONES D1 (ultimos 30 dias)')
print('=' * 65)

CORRELACIONES = {
    'XAUUSD':    'Oro',
    'GER40':     'DAX',
    'US500':     'S&P 500',
    'US30':      'Dow Jones',
    'SpotBrent':    'Brent',
    'EURUSD':    'EUR/USD',
    'USDJPY':    'USD/JPY',
    'BTCUSD':'Bitcoin',
}

nas_ret = df['close'].pct_change().dropna().tail(30)

for sim, nombre in CORRELACIONES.items():
    try:
        mt5.symbol_select(sim, True)
        r2 = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_D1, 0, 35)
        if r2 is None: continue
        df2 = pd.DataFrame(r2)
        ret2 = df2['close'].pct_change().dropna().tail(30)
        min_len = min(len(nas_ret), len(ret2))
        corr = round(float(np.corrcoef(nas_ret.values[-min_len:], ret2.values[-min_len:])[0,1]),3)
        
        # Cambio hoy
        cambio_hoy = round((float(df2.iloc[-1]['close'])-float(df2.iloc[-2]['close']))/float(df2.iloc[-2]['close'])*100,2)
        
        if corr > 0.7:    tipo = 'POSITIVA FUERTE ?'
        elif corr > 0.4:  tipo = 'POSITIVA moderada'
        elif corr < -0.7: tipo = 'NEGATIVA FUERTE ?'
        elif corr < -0.4: tipo = 'NEGATIVA moderada'
        else:             tipo = 'BAJA correlacion'
        
        print('  ' + nombre + ' (' + sim + '): ' + str(corr) + '  ' + tipo + ' | Hoy:' + str(cambio_hoy) + '%')
    except:
        continue

# SEÑAL FINAL
print()
print('=' * 65)
print('SEÑAL D1 PARA SELL:')
print('=' * 65)
if tend in ['BAJISTA', 'BAJISTA FUERTE']:
    print('  D1 confirma SELL ?')
elif tend in ['ALCISTA FUERTE']:
    print('  D1 en tendencia ALCISTA  SELL contra tendencia ??')
else:
    print('  D1 LATERAL  señal mixta')
print('  RSI D1: ' + str(rsi) + '  ' + ('sobrecomprado, posible correccion' if rsi>70 else 'neutral' if rsi>40 else 'sobrevendido'))
print('  Soporte D1: SMA5 ' + str(round(sma5,2)) + ' | SMA10 ' + str(round(sma10,2)))

mt5.shutdown()
print()
print('=' * 65)
