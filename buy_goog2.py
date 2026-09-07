import MetaTrader5 as mt5
mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')
mt5.symbol_select('GOOG.US.cfd', True)
tick = mt5.symbol_info_tick('GOOG.US.cfd')
precio = tick.ask
tp = round(precio + 5.0, 2)
sl = round(precio - 3.0, 2)
req = {
    'action': mt5.TRADE_ACTION_DEAL,
    'symbol': 'GOOG.US.cfd',
    'volume': 20.0,
    'type': mt5.ORDER_TYPE_BUY,
    'price': precio,
    'sl': sl,
    'tp': tp,
    'deviation': 20,
    'magic': 99999999,
    'comment': 'Manual BUY GOOG',
    'type_time': mt5.ORDER_TIME_GTC,
    'type_filling': 1,
}
result = mt5.order_send(req)
print('Retcode:', result.retcode)
print('Precio:', precio)
print('TP:', tp, '-> Ganancia: $' + str(round(5.0*20,0)))
print('SL:', sl, '-> Perdida: $' + str(round(3.0*20,0)))
print('Comentario:', result.comment)
mt5.shutdown()

