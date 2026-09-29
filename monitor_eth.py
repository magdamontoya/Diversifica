# -*- coding: utf-8 -*-
# ================================================================
# MONITOR ETH — vigila Ethereum y avisa cuando hay entrada
#
# Revisa cada 30 segundos y avisa cuando se alinean las condiciones.
# Cuando salta, da: entrada, objetivo, lotes segun el riesgo elegido,
# lo que ganas si llega, y el stop como INFORMACION (tu decides).
#
# Uso:  python C:\diversifica\monitor_eth.py
#       python C:\diversifica\monitor_eth.py 3        (avisa con 3 condiciones)
#       python C:\diversifica\monitor_eth.py 4 0.005  (4 condiciones, riesgo 0.5%)
#
# Ctrl+C para parar.
# ================================================================

import sys, time
from datetime import datetime

import numpy as np
import MetaTrader5 as mt5

sys.path.insert(0, 'C:/diversifica/dashboard')
import analisis as A

SIM = 'ETHUSD'
CADA = 30                 # segundos entre revisiones
MIN_COND = int(sys.argv[1]) if len(sys.argv) > 1 else 4
RIESGO = float(sys.argv[2]) if len(sys.argv) > 2 else 0.005
OBJETIVO_USD = 20.0       # lo que quieres ganar por operacion


def condiciones(an, atr5):
    """Devuelve (direccion, lista de condiciones cumplidas, lista de las que faltan)."""
    t = an['tendencia']
    compra = t['d1'] == t['h1'] == 'ALCISTA'
    venta = t['d1'] == t['h1'] == 'BAJISTA'
    if not (compra or venta):
        return None, [], ['la tendencia diaria y la horaria no coinciden']
    dr = 1 if compra else -1
    si, no = [], []

    # 1. el RSI sale del extremo contrario a la operacion
    rsi5 = an['rsi_m5']
    if dr > 0:
        (si if rsi5 < 40 else no).append('RSI M5 ' + str(round(rsi5, 1)) + (' en zona de compra' if rsi5 < 40 else ' aun alto'))
    else:
        (si if rsi5 > 60 else no).append('RSI M5 ' + str(round(rsi5, 1)) + (' en zona de venta' if rsi5 > 60 else ' aun bajo'))

    # 2. el squeeze gira a favor
    barra = an['squeeze_m5']['barra']
    gira = (barra in ('aqua', 'azul')) if dr > 0 else (barra in ('amarilla', 'roja'))
    (si if gira else no).append('squeeze M5 ' + str(barra) + (' a favor' if gira else ' en contra'))

    # 3. el flujo confirma
    fl = an['flujo'][5]['pct_compra'] if an['flujo'] else 50
    ok_fl = (fl >= 53) if dr > 0 else (fl <= 47)
    (si if ok_fl else no).append('flujo 5 min ' + str(fl) + '%' + (' confirma' if ok_fl else ' sin confirmar'))

    # 4. el precio esta en un nodo con estructura
    zona = an['comprar'] if dr > 0 else an['vender']
    cerca = len(zona) and abs(an['precio'] - float(zona['nivel'].iloc[0])) <= 0.5 * atr5
    (si if cerca else no).append(('en el nodo ' + str(round(float(zona['nivel'].iloc[0]), 2)) if cerca
                                  else 'lejos del nodo' if len(zona) else 'sin nodo a favor'))

    # 5. no esta en el extremo del rango (no perseguir)
    r = an['rangos']
    pos = float(r.loc[r['ventana'] == '4 horas', 'posicion_pct'].iloc[0]) if len(r) else 50
    ok_pos = (pos < 70) if dr > 0 else (pos > 30)
    (si if ok_pos else no).append('posicion en el rango ' + str(pos) + '%' + (' correcta' if ok_pos else ': perseguirias'))

    return ('COMPRA' if dr > 0 else 'VENTA'), si, no


