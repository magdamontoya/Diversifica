# -*- coding: utf-8 -*-
# ================================================================
# CALCULADORA DE LOTES â€” Doo Prime -> Pepperstone
#
# Traduce el tamano que usabas en Doo Prime al equivalente
# en Pepperstone, y muestra coste real, margen y riesgo.
#
# Uso:
#   python lotes.py                    -> tabla de todos los instrumentos
#   python lotes.py brent 0.4          -> equivalente de 0.4 lotes de Brent
#   python lotes.py nasdaq 0.3         -> equivalente de 0.3 de NAS100
#   python lotes.py btc 0.4            -> Bitcoin (igual)
#   python lotes.py oro 0.3 4350       -> con nivel de SL para calcular riesgo
# ================================================================

import MetaTrader5 as mt5
import sys

MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'

# valor por punto que tenias en Doo Prime
DOOPRIME_VP = {
    'XAUUSD':    100.0,
    'NAS100':    10.0,
    'US30':      10.0,
    'US500':     10.0,
    'GER40':     10.0,
    'SpotBrent': 1000.0,
    'SpotCrude': 1000.0,
    'BTCUSD':    1.0,
    'ETHUSD':    1.0,
    'NatGas':    10000.0,
}

ALIAS = {
    'ORO': 'XAUUSD', 'GOLD': 'XAUUSD', 'XAU': 'XAUUSD',
    'NASDAQ': 'NAS100', 'NAS': 'NAS100',
    'DOW': 'US30',
    'SP': 'US500', 'SP500': 'US500',
    'DAX': 'GER40',
    'BRENT': 'SpotBrent', 'XBRUSD': 'SpotBrent',
    'WTI': 'SpotCrude', 'XTIUSD': 'SpotCrude', 'CRUDE': 'SpotCrude',
    'BTC': 'BTCUSD', 'BITCOIN': 'BTCUSD',
    'ETH': 'ETHUSD',
    'GAS': 'NatGas', 'XNGUSD': 'NatGas',
}

COMISION_LADO = 0.0   # cuenta Razor

if not mt5.initialize(MT5_PATH):
    print('Error MT5: ' + str(mt5.last_error()))
    raise SystemExit

cuenta = mt5.account_info()
args = sys.argv[1:]


def datos(sim):
    if not mt5.symbol_select(sim, True): return None
    i = mt5.symbol_info(sim)
    t = mt5.symbol_info_tick(sim)
    if i is None or t is None or t.bid == 0: return None
    vp = i.trade_tick_value / i.trade_tick_size if i.trade_tick_size else 0
    return {
        'precio': t.bid,
        'vp': vp,
        'spread_pts': t.ask - t.bid,
        'spread_usd': (t.ask - t.bid) * vp,
        'swap_l': i.swap_long,
        'swap_s': i.swap_short,
        'vol_min': i.volume_min,
        'vol_step': i.volume_step,
        'digits': i.digits,
        'contrato': i.trade_contract_size,
    }


# ================================================================
# MODO 1 â€” TABLA COMPLETA
# ================================================================
if not args:
    print('=' * 88)
    print('EQUIVALENCIA DE LOTES â€” DOO PRIME -> PEPPERSTONE')
    if cuenta:
        print('Balance: ' + format(cuenta.balance, ',.2f') +
              ' | Equity: ' + format(cuenta.equity, ',.2f') +
              ' | Margen libre: ' + format(cuenta.margin_free, ',.2f'))
    print('=' * 88)
    print('')
    print('INSTRUMENTO   PRECIO      VP DOO    VP PEPP   FACTOR   0.2 DOO ->   0.4 DOO ->')
    print('-' * 88)
    for sim, vp_doo in DOOPRIME_VP.items():
        d = datos(sim)
        if d is None:
            print(sim.ljust(13) + 'no disponible')
            continue
        factor = vp_doo / d['vp'] if d['vp'] else 0
        eq02 = round(0.2 * factor, 2)
        eq04 = round(0.4 * factor, 2)
        print(sim.ljust(13) +
              format(d['precio'], ',.' + str(d['digits']) + 'f').rjust(11) +
              str(vp_doo).rjust(10) +
              str(round(d['vp'], 2)).rjust(11) +
              ('x' + str(round(factor, 1))).rjust(9) +
              (str(eq02) + ' lotes').rjust(14) +
              (str(eq04) + ' lotes').rjust(14))
    print('-' * 88)
    print('')
    print('REGLA SIMPLE:')
    print('  Oro y cripto      -> mismo lotaje')
    print('  Indices           -> x10')
    print('  Brent y WTI       -> x10')
    print('')
    print('Para el detalle de uno:  python lotes.py brent 0.4')
    print('=' * 88)
    mt5.shutdown()
    raise SystemExit


