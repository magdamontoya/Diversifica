# -*- coding: utf-8 -*-
# ================================================================
# FLUJO MINUTO A MINUTO — compradores vs vendedores
#
# Uso:
#   python flujo.py                  -> NAS100, 30 minutos
#   python flujo.py XAUUSD           -> oro, 30 minutos
#   python flujo.py XBRUSD 60        -> Brent, 60 minutos
#   python flujo.py US30 15          -> Dow, 15 minutos
# ================================================================

import MetaTrader5 as mt5
import pandas as pd
import sys
from datetime import datetime
import pytz

UK = pytz.timezone('Europe/London')
MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'

# ---- argumentos ----
SIM = sys.argv[1].upper() if len(sys.argv) > 1 else 'NAS100'
try:
    MINUTOS = int(sys.argv[2]) if len(sys.argv) > 2 else 30
except:
    MINUTOS = 30
MINUTOS = max(5, min(MINUTOS, 240))

# alias comodos
ALIAS = {
    'ORO': 'XAUUSD', 'GOLD': 'XAUUSD', 'XAU': 'XAUUSD',
    'PLATA': 'XAGUSD', 'SILVER': 'XAGUSD', 'XAG': 'XAGUSD',
    'BRENT': 'SpotBrent', 'XBR': 'SpotBrent',
    'WTI': 'SpotCrude', 'PETROLEO': 'SpotCrude', 'XTI': 'SpotCrude',
    'NASDAQ': 'NAS100', 'NAS': 'NAS100',
    'DOW': 'US30', 'DAX': 'GER40', 'GER': 'GER40',
    'SP': 'US500', 'SPX': 'US500',
    'BTC': 'BTCUSD', 'BITCOIN': 'BTCUSD',
    'ETH': 'ETHUSD', 'ETHEREUM': 'ETHUSD',
    'GAS': 'NatGas',
}
SIM = ALIAS.get(SIM, SIM)

if not mt5.initialize(MT5_PATH):
    print('Error MT5: ' + str(mt5.last_error()))
    raise SystemExit

if not mt5.symbol_select(SIM, True):
    print('Simbolo no encontrado: ' + SIM)
    print('')
    print('Buscando parecidos:')
    base = SIM[:3]
    for s in mt5.symbols_get():
        if base in s.name.upper():
            print('   ' + s.name)
    mt5.shutdown()
    raise SystemExit

r = mt5.copy_rates_from_pos(SIM, mt5.TIMEFRAME_M1, 0, MINUTOS + 5)
if r is None or len(r) == 0:
    print('Sin datos M1 para ' + SIM)
    mt5.shutdown()
    raise SystemExit

d = pd.DataFrame(r)
d['time'] = pd.to_datetime(d['time'], unit='s', utc=True).dt.tz_convert(UK)
rango = (d['high'] - d['low']).replace(0, 0.001)
d['compradores'] = ((d['close'] - d['low']) / rango * d['tick_volume']).astype(int)
d['vendedores']  = ((d['high'] - d['close']) / rango * d['tick_volume']).astype(int)
d['neto'] = d['compradores'] - d['vendedores']

info = mt5.symbol_info(SIM)
dig = info.digits if info else 2
tick = mt5.symbol_info_tick(SIM)

print('=' * 74)
print('FLUJO MINUTO A MINUTO — ' + SIM + '   (' + str(MINUTOS) + ' min)')
print('Precio actual: ' + str(round(tick.bid, dig)) + '   |   ' +
      datetime.now(UK).strftime('%H:%M:%S UK'))
print('=' * 74)
print('')
print('MINUTO   PRECIO        COMPRAS   VENTAS      NETO   DOMINA   BARRA')
print('-' * 74)

sub = d.tail(MINUTOS)
maxn = max(abs(sub['neto'].max()), abs(sub['neto'].min()), 1)

for _, x in sub.iterrows():
    dom = 'COMPRA' if x['neto'] > 0 else ('VENTA ' if x['neto'] < 0 else 'igual ')
    largo = int(abs(x['neto']) / maxn * 18)
    barra = ('+' * largo) if x['neto'] > 0 else ('-' * largo)
    print(x['time'].strftime('%H:%M') + '   ' +
          str(round(x['close'], dig)).ljust(12) +
          str(x['compradores']).rjust(8) +
          str(x['vendedores']).rjust(9) +
          str(x['neto']).rjust(10) + '   ' +
          dom + '   ' + barra)

print('-' * 74)

def bloque(n, etiqueta):
    t = d.tail(n)
    c = int(t['compradores'].sum()); v = int(t['vendedores'].sum())
    nt = c - v
    dom = 'COMPRADORES' if nt > 0 else 'VENDEDORES'
    pct = (c / (c + v) * 100) if (c + v) else 50
    return ('  ' + etiqueta.ljust(16) + 'compras ' + str(c).rjust(7) +
            ' | ventas ' + str(v).rjust(7) + ' | neto ' + str(nt).rjust(8) +
            '  ' + dom + '  (' + str(round(pct, 1)) + '% compra)')

print('RESUMEN')
print(bloque(5,  'ultimos 5 min'))
print(bloque(10, 'ultimos 10 min'))
print(bloque(15, 'ultimos 15 min'))
print(bloque(MINUTOS, 'total ' + str(MINUTOS) + ' min'))

# tendencia del flujo
n5  = int(d.tail(5)['neto'].sum())
n10 = int(d.tail(10)['neto'].sum())
n15 = int(d.tail(15)['neto'].sum())
print('')
if n5 > 0 and n5 > n10 / 2:
    print('  >>> COMPRA ACELERANDO')
elif n5 < 0 and n5 < n10 / 2:
    print('  >>> VENTA ACELERANDO')
elif (n5 > 0) != (n15 > 0):
    print('  >>> GIRO en el flujo reciente')
else:
    print('  >>> flujo estable')

pos = mt5.positions_get(symbol=SIM)
if pos:
    print('')
    print('POSICIONES ' + SIM + ':')
    for p in pos:
        t = 'BUY' if p.type == 0 else 'SELL'
        print('  ' + t + ' ' + str(p.volume) + ' @ ' + str(round(p.price_open, dig)) +
              '  P&L: ' + str(round(p.profit, 2)))

mt5.shutdown()
print('')
print('=' * 74)