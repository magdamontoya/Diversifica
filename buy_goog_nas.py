import MetaTrader5 as mt5
mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')

trades = [
    ('GOOG.US.cfd', 20.0, 385.0, 374.36, 0),
    ('NAS100', 0.10, 29887.0, 29713.75, 1),
]

for sim, lotes, tp, sl, filling in trades:
    mt5.symbol_select(sim, True)
    tick = mt5.symbol_info_tick(sim)
    precio = tick.ask
    req = {
        'action': mt5.TRADE_ACTION_DEAL,
        'symbol': sim,
        'volume': lotes,
        'type': mt5.ORDER_TYPE_BUY,
        'price': precio,
        'sl': sl,
        'tp': tp,
        'deviation': 20,
        'magic': 99999999,
        'comment': 'Manual BUY',
        'type_time': mt5.ORDER_TIME_GTC,
        'type_filling': filling,
    }
    result = mt5.order_send(req)
    print(sim + ' | Retcode:' + str(result.retcode) + ' | Precio:' + str(round(precio,2)) + ' | TP:' + str(tp) + ' | SL:' + str(sl) + ' | ' + result.comment)

mt5.shutdown()
