# -*- coding: utf-8 -*-
# ================================================================
# EXPORTAR TICKS — para el backtest de microestructura
#
# Saca los ticks reales (bid y ask, uno a uno) de los seis instrumentos
# y los deja comprimidos para subir a Google Drive.
#
# Uso:  python C:\diversifica\investigacion\exportar_ticks.py
#       python C:\diversifica\investigacion\exportar_ticks.py 30
#
# Ojo: los ticks ocupan MUCHO. 14 dias de los 6 instrumentos pueden ser
# 300-600 MB sin comprimir. Se guardan en parquet, que comprime bien.
# ================================================================

import os, sys, json, zipfile
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import pytz
import MetaTrader5 as mt5

SIMBOLOS = ['XAUUSD', 'NAS100', 'US30', 'SpotBrent', 'BTCUSD', 'ETHUSD']
DIAS = int(sys.argv[1]) if len(sys.argv) > 1 else 14
SALIDA = 'C:/diversifica/datos_ticks'
ZIP = 'C:/diversifica/datos_ticks.zip'
TERMINAL = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'


def exportar(sim, desde, hasta):
    """Trae los ticks por trozos de un dia para no reventar la memoria."""
    partes = []
    dia = desde
    while dia < hasta:
        fin = min(dia + timedelta(days=1), hasta)
        t = mt5.copy_ticks_range(sim, dia.replace(tzinfo=pytz.UTC), fin.replace(tzinfo=pytz.UTC), mt5.COPY_TICKS_ALL)
        if t is not None and len(t):
            d = pd.DataFrame(t)[['time_msc', 'bid', 'ask']]
            d = d[(d['bid'] > 0) & (d['ask'] > 0)]
            partes.append(d)
        dia = fin
    if not partes:
        return None
    d = pd.concat(partes, ignore_index=True).drop_duplicates('time_msc').sort_values('time_msc')
    d['bid'] = d['bid'].astype('float32'); d['ask'] = d['ask'].astype('float32')
    d['time_msc'] = d['time_msc'].astype('int64')
    return d


if __name__ == '__main__':
    if not mt5.initialize(TERMINAL):
        print('No se pudo conectar a MT5:', mt5.last_error()); sys.exit(1)
    os.makedirs(SALIDA, exist_ok=True)
    hasta = datetime.now()
    desde = hasta - timedelta(days=DIAS)
    print('=' * 84)
    print('EXPORTANDO TICKS de los ultimos ' + str(DIAS) + ' dias')
    print('=' * 84)
    meta = {}
    for s in SIMBOLOS:
        mt5.symbol_select(s, True)
        print('  ' + s.ljust(10), end=' ', flush=True)
        d = exportar(s, desde, hasta)
        if d is None or len(d) == 0:
            print('sin datos'); continue
        ruta = os.path.join(SALIDA, s + '_ticks.parquet')
        try:
            d.to_parquet(ruta, index=False, compression='snappy')
        except Exception:
            ruta = os.path.join(SALIDA, s + '_ticks.csv.gz')
            d.to_csv(ruta, index=False, compression='gzip')
        i = mt5.symbol_info(s)
        meta[s] = dict(point=i.point, digits=i.digits, tick_value=i.trade_tick_value,
                       tick_size=i.trade_tick_size, contract=i.trade_contract_size,
                       ticks=len(d), desde=int(d['time_msc'].iloc[0]), hasta=int(d['time_msc'].iloc[-1]))
        print(str(len(d)).rjust(10) + ' ticks | ' + str(round(os.path.getsize(ruta) / 1e6, 1)) + ' MB')
    json.dump(meta, open(os.path.join(SALIDA, 'meta_ticks.json'), 'w'))
    with zipfile.ZipFile(ZIP, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in os.listdir(SALIDA):
            z.write(os.path.join(SALIDA, f), f)
    print('\nListo: ' + ZIP + '  (' + str(round(os.path.getsize(ZIP) / 1e6, 1)) + ' MB)')
    print('Subelo a la raiz de tu Google Drive para correr el backtest de microestructura.')
    mt5.shutdown()
