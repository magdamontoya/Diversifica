# -*- coding: utf-8 -*-
# ================================================================
# EXPORTAR DATOS DE 1 MINUTO PARA PROBAR TU SETUP
#
# 6 meses de velas M1, M5, H1 y D1 de los 5 instrumentos, con spread
# real, valor por punto, lote minimo y margen por lote (para simular
# la regla del margen >= 1000%). Crea C:\diversifica\datos_m1.zip
#
# ANTES: MT5 > Herramientas > Opciones > Graficos >
#        "Max. barras en grafico" = Ilimitado, y reinicia MT5.
#        (6 meses de M1 son unas 180.000 velas por instrumento)
#
# Uso:  python C:\diversifica\exportar_m1_backtest.py
# ================================================================

import os, json, shutil
from datetime import datetime, timedelta, timezone
import MetaTrader5 as mt5
import pandas as pd

MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'
SIMBOLOS = ['XAUUSD', 'US30', 'NAS100', 'SpotBrent', 'BTCUSD']
MESES = 6
# (timeframe, dias extra para calentar indicadores, tamano del bloque en dias)
TFS = {'M1': (mt5.TIMEFRAME_M1, 1, 5), 'M5': (mt5.TIMEFRAME_M5, 2, 15),
       'H1': (mt5.TIMEFRAME_H1, 20, 30), 'D1': (mt5.TIMEFRAME_D1, 60, 60)}
OUT = 'C:/diversifica/datos_m1'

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
    i = mt5.symbol_info(s); t = mt5.symbol_info_tick(s)
    meta[s] = {'point': i.point, 'digits': i.digits,
               'vp': i.trade_tick_value / i.trade_tick_size if i.trade_tick_size else 1.0,
               'vol_min': i.volume_min, 'vol_step': i.volume_step,
               'margen_lote': mt5.order_calc_margin(mt5.ORDER_TYPE_BUY, s, 1.0, t.ask) or 0.0,
               'precio_ref': t.ask}
    for nombre, (tf, extra, bloque) in TFS.items():
        ini = desde - timedelta(days=extra)
        partes = []
        cur = ini
        while cur < hasta:
            fin = min(cur + timedelta(days=bloque), hasta)
            r = mt5.copy_rates_range(s, tf, cur, fin)
            if r is not None and len(r):
                partes.append(pd.DataFrame(r))
            cur = fin
        if not partes:
            print('  ' + s.ljust(10) + nombre.ljust(4) + ' SIN DATOS'); faltan = True; continue
        d = pd.concat(partes).drop_duplicates('time').sort_values('time')
        d[['time', 'open', 'high', 'low', 'close', 'tick_volume', 'spread']].to_csv(
            os.path.join(OUT, s + '_' + nombre + '.csv'), index=False)
        primero = pd.to_datetime(d['time'].iloc[0], unit='s')
        ultimo = pd.to_datetime(d['time'].iloc[-1], unit='s')
        aviso = ''
        if primero > (ini + timedelta(days=5)).replace(tzinfo=None):
            aviso = '   <<< FALTA HISTORIA'; faltan = True
        print('  ' + s.ljust(10) + nombre.ljust(4) + str(len(d)).rjust(8) + ' velas   ' +
              str(primero.date()) + ' a ' + str(ultimo.date()) + aviso)

json.dump(meta, open(os.path.join(OUT, 'meta.json'), 'w'), indent=1)
zip_path = shutil.make_archive('C:/diversifica/datos_m1', 'zip', OUT)
mt5.shutdown()

print('')
print('Listo: ' + zip_path)
if faltan:
    print('')
    print('AVISO: algun instrumento no tiene los 6 meses completos.')
    print('  1. MT5: Herramientas > Opciones > Graficos > Max. barras en grafico = Ilimitado')
    print('  2. Reinicia MT5, abre un grafico M1 de ese instrumento, retrocede con la rueda del raton')
    print('     hasta el inicio para forzar la descarga, y vuelve a correr este script')