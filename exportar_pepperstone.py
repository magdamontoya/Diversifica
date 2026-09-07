# -*- coding: utf-8 -*-
# ================================================================
# EXPORTAR DATOS PEPPERSTONE — 5 AÑOS
# Descarga H1 y D1 de los instrumentos del bot y los guarda en CSV
# para subirlos a Google Drive y correr el backtest en Colab.
#
# Uso:  python exportar_pepperstone.py
# Salida: C:\diversifica\datos_pepperstone\*.csv
# ================================================================

import MetaTrader5 as mt5
import pandas as pd
import os
from datetime import datetime, timedelta
import pytz

MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'
SALIDA   = r'C:\diversifica\datos_pepperstone'
ANOS     = 5

# instrumentos del bot v15 + extras para escanear
INSTRUMENTOS = ['XAUUSD', 'US30', 'NAS100', 'US500', 'GER40',
                'SpotBrent', 'SpotCrude', 'BTCUSD', 'ETHUSD', 'NatGas']

if not mt5.initialize(MT5_PATH):
    print('Error MT5: ' + str(mt5.last_error()))
    raise SystemExit

if not os.path.isdir(SALIDA):
    os.makedirs(SALIDA)

UTC   = pytz.UTC
hasta = datetime.now(UTC)
desde = hasta - timedelta(days=365*ANOS + 30)

print('=' * 70)
print('EXPORTANDO DATOS PEPPERSTONE — ' + str(ANOS) + ' ANOS')
print('Desde: ' + desde.strftime('%d/%m/%Y') + '  Hasta: ' + hasta.strftime('%d/%m/%Y'))
print('=' * 70)

resumen = []

for sim in INSTRUMENTOS:
    if not mt5.symbol_select(sim, True):
        print(sim.ljust(14) + 'NO DISPONIBLE')
        continue

    info = mt5.symbol_info(sim)
    tick = mt5.symbol_info_tick(sim)
    vp = info.trade_tick_value / info.trade_tick_size if info.trade_tick_size else 0
    spread = (tick.ask - tick.bid) * vp if tick else 0

    for tf_nombre, tf in [('H1', mt5.TIMEFRAME_H1), ('D1', mt5.TIMEFRAME_D1)]:
        rates = mt5.copy_rates_range(sim, tf, desde, hasta)
        if rates is None or len(rates) == 0:
            print(sim.ljust(14) + tf_nombre + '  sin datos')
            continue

        d = pd.DataFrame(rates)
        d['time'] = pd.to_datetime(d['time'], unit='s', utc=True)
        archivo = os.path.join(SALIDA, sim.replace('.', '_') + '_' + tf_nombre + '.csv')
        d.to_csv(archivo, index=False)

        print(sim.ljust(14) + tf_nombre.ljust(4) +
              str(len(d)).rjust(7) + ' velas  ' +
              str(d['time'].min().date()) + ' -> ' + str(d['time'].max().date()))

        if tf_nombre == 'H1':
            resumen.append({
                'simbolo': sim,
                'valor_punto': round(vp, 4),
                'spread_actual': round(spread, 4),
                'swap_long': info.swap_long,
                'swap_short': info.swap_short,
                'volume_min': info.volume_min,
                'digits': info.digits,
                'velas_h1': len(d),
            })

# --- especificaciones para el backtest ---
if resumen:
    esp = pd.DataFrame(resumen)
    esp.to_csv(os.path.join(SALIDA, '_especificaciones.csv'), index=False)
    print('')
    print('ESPECIFICACIONES GUARDADAS')
    print('-' * 70)
    print(esp.to_string(index=False))

print('')
print('=' * 70)
print('Archivos en: ' + SALIDA)
print('')
print('SIGUIENTE PASO:')
print('  1. Comprime la carpeta datos_pepperstone en un ZIP')
print('  2. Subelo a Google Drive')
print('  3. Corre el notebook de Colab')
print('=' * 70)
mt5.shutdown()