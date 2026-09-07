import MetaTrader5 as mt5
import time

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')

SIMBOLO = 'NAS100'
ENTRADA = 29543.26
NIVEL1  = 29573.0
NIVEL2  = 29603.0
TP_TOTAL = 29650.0
SL_TOTAL = 29500.0
LOTES_ADD = 0.10
niveles_ejecutados = set()

print('Monitoreando NAS100 para pyramiding...')
print('Nivel 1: ' + str(NIVEL1) + ' | Nivel 2: ' + str(NIVEL2))

while True:
    mt5.symbol_select(SIMBOLO, True)
    tick = mt5.symbol_info_tick(SIMBOLO)
    precio = float(tick.bid)
    
    # Verificar posicion abierta
    pos = mt5.positions_get(symbol=SIMBOLO)
    if not pos:
        print('Posicion cerrada — saliendo')
        break

    pnl_total = sum(p.profit for p in pos)
    lotes_total = sum(p.volume for p in pos)
    print('Precio: ' + str(round(precio,2)) + ' | Lotes: ' + str(lotes_total) + ' | P&L: $' + str(round(pnl_total,2)), end='\r')

    # Nivel 1
    if precio >= NIVEL1 and 1 not in niveles_ejecutados and lotes_total < 0.35:
        req = {
            'action': mt5.TRADE_ACTION_DEAL,
            'symbol': SIMBOLO,
            'volume': LOTES_ADD,
            'type': mt5.ORDER_TYPE_BUY,
            'price': tick.ask,
            'sl': SL_TOTAL,
            'tp': TP_TOTAL,
            'deviation': 20,
            'magic': 99999999,
            'comment': 'Pyramid N1',
            'type_time': mt5.ORDER_TIME_GTC,
            'type_filling': 1,
        }
        result = mt5.order_send(req)
        if result.retcode == 10009:
            niveles_ejecutados.add(1)
            print('\nPyramid N1 ejecutado @ ' + str(round(tick.ask,2)) + ' +0.10 lotes')

    # Nivel 2
    if precio >= NIVEL2 and 2 not in niveles_ejecutados and lotes_total < 0.45:
        req = {
            'action': mt5.TRADE_ACTION_DEAL,
            'symbol': SIMBOLO,
            'volume': LOTES_ADD,
            'type': mt5.ORDER_TYPE_BUY,
            'price': tick.ask,
            'sl': SL_TOTAL,
            'tp': TP_TOTAL,
            'deviation': 20,
            'magic': 99999999,
            'comment': 'Pyramid N2',
            'type_time': mt5.ORDER_TIME_GTC,
            'type_filling': 1,
        }
        result = mt5.order_send(req)
        if result.retcode == 10009:
            niveles_ejecutados.add(2)
            print('\nPyramid N2 ejecutado @ ' + str(round(tick.ask,2)) + ' +0.10 lotes')

    time.sleep(5)

mt5.shutdown()
print('Pyramiding completado')