# ================================================================
# MODO 2 â€” INSTRUMENTO CONCRETO
# ================================================================
arg = args[0].upper()
SIM = ALIAS.get(arg, arg)
LOTES_DOO = float(args[1]) if len(args) > 1 else 0.4
SL_PRECIO = float(args[2]) if len(args) > 2 else None

d = datos(SIM)
if d is None:
    print('Simbolo no encontrado: ' + SIM)
    mt5.shutdown()
    raise SystemExit

vp_doo = DOOPRIME_VP.get(SIM, d['vp'])
factor = vp_doo / d['vp'] if d['vp'] else 1
lotes_eq = round(LOTES_DOO * factor, 2)

# ajustar al step del broker
step = d['vol_step'] if d['vol_step'] else 0.01
lotes_eq = round(round(lotes_eq / step) * step, 2)
if lotes_eq < d['vol_min']:
    lotes_eq = d['vol_min']

print('=' * 70)
print(SIM + '   precio ' + format(d['precio'], ',.' + str(d['digits']) + 'f'))
print('=' * 70)
print('')
print('EQUIVALENCIA')
print('-' * 70)
print('  En Doo Prime usabas:     ' + str(LOTES_DOO) + ' lotes')
print('  Valor por punto Doo:     ' + str(vp_doo))
print('  Valor por punto Pepp:    ' + str(round(d['vp'], 2)))
print('  Factor:                  x' + str(round(factor, 1)))
print('')
print('  >>> EN PEPPERSTONE:      ' + str(lotes_eq) + ' lotes')
print('')
print('  Lote minimo: ' + str(d['vol_min']) + '  |  paso: ' + str(step))
if lotes_eq < d['vol_min']:
    print('  AVISO: el equivalente esta por debajo del minimo')

exposicion = lotes_eq * d['vp']
print('')
print('EXPOSICION')
print('-' * 70)
print('  Por cada 1.0 de movimiento:   ' + format(exposicion, ',.2f') + ' USD')
print('  Por cada 100 puntos:          ' + format(exposicion * 100, ',.2f') + ' USD')
print('  Por cada 1%:                  ' + format(d['precio'] * 0.01 * exposicion, ',.2f') + ' USD')

print('')
print('COSTE DE LA OPERACION')
print('-' * 70)
spread_costo = d['spread_usd'] * lotes_eq
comision = COMISION_LADO * lotes_eq * 2
print('  Spread (' + str(round(d['spread_pts'], d['digits'])) + '):' + format(spread_costo, ',.2f').rjust(20))
print('  Comision ida y vuelta:' + format(comision, ',.2f').rjust(20))
print('  TOTAL ENTRADA+SALIDA: ' + format(spread_costo + comision, ',.2f').rjust(20))
print('')
print('  Swap por noche:')
print('     Largo:  ' + format(d['swap_l'] * lotes_eq, ',.2f'))
print('     Corto:  ' + format(d['swap_s'] * lotes_eq, ',.2f'))

# margen
try:
    m_buy = mt5.order_calc_margin(mt5.ORDER_TYPE_BUY, SIM, lotes_eq, d['precio'])
    if m_buy:
        print('')
        print('MARGEN')
        print('-' * 70)
        print('  Requerido:      ' + format(m_buy, ',.2f'))
        if cuenta:
            print('  Margen libre:   ' + format(cuenta.margin_free, ',.2f'))
            if m_buy > cuenta.margin_free:
                print('  >>> NO ALCANZA EL MARGEN')
            else:
                print('  Usa el ' + str(round(m_buy / cuenta.margin_free * 100, 1)) + '% del margen libre')
                max_lotes = round((cuenta.margin_free / m_buy) * lotes_eq, 2)
                print('  Maximo posible: ' + str(max_lotes) + ' lotes')
except Exception:
    pass

# riesgo con SL
if SL_PRECIO:
    dist = abs(d['precio'] - SL_PRECIO)
    riesgo = dist * exposicion
    print('')
    print('RIESGO CON SL EN ' + str(SL_PRECIO))
    print('-' * 70)
    print('  Distancia:      ' + str(round(dist, d['digits'])) + ' puntos')
    print('  Perdida maxima: ' + format(riesgo, ',.2f') + ' USD')
    if cuenta and cuenta.equity:
        print('  Sobre equity:   ' + str(round(riesgo / cuenta.equity * 100, 2)) + '%')

# referencia de niveles
print('')
print('REFERENCIA DE MOVIMIENTO')
print('-' * 70)
p = d['precio']
for pct in [0.25, 0.5, 1.0, 2.0]:
    mov = p * pct / 100
    print('  ' + str(pct) + '%  =  ' + str(round(mov, d['digits'])).rjust(10) +
          ' puntos  =  ' + format(mov * exposicion, ',.2f').rjust(12) + ' USD')

print('=' * 70)
mt5.shutdown()
