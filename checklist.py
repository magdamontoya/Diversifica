# -*- coding: utf-8 -*-
# ================================================================
# CHECKLIST — criterios de entrada manuales
# Timeframe principal: M1 (como el grafico de TradingView)
#
# Replica:
#   1. Beardy Squeeze Pro  (puntos + color de histograma)
#   2. Enhanced Strategy   (5 condiciones + cruce)
#   3. Flujo compradores/vendedores
#   4. Soporte/resistencia M1 con 10 barras
#
# Uso:
#   python checklist.py                 -> NAS100, solo mostrar
#   python checklist.py oro             -> XAUUSD
#   python checklist.py nasdaq guardar  -> muestra Y registra en CSV
# ================================================================

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import sys, os
from datetime import datetime
import pytz

UK = pytz.timezone('Europe/London')
MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'
REGISTRO = 'C:/diversifica/registro_trades.csv'

ALIAS = {'ORO':'XAUUSD','GOLD':'XAUUSD','PLATA':'XAGUSD','SILVER':'XAGUSD',
         'BRENT':'SpotBrent','WTI':'SpotCrude','PETROLEO':'SpotCrude',
         'NASDAQ':'NAS100','NAS':'NAS100','DOW':'US30','DAX':'GER40',
         'SP':'US500','BTC':'BTCUSD','ETH':'ETHUSD','GAS':'NatGas'}

SIM = sys.argv[1].upper() if len(sys.argv) > 1 else 'NAS100'
SIM = ALIAS.get(SIM, SIM)
GUARDAR = len(sys.argv) > 2 and sys.argv[2].lower().startswith('guard')

if not mt5.initialize(MT5_PATH):
    print('Error MT5'); raise SystemExit
if not mt5.symbol_select(SIM, True):
    print('Simbolo no encontrado: ' + SIM); mt5.shutdown(); raise SystemExit


# ================================================================
# 1. BEARDY SQUEEZE PRO
# ================================================================
def squeeze(tf, n=200):
    r = mt5.copy_rates_from_pos(SIM, tf, 0, n)
    if r is None or len(r) < 45: return None
    d = pd.DataFrame(r)
    c, h, l = d['close'], d['high'], d['low']
    L = 20

    basis = c.rolling(L).mean()
    dev = 2.0 * c.rolling(L).std(ddof=0)
    bb_up, bb_dn = basis + dev, basis - dev

    tr = pd.concat([h-l, (h-c.shift()).abs(), (l-c.shift()).abs()], axis=1).max(axis=1)
    devkc = tr.rolling(L).mean()
    kc_up_hi,  kc_dn_hi  = basis + devkc*1.0, basis - devkc*1.0
    kc_up_mid, kc_dn_mid = basis + devkc*1.5, basis - devkc*1.5
    kc_up_lo,  kc_dn_lo  = basis + devkc*2.0, basis - devkc*2.0

    i = -1
    NoSqz   = (bb_dn.iloc[i] < kc_dn_lo.iloc[i])  or (bb_up.iloc[i] > kc_up_lo.iloc[i])
    LowSqz  = (bb_dn.iloc[i] >= kc_dn_lo.iloc[i]) or (bb_up.iloc[i] <= kc_up_lo.iloc[i])
    MidSqz  = (bb_dn.iloc[i] >= kc_dn_mid.iloc[i]) or (bb_up.iloc[i] <= kc_up_mid.iloc[i])
    HighSqz = (bb_dn.iloc[i] >= kc_dn_hi.iloc[i]) or (bb_up.iloc[i] <= kc_up_hi.iloc[i])

    if HighSqz:  punto, pdesc = 'NARANJA', 'compresion ALTA'
    elif MidSqz: punto, pdesc = 'ROJO',    'compresion media'
    elif LowSqz: punto, pdesc = 'NEGRO',   'compresion baja'
    else:        punto, pdesc = 'VERDE',   'SIN squeeze (expandido)'

    hh = h.rolling(L).max(); ll = l.rolling(L).min()
    prom = ((hh + ll) / 2 + c.rolling(L).mean()) / 2
    serie = c - prom
    mom = []
    x = np.arange(L)
    for k in range(len(serie)):
        if k < L-1:
            mom.append(np.nan); continue
        y = serie.iloc[k-L+1:k+1].values
        b, a = np.polyfit(x, y, 1)
        mom.append(a + b*(L-1))
    mom = pd.Series(mom, index=serie.index)

    m_act, m_prev = float(mom.iloc[-1]), float(mom.iloc[-2])
    if m_act > 0:
        barra = 'AQUA' if m_act > m_prev else 'AZUL OSCURO'
        bdesc = 'momentum + subiendo' if m_act > m_prev else 'momentum + BAJANDO'
    else:
        barra = 'AMARILLA' if m_act > m_prev else 'ROJA'
        bdesc = 'momentum - SUBIENDO' if m_act > m_prev else 'momentum - bajando'

    return {'punto':punto, 'punto_desc':pdesc, 'barra':barra, 'barra_desc':bdesc,
            'mom':round(m_act,2), 'mom_prev':round(m_prev,2)}


