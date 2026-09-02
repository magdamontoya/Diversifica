import MetaTrader5 as mt5
import pandas as pd
import yfinance as yf

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')

print('=' * 60)
print('CONTEXTO MACRO COMPLETO')
print('=' * 60)

# VIX
try:
    vix = yf.download('^VIX', period='2d', interval='1h', progress=False, auto_adjust=True)
    if isinstance(vix.columns, pd.MultiIndex):
        vix.columns = vix.columns.get_level_values(0)
    vix_actual = round(float(vix['Close'].iloc[-1]),2)
    vix_ayer   = round(float(vix['Close'].iloc[-8]),2)
    print('VIX actual: ' + str(vix_actual) + ' | Ayer: ' + str(vix_ayer) + ' | ' + ('SUBE ⚠️' if vix_actual > vix_ayer else 'BAJA ✅'))
except: print('VIX: error')

# DXY Dollar
try:
    dxy = yf.download('DX-Y.NYB', period='2d', interval='1h', progress=False, auto_adjust=True)
    if isinstance(dxy.columns, pd.MultiIndex):
        dxy.columns = dxy.columns.get_level_values(0)
    dxy_actual = round(float(dxy['Close'].iloc[-1]),3)
    dxy_ayer   = round(float(dxy['Close'].iloc[-8]),3)
    cambio_dxy = round((dxy_actual-dxy_ayer)/dxy_ayer*100,2)
    print('DXY Dollar: ' + str(dxy_actual) + ' | Cambio: ' + str(cambio_dxy) + '% | ' + ('SUBE = mercados BAJAN' if cambio_dxy > 0 else 'BAJA = mercados SUBEN'))
except: print('DXY: error')

# Instrumentos clave
for sim, nombre in [
    ('XAUUSD', 'Oro'),
    ('NAS100', 'NAS100'),
    ('GER40',  'GER40'),
    ('SpotBrent', 'Brent'),
]:
    mt5.symbol_select(sim, True)
    rates = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_H1, 0, 25)
    if rates is None: continue
    df = pd.DataFrame(rates)
    precio = float(df.iloc[-1]['close'])
    precio_ayer = float(df.iloc[-9]['close'])
    cambio = round((precio-precio_ayer)/precio_ayer*100,2)
    vol_actual = float(df.iloc[-1]['tick_volume'])
    vol_promedio = float(df['tick_volume'].iloc[-24:].mean())
    vol_ratio = round(vol_actual/vol_promedio,2)
    tend = 'SUBE' if cambio > 0 else 'BAJA'
    vol_str = 'ALTO ⚡' if vol_ratio > 1.5 else 'NORMAL' if vol_ratio > 0.7 else 'BAJO'
    print(nombre + ': ' + str(round(precio,2)) + ' | ' + tend + ' ' + str(cambio) + '% | Volumen: ' + str(vol_ratio) + 'x ' + vol_str)

mt5.shutdown()
print('=' * 60)
