import MetaTrader5 as mt5
import time
from datetime import datetime

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')

PARAMS = {
    'XAUUSD': {'intervalo': 2.0,  'lotes_add': 0.03, 'filling': 0, 'max_lotes': 0.15},
    'GER40':  {'intervalo': 15.0, 'lotes_add': 0.05, 'filling': 1, 'max_lotes': 0.25},
    'NAS100': {'intervalo': 20.0, 'lotes_add': 0.04, 'filling': 1, 'max_lotes': 0.20},
}

pos = mt5.positions_get()
ultimo_add = {}
if pos:
    for p in pos:
        if p.symbol in PARAMS:
            ultimo_add[p.symbol] = p.price_current
            print(p.symbol + ' | Entrada:' + str(round(p.price_open,2)) + ' | P&L:' + str(round(p.profit,2)))

print('\nMonitoreando scalping — Ctrl+C para detener\n')

while True:
    try:
        pos = mt5.positions_get()
        if not pos:
            print('Sin posiciones')
            break

        pnl_total = sum(p.profit for p in pos if p.symbol in PARAMS)
        lotes_por_sim = {}
        for p in pos:
            if p.symbol in PARAMS:
                lotes_por_sim[p.symbol] = lotes_por_sim.get(p.symbol,0) + p.volume

        linea = datetime.now().strftime('%H:%M:%S') + ' | '
        for sim in PARAMS:
            mt5.symbol_select(sim, True)
            tick = mt5.symbol_info_tick(sim)
            precio = float(tick.bid)
            lotes_actual = lotes_por_sim.get(sim, 0)
            p_params = PARAMS[sim]
            linea += sim + ':' + str(round(precio,2)) + ' '

            if sim not in ultimo_add:
                ultimo_add[sim] = precio

            if precio >= ultimo_add[sim] + p_params['intervalo'] and lotes_actual < p_params['max_lotes']:
                req = {
                    'action': mt5.TRADE_ACTION_DEAL,
                    'symbol': sim,
                    'volume': p_params['lotes_add'],
                    'type': mt5.ORDER_TYPE_BUY,
                    'price': tick.ask,
                    'sl': 0.0,
                    'tp': 0.0,
                    'deviation': 20,
                    'magic': 99999999,
                    'comment': 'Scalp Add',
                    'type_time': mt5.ORDER_TIME_GTC,
                    'type_filling': p_params['filling'],
                }
                result = mt5.order_send(req)
                if result.retcode == 10009:
                    ultimo_add[sim] = precio
                    print('\n✅ ADD ' + sim + ' +' + str(p_params['lotes_add']) + ' lotes @ ' + str(round(tick.ask,2)))

        linea += '| P&L: $' + str(round(pnl_total,2))
        print(linea, end='\r')
        time.sleep(5)

    except KeyboardInterrupt:
        print('\nDetenido')
        break

mt5.shutdown()
