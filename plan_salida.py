# -*- coding: utf-8 -*-
# ================================================================
# PLAN DE SALIDA
#
# Para cada posicion abierta calcula:
#   - a que precio queda en break even
#   - a que precio da +50, +100, +200
#   - cuanto recorrido falta desde el precio actual
#   - si ese precio es compatible con las demas posiciones
#
# Y los niveles de soporte/resistencia reales por instrumento.
#
# Uso:  python plan_salida.py
# ================================================================

import MetaTrader5 as mt5
import pandas as pd
import numpy as np

MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'
if not mt5.initialize(MT5_PATH):
    print('Error MT5'); raise SystemExit

pos = mt5.positions_get()
if not pos:
    print('Sin posiciones abiertas'); mt5.shutdown(); raise SystemExit

VP = {}
for s in set(p.symbol for p in pos):
    mt5.symbol_select(s, True)
    i = mt5.symbol_info(s)
    VP[s] = i.trade_tick_value / i.trade_tick_size if i.trade_tick_size else 1.0

print('#' * 86)
print('PLAN DE SALIDA')
print('#' * 86)

# ================================================================
# 1. QUE NECESITA CADA POSICION
# ================================================================
for sim in sorted(set(p.symbol for p in pos)):
    t = mt5.symbol_info_tick(sim)
    precio = t.bid
    dec = 2
    ps = sorted([p for p in pos if p.symbol == sim], key=lambda x: x.price_open)

    print('')
    print('=' * 86)
    print(sim + '   precio actual: ' + str(round(precio, dec)) + '   spread: ' + str(round(t.ask - t.bid, dec)))
    print('=' * 86)
    print('TIPO  VOL   ENTRADA      P&L AHORA   BREAK EVEN    +50         +100        +200     FALTA')
    print('-' * 86)

    for p in ps:
        lado = 'BUY ' if p.type == 0 else 'SELL'
        vp = VP[sim] * p.volume
        be = p.price_open
        signo = 1 if p.type == 0 else -1
        p50  = round(be + signo * (50.0 / vp), dec)
        p100 = round(be + signo * (100.0 / vp), dec)
        p200 = round(be + signo * (200.0 / vp), dec)
        falta = (be - precio) if p.type == 0 else (precio - be)
        print(lado + '  ' + str(p.volume).ljust(5) + str(round(p.price_open, dec)).ljust(13) +
              str(round(p.profit, 2)).rjust(10) + '   ' +
              str(round(be, dec)).ljust(13) + str(p50).ljust(12) +
              str(p100).ljust(12) + str(p200).ljust(11) +
              ('{:+.2f}'.format(-falta)).rjust(8))

    # compatibilidad
    largos = [p for p in ps if p.type == 0]
    cortos = [p for p in ps if p.type == 1]
    if largos and cortos:
        peor_largo = max(p.price_open for p in largos)
        peor_corto = min(p.price_open for p in cortos)
        print('')
        print('  COMPATIBILIDAD')
        print('  ' + '-' * 60)
        print('  Los largos quedan en verde por encima de: ' + str(round(peor_largo, dec)))
        print('  Los cortos quedan en verde por debajo de: ' + str(round(peor_corto, dec)))
        if peor_largo > peor_corto:
            print('')
            print('  >>> INCOMPATIBLES: hay ' + str(round(peor_largo - peor_corto, dec)) +
                  ' de separacion.')
            print('      El precio no puede estar por encima de ' + str(round(peor_largo, dec)) +
                  ' y por debajo de ' + str(round(peor_corto, dec)) + ' a la vez.')
            print('      Solo un lado puede cerrar en verde en cada momento.')
        else:
            print('  >>> Compatibles: existe un rango donde todas quedan en verde.')

    # exposicion
    lg = sum(p.volume for p in ps if p.type == 0)
    st = sum(p.volume for p in ps if p.type == 1)
    neto = lg - st
    print('')
    print('  Largos ' + str(round(lg,2)) + ' | Cortos ' + str(round(st,2)) +
          ' | NETO ' + str(round(neto,2)) + '  (' + str(round(abs(neto)*VP[sim],2)) + ' por punto)')
    print('  P&L conjunto: ' + str(round(sum(p.profit for p in ps), 2)))

    # ================================================================
    # 2. NIVELES REALES
    # ================================================================
    paso = 2.0 if sim == 'XAUUSD' else (100.0 if sim == 'BTCUSD' else 0.10)

    def perfil(tf, velas, titulo):
        r = mt5.copy_rates_from_pos(sim, tf, 0, velas)
        if r is None or len(r) < 10: return
        d = pd.DataFrame(r)
        lo = float(d['low'].min()); hi = float(d['high'].max())
        niv = np.arange(np.floor(lo/paso)*paso, np.ceil(hi/paso)*paso + paso, paso)
        comp = {round(n,2): 0.0 for n in niv}; vend = {round(n,2): 0.0 for n in niv}
        for _, v in d.iterrows():
            l_, h_, c_ = float(v['low']), float(v['high']), float(v['close'])
            vol = float(v['tick_volume']); rg = (h_-l_) if h_ > l_ else 1e-9
            pc = (c_-l_)/rg
            dentro = [nn for nn in comp if l_ <= nn <= h_]
            if not dentro: continue
            pn = vol/len(dentro)
            for nn in dentro:
                comp[nn] += pn*pc; vend[nn] += pn*(1-pc)
        tot = {n: comp[n]+vend[n] for n in comp}
        if not tot or max(tot.values()) == 0: return
        maxv = max(tot.values()); poc = max(tot, key=tot.get)
        print('')
        print('  ' + titulo)
        print('  ' + '-' * 70)
        sop = []; res = []
        for n in sorted(comp.keys(), reverse=True):
            if tot[n] < maxv*0.25: continue
            nt = int(comp[n] - vend[n]); fz = round(tot[n]/maxv*100)
            if n > precio and nt < 0: res.append((n, nt, fz))
            if n < precio and nt > 0: sop.append((n, nt, fz))
        print('  RESISTENCIAS (donde hay oferta)')
        for n, nt, fz in res[:5][::-1]:
            print('    ' + str(round(n,dec)).rjust(11) + '   neto ' + str(nt).rjust(8) + '   fuerza ' + str(fz) + '%')
        print('  >>> PRECIO ' + str(round(precio,dec)))
        print('  SOPORTES (donde hay demanda)')
        for n, nt, fz in sop[:5]:
            print('    ' + str(round(n,dec)).rjust(11) + '   neto ' + str(nt).rjust(8) + '   fuerza ' + str(fz) + '%')
        print('  POC: ' + str(round(poc,dec)))

    perfil(mt5.TIMEFRAME_M5, 48, 'NIVELES — ULTIMAS 4 HORAS')
    perfil(mt5.TIMEFRAME_M15, 96, 'NIVELES — ULTIMAS 24 HORAS')

# ================================================================
# 3. RESUMEN
# ================================================================
i = mt5.account_info()
fl = sum(p.profit for p in pos)
print('')
print('#' * 86)
print('RESUMEN')
print('#' * 86)
print('  Posiciones abiertas: ' + str(len(pos)))
print('  Flotante total:      ' + str(round(fl, 2)))
print('  Swap acumulado:      ' + str(round(sum(p.swap for p in pos), 2)))
print('')
print('  Balance:             ' + str(round(i.balance, 2)))
print('  Equity:              ' + str(round(i.equity, 2)))
print('  Margen libre:        ' + str(round(i.margin_free, 2)))
print('  Nivel:               ' + (str(round(i.margin_level,1))+'%' if i.margin_level else 'n/a'))
if i.margin > 0:
    print('  Colchon a stop out:  ' + str(round(i.equity - i.margin*0.5, 2)))
print('')
print('  Para que el flotante llegue a CERO haria falta recuperar: ' + str(round(abs(fl), 2)))
print('#' * 86)

mt5.shutdown()