# ================================================================
# 2. ENHANCED STRATEGY
# ================================================================
def enhanced(tf, n=200):
    r = mt5.copy_rates_from_pos(SIM, tf, 0, n)
    if r is None or len(r) < 45: return None
    d = pd.DataFrame(r)
    c, h, l = d['close'], d['high'], d['low']

    fast = c.rolling(10).mean(); slow = c.rolling(20).mean()
    dl = c.diff()
    g = dl.where(dl>0,0.0).rolling(14).mean()
    p = (-dl.where(dl<0,0.0)).rolling(14).mean()
    rsi = 100 - (100/(1 + g/p.replace(0,1e-10)))
    e12 = c.ewm(span=12, adjust=False).mean()
    e26 = c.ewm(span=26, adjust=False).mean()
    macd = e12 - e26; sig = macd.ewm(span=9, adjust=False).mean()
    ll = l.rolling(14).min(); hh = h.rolling(14).max()
    stoch = (c - ll)/(hh - ll).replace(0,1e-10)*100
    ao = c.rolling(5).mean() - c.rolling(34).mean()

    i = -1
    cond = {
        'MA rapida > lenta': bool(fast.iloc[i] > slow.iloc[i]),
        'RSI > 30':          bool(rsi.iloc[i] > 30),
        'MACD > Signal':     bool(macd.iloc[i] > sig.iloc[i]),
        'Stoch > 50':        bool(stoch.iloc[i] > 50),
        'AO > 0':            bool(ao.iloc[i] > 0),
    }
    cruce_up = bool(fast.iloc[i] > slow.iloc[i] and fast.iloc[i-1] <= slow.iloc[i-1])
    cruce_dn = bool(fast.iloc[i] < slow.iloc[i] and fast.iloc[i-1] >= slow.iloc[i-1])
    buy_sig  = cruce_up and all(cond.values())
    sell_sig = cruce_dn and (rsi.iloc[i] < 70) and (macd.iloc[i] < sig.iloc[i]) \
               and (stoch.iloc[i] < 50) and (ao.iloc[i] < 0)

    return {'cond':cond, 'n':sum(cond.values()), 'buy':buy_sig, 'sell':sell_sig,
            'cruce_up':cruce_up, 'cruce_dn':cruce_dn,
            'rsi':round(float(rsi.iloc[i]),1),
            'stoch':round(float(stoch.iloc[i]),1),
            'ao':round(float(ao.iloc[i]),2)}