def plan(an, atr5, direccion, equity):
    dr = 1 if direccion == 'COMPRA' else -1
    spread = an['tick']['spread']
    with A.LOCK:
        inf = mt5.symbol_info(SIM)
        m_lote = mt5.order_calc_margin(mt5.ORDER_TYPE_BUY if dr > 0 else mt5.ORDER_TYPE_SELL,
                                       SIM, 1.0, an['precio']) or 0
    vp = inf.trade_tick_value / inf.trade_tick_size
    dist = 1.5 * atr5 + spread                      # referencia de stop (informativa)
    lotes = equity * RIESGO / (dist * vp)
    if m_lote: lotes = min(lotes, (equity / 10.0) / m_lote)
    lotes = np.floor(lotes / inf.volume_step + 1e-9) * inf.volume_step
    if lotes < inf.volume_min: lotes = inf.volume_min
    mov_obj = OBJETIVO_USD / (vp * lotes)
    entrada = an['precio']
    return dict(entrada=round(entrada, 2), objetivo=round(entrada + dr * mov_obj, 2),
                mueve=round(mov_obj, 2), lotes=round(float(lotes), 2),
                margen=round(m_lote * lotes, 2), stop_ref=round(entrada - dr * dist, 2),
                riesgo_si_stop=round(dist * vp * lotes, 2),
                coste_spread=round(spread * vp * lotes, 2))


if __name__ == '__main__':
    if not A.conectar():
        print('No se pudo conectar a MT5'); sys.exit(1)
    print('=' * 92)
    print('MONITOR ETHEREUM — avisa con ' + str(MIN_COND) + ' de 5 condiciones | riesgo ' +
          str(round(RIESGO * 100, 2)) + '% | objetivo ' + str(int(OBJETIVO_USD)) + ' USD')
    print('Ctrl+C para parar.')
    print('=' * 92)
    ultimo_aviso = 0
    while True:
        try:
            an = A.analisis_instrumento(SIM)
            if an is None:
                time.sleep(CADA); continue
            m5 = A.velas(SIM, 'M5', 60, cerradas=True)
            atr5 = float(A.true_range(m5).rolling(14).mean().iloc[-1]) if len(m5) > 20 else None
            if not atr5:
                time.sleep(CADA); continue
            with A.LOCK:
                eq = mt5.account_info().equity
            direccion, si, no = condiciones(an, atr5)
            hora = datetime.now(A.UK).strftime('%H:%M:%S')
            if direccion is None:
                print(hora, '| ETH', round(an['precio'], 2), '| sin direccion clara del dia')
            elif len(si) >= MIN_COND:
                if time.time() - ultimo_aviso > 300:      # no repetir el aviso en 5 minutos
                    p = plan(an, atr5, direccion, eq)
                    print('\n' + '*' * 92)
                    print('*** ' + direccion + ' ETHEREUM  ' + hora + '  (' + str(len(si)) + ' de 5 condiciones) ***')
                    for x in si: print('   [si] ' + x)
                    for x in no: print('   [no] ' + x)
                    print('   ENTRADA  ' + str(p['entrada']) + '   OBJETIVO ' + str(p['objetivo']) +
                          '  (se mueve ' + str(p['mueve']) + ' dolares)')
                    print('   LOTES    ' + str(p['lotes']) + '   margen ' + str(p['margen']) +
                          '   coste del spread ' + str(p['coste_spread']))
                    print('   ganaria  ' + str(int(OBJETIVO_USD)) + ' USD | ATR M5 ' + str(round(atr5, 2)) +
                          ' (el objetivo cabe en ' + str(round(p['mueve'] / atr5, 1)) + ' velas)')
                    print('   stop de referencia: ' + str(p['stop_ref']) + ' (serian ' +
                          str(p['riesgo_si_stop']) + ' USD) — informativo')
                    print('*' * 92 + '\n')
                    ultimo_aviso = time.time()
            else:
                print(hora, '| ETH', round(an['precio'], 2), '|', direccion, '|', len(si), 'de 5 |',
                      ' · '.join(x for x in no)[:95])
            time.sleep(CADA)
        except KeyboardInterrupt:
            print('\nMonitor detenido.'); break
        except Exception as e:
            print('aviso:', str(e)[:80]); time.sleep(CADA)
    mt5.shutdown()
