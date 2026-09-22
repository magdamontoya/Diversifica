# -*- coding: utf-8 -*-
# ================================================================
# EXPORTAR M1 + M5 — para backtest de scalping
#
# MT5 limita a ~50,000 velas por llamada, asi que descarga
# por bloques y concatena.
#
# Uso:
#   python exportar_m1.py           -> 6 meses de M1 y M5
#   python exportar_m1.py 12        -> 12 meses
# ================================================================

import MetaTrader5 as mt5
import pandas as pd
import os
import sys
from datetime import datetime, timedelta
import pytz

MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'
SALIDA   = r'C:\diversifica\datos_m1'
MESES    = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 6

INSTRUMENTOS = ['XAUUSD', 'US30', 'NAS100', 'SpotBrent', 'BTCUSD']

if not mt5.initialize(MT5_PATH):
    print('Error MT5: ' + str(mt5.last_error()))
    raise SystemExit

if not os.path.isdir(SALIDA):
    os.makedirs(SALIDA)

UTC   = pytz.UTC
hasta = datetime.now(UTC)
desde = hasta - timedelta(days=MESES * 31)

print('=' * 72)
print('EXPORTANDO M1 + M5 — ' + str(MESES) + ' MESES')
print('Desde: ' + desde.strftime('%d/%m/%Y') + '  Hasta: ' + hasta.strftime('%d/%m/%Y'))
print('=' * 72)


def descargar_bloques(sim, tf, desde, hasta, dias_bloque):
    """Descarga por bloques para esquivar el limite de 50k velas."""
    trozos = []
    ini = desde
    while ini < hasta:
        fin = min(ini + timedelta(days=dias_bloque), hasta)
        r = mt5.copy_rates_range(sim, tf, ini, fin)
        if r is not None and len(r) > 0:
            trozos.append(pd.DataFrame(r))
        ini = fin
    if not trozos:
        return None
    d = pd.concat(trozos, ignore_index=True)
    d = d.drop_duplicates(subset='time').sort_values('time').reset_index(drop=True)
    d['time'] = pd.to_datetime(d['time'], unit='s', utc=True)
    return d


resumen = []

for sim in INSTRUMENTOS:
    if not mt5.symbol_select(sim, True):
        print(sim.ljust(12) + 'NO DISPONIBLE')
        continue

    info = mt5.symbol_info(sim)
    tick = mt5.symbol_info_tick(sim)
    vp = info.trade_tick_value / info.trade_tick_size if info.trade_tick_size else 0
    spread = (tick.ask - tick.bid) * vp if tick else 0

    for nombre, tf, dias in [('M1', mt5.TIMEFRAME_M1, 20),
                             ('M5', mt5.TIMEFRAME_M5, 90)]:
        d = descargar_bloques(sim, tf, desde, hasta, dias)
        if d is None or len(d) == 0:
            print(sim.ljust(12) + nombre + '  sin datos')
            continue

        archivo = os.path.join(SALIDA, sim + '_' + nombre + '.csv')
        d.to_csv(archivo, index=False)
        print(sim.ljust(12) + nombre.ljust(4) + str(len(d)).rjust(9) + ' velas  ' +
              str(d['time'].min().date()) + ' -> ' + str(d['time'].max().date()))

    resumen.append({
        'simbolo': sim,
        'valor_punto': round(vp, 4),
        'spread_usd_1lote': round(spread, 4),
        'spread_pts': round((tick.ask - tick.bid), info.digits) if tick else 0,
        'digits': info.digits,
        'volume_min': info.volume_min,
        'volume_step': info.volume_step,
        'swap_long': info.swap_long,
        'swap_short': info.swap_short,
    })

if resumen:
    esp = pd.DataFrame(resumen)
    esp.to_csv(os.path.join(SALIDA, '_especificaciones.csv'), index=False)
    print('')
    print('ESPECIFICACIONES')
    print('-' * 72)
    print(esp.to_string(index=False))

print('')
print('=' * 72)
print('Archivos en: ' + SALIDA)
print('')
print('SIGUIENTE PASO:')
print('  Compress-Archive -Path ' + SALIDA + ' -DestinationPath C:\\diversifica\\datos_m1.zip -Force')
print('  Subir el ZIP a Google Drive')
print('=' * 72)
mt5.shutdown()