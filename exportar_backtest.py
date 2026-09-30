# -*- coding: utf-8 -*-
# ================================================================
# EXPORTAR DATOS PARA EL BACKTEST DEL MONITOR
#
# Descarga 12 meses de velas M5, M15, H1 y D1 de los 6 instrumentos
# (con volumen de ticks y spread real) y los empaqueta en
#     C:\diversifica\datos_backtest.zip
# para subirlo a Google Drive.
#
# Uso:  python C:\diversifica\exportar_backtest.py
#       (con MetaTrader 5 abierto)
# ================================================================

import os, json, shutil
from datetime import datetime, timedelta, timezone
import MetaTrader5 as mt5
import pandas as pd

MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'
SIMBOLOS = ['XAUUSD', 'US30', 'NAS100', 'SpotBrent', 'BTCUSD', 'ETHUSD']
MESES = 12
# dias extra antes del inicio para calentar los indicadores
TFS = {'M5': (mt5.TIMEFRAME_M5, 2), 'M15': (mt5.TIMEFRAME_M15, 10),
       'H1': (mt5.TIMEFRAME_H1, 20), 'D1': (mt5.TIMEFRAME_D1, 60)}
OUT = 'C:/diversifica/datos_backtest'

if not mt5.initialize(MT5_PATH):
    print('No se pudo conectar a MT5'); raise SystemExit

os.makedirs(OUT, exist_ok=True)
hasta = datetime.now(timezone.utc)
desde = hasta - timedelta(days=MESES * 30)
meta = {}
faltan = False

print('=' * 72)
print('EXPORTANDO ' + str(MESES) + ' MESES  ->  ' + OUT)
print('=' * 72)

for s in SIMBOLOS:
    if not mt5.symbol_select(s, True):
        print(s + ': no disponible'); continue
    i = mt5.symbol_info(s)
    meta[s] = {'point': i.point, 'digits': i.digits, 'tick_value': i.trade_tick_value,
               'tick_size': i.trade_tick_size, 'vol_min': i.volume_min, 'vol_step': i.volume_step}
    for nombre, (tf, extra) in TFS.items():
        ini = desde - timedelta(days=extra)
        partes = []
        t = ini
        while t < hasta:
            fin = min(t + timedelta(days=20), hasta)
            r = mt5.copy_rates_range(s, tf, t, fin)
            if r is not None and len(r):
                partes.append(pd.DataFrame(r))
            t = fin
        if not partes:
            print('  ' + s.ljust(10) + nombre.ljust(4) + ' SIN DATOS'); faltan = True; continue
        d = pd.concat(partes).drop_duplicates('time').sort_values('time')
        d[['time', 'open', 'high', 'low', 'close', 'tick_volume', 'spread']].to_csv(
            os.path.join(OUT, s + '_' + nombre + '.csv'), index=False)
        primero = pd.to_datetime(d['time'].iloc[0], unit='s')
        ultimo = pd.to_datetime(d['time'].iloc[-1], unit='s')
        aviso = ''
        if primero > (ini + timedelta(days=10)).replace(tzinfo=None):
            aviso = '   <<< FALTA HISTORIA'; faltan = True
        print('  ' + s.ljust(10) + nombre.ljust(4) + str(len(d)).rjust(8) + ' velas   ' +
              str(primero.date()) + ' a ' + str(ultimo.date()) + aviso)

json.dump(meta, open(os.path.join(OUT, 'meta.json'), 'w'), indent=1)
zip_path = shutil.make_archive('C:/diversifica/datos_backtest', 'zip', OUT)
mt5.shutdown()

print('')
print('Listo: ' + zip_path)
if faltan:
    print('')
    print('AVISO: algun instrumento no tiene los 12 meses completos.')
    print('  1. En MT5: Herramientas > Opciones > Graficos > Max. barras en grafico = Ilimitado')
    print('  2. Reinicia MT5, abre un grafico M5 de ese instrumento y vuelve a correr este script')