# ================================================================
# 3. FLUJO
# ================================================================
def flujo():
    r = mt5.copy_rates_from_pos(SIM, mt5.TIMEFRAME_M1, 0, 30)
    d = pd.DataFrame(r)
    rg = (d['high']-d['low']).replace(0, 1e-9)
    d['comp'] = (d['close']-d['low'])/rg * d['tick_volume']
    d['vend'] = (d['high']-d['close'])/rg * d['tick_volume']
    d['neto'] = d['comp'] - d['vend']
    n3  = int(d['neto'].tail(3).sum())
    n5  = int(d['neto'].tail(5).sum())
    n10 = int(d['neto'].tail(10).sum())
    n15 = int(d['neto'].tail(15).sum())
    if n3 > 0 and n3 > n5/2:   tend = 'COMPRA CRECIENDO'
    elif n3 < 0 and n3 < n5/2: tend = 'VENTA CRECIENDO'
    elif (n3>0) != (n10>0):    tend = 'GIRO reciente'
    else:                      tend = 'estable'
    tot = d['comp'].tail(5).sum() + d['vend'].tail(5).sum()
    pct = d['comp'].tail(5).sum()/tot*100 if tot else 50
    return {'n3':n3,'n5':n5,'n10':n10,'n15':n15,'tend':tend,'pct5':round(pct,1)}


# ================================================================
# 4. SOPORTE / RESISTENCIA M1 — 10 barras cerradas
# ================================================================
def niveles():
    r = mt5.copy_rates_from_pos(SIM, mt5.TIMEFRAME_M1, 0, 11)
    d = pd.DataFrame(r).iloc[:-1]
    return {'res':float(d['high'].max()), 'sop':float(d['low'].min())}


# ================================================================
# SALIDA
# ================================================================
info  = mt5.symbol_info(SIM); dig = info.digits if info else 2
tick  = mt5.symbol_info_tick(SIM); precio = float(tick.bid)
ahora = datetime.now(UK)

sq1 = squeeze(mt5.TIMEFRAME_M1)
sq5 = squeeze(mt5.TIMEFRAME_M5)
en1 = enhanced(mt5.TIMEFRAME_M1)
en5 = enhanced(mt5.TIMEFRAME_M5)
fl  = flujo()
nv  = niveles()

print('=' * 70)
print('CHECKLIST — ' + SIM + '   ' + str(round(precio, dig)) + '   ' + ahora.strftime('%H:%M:%S UK'))
print('=' * 70)

print('')
print('1. SQUEEZE (Beardy)')
print('-' * 70)
for nm, s in [('M1', sq1), ('M5', sq5)]:
    if s is None: continue
    print('  ' + nm + '   punto ' + s['punto'].ljust(9) + '(' + s['punto_desc'].ljust(24) + ')')
    print('      barra ' + s['barra'].ljust(12) + '(' + s['barra_desc'].ljust(21) + ')  mom ' + str(s['mom']))

setup_entrada = bool(sq1 and sq1['punto'] == 'VERDE' and sq1['barra'] == 'AMARILLA')
setup_salida  = bool(sq1 and sq1['punto'] == 'VERDE' and sq1['barra'] == 'AZUL OSCURO')
if setup_entrada:
    print('')
    print('  >>> TU SETUP DE ENTRADA  (M1 verde + amarilla)')
elif setup_salida:
    print('')
    print('  >>> TU SETUP DE SALIDA  (M1 verde + azul oscuro)')

print('')
print('2. ENHANCED STRATEGY')
print('-' * 70)
for nm, e in [('M1', en1), ('M5', en5)]:
    if e is None: continue
    marcas = ''.join(['X' if v else '.' for v in e['cond'].values()])
    extra = ''
    if e['buy']:        extra = '  >>> BUY SIGNAL (punto verde)'
    elif e['sell']:     extra = '  >>> SELL SIGNAL'
    elif e['cruce_up']: extra = '  (cruce alcista, faltan condiciones)'
    elif e['cruce_dn']: extra = '  (cruce bajista)'
    print('  ' + nm + '   ' + str(e['n']) + '/5  [' + marcas + ']  RSI ' +
          str(e['rsi']).rjust(5) + '  Stoch ' + str(e['stoch']).rjust(5) +
          '  AO ' + str(e['ao']).rjust(9) + extra)
print('      orden: MA / RSI / MACD / Stoch / AO')

print('')
print('3. FLUJO')
print('-' * 70)
print('  3 min: ' + str(fl['n3']).rjust(7) + '   5 min: ' + str(fl['n5']).rjust(7) +
      '   10 min: ' + str(fl['n10']).rjust(7) + '   15 min: ' + str(fl['n15']).rjust(7))
print('  ' + fl['tend'] + '   (' + str(fl['pct5']) + '% compra en 5 min)')

print('')
print('4. NIVELES M1 (10 barras)')
print('-' * 70)
d_res = nv['res'] - precio; d_sop = precio - nv['sop']
print('  Resistencia: ' + str(round(nv['res'], dig)).ljust(12) + ' (+' + str(round(d_res, dig)) + ')')
print('  Precio:      ' + str(round(precio, dig)))
print('  Soporte:     ' + str(round(nv['sop'], dig)).ljust(12) + ' (-' + str(round(d_sop, dig)) + ')')
rango = nv['res'] - nv['sop']
pos = (precio - nv['sop'])/rango*100 if rango else 50
print('  Posicion en el rango: ' + str(round(pos,1)) + '%')

print('')
print('=' * 70)
pts = []
if setup_entrada: pts.append('SQUEEZE: setup ENTRADA (verde + amarilla)')
if setup_salida:  pts.append('SQUEEZE: setup SALIDA (verde + azul)')
if en1 and en1['buy']:  pts.append('Enhanced M1: BUY SIGNAL')
if en1 and en1['sell']: pts.append('Enhanced M1: SELL SIGNAL')
if en1 and en1['n'] >= 4: pts.append('Enhanced M1 ' + str(en1['n']) + '/5')
if en5 and en5['n'] >= 4: pts.append('Enhanced M5 ' + str(en5['n']) + '/5')
if 'COMPRA' in fl['tend']: pts.append('Flujo comprador creciendo')
if 'VENTA' in fl['tend']:  pts.append('Flujo vendedor creciendo')
if pos < 30: pts.append('Cerca del SOPORTE')
if pos > 70: pts.append('Cerca de la RESISTENCIA')
if pts:
    print('CONDICIONES ACTIVAS:')
    for p in pts: print('  - ' + p)
else:
    print('Sin condiciones destacadas')
print('=' * 70)

# ================================================================
# REGISTRO
# ================================================================
if GUARDAR:
    pos_mt5 = mt5.positions_get(symbol=SIM)
    fila = {
        'fecha': ahora.strftime('%Y-%m-%d %H:%M:%S'),
        'simbolo': SIM,
        'precio': round(precio, dig),
        'sq_m1_punto': sq1['punto'] if sq1 else '',
        'sq_m1_barra': sq1['barra'] if sq1 else '',
        'sq_m1_mom': sq1['mom'] if sq1 else '',
        'sq_m5_punto': sq5['punto'] if sq5 else '',
        'sq_m5_barra': sq5['barra'] if sq5 else '',
        'enh_m1': en1['n'] if en1 else '',
        'enh_m1_buy': en1['buy'] if en1 else '',
        'enh_m5': en5['n'] if en5 else '',
        'rsi_m1': en1['rsi'] if en1 else '',
        'stoch_m1': en1['stoch'] if en1 else '',
        'ao_m1': en1['ao'] if en1 else '',
        'flujo_3': fl['n3'], 'flujo_5': fl['n5'],
        'flujo_10': fl['n10'], 'flujo_15': fl['n15'],
        'flujo_tend': fl['tend'], 'flujo_pct5': fl['pct5'],
        'resistencia': round(nv['res'], dig),
        'soporte': round(nv['sop'], dig),
        'pos_rango_pct': round(pos, 1),
        'setup_entrada': setup_entrada,
        'setup_salida': setup_salida,
        'lotes_abiertos': sum(p.volume for p in pos_mt5) if pos_mt5 else 0,
        'pnl_flotante': round(sum(p.profit for p in pos_mt5), 2) if pos_mt5 else 0,
    }
    df = pd.DataFrame([fila])
    existe = os.path.exists(REGISTRO)
    df.to_csv(REGISTRO, mode='a', header=not existe, index=False, encoding='utf-8')
    print('')
    print('Registrado en ' + REGISTRO)
    if existe:
        print('Total de registros: ' + str(len(pd.read_csv(REGISTRO))))

mt5.shutdown()