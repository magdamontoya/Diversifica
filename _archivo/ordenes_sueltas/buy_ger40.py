import MetaTrader5 as mt5
mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')
mt5.symbol_select('GER40', True)
tick = mt5.symbol_info_tick('GER40')
precio = tick.ask
sl = precio - 64
tp = precio + 80
req = {
    'action': mt5.TRADE_ACTION_DEAL,
    'symbol': 'GER40',
    'volume': 0.06,
    'type': mt5.ORDER_TYPE_BUY,
    'price': precio,
    'sl': round(sl, 2),
    'tp': round(tp, 2),
    'deviation': 20,
    'magic': 99999999,
    'comment': 'Manual BUY GER40',
    'type_time': mt5.ORDER_TIME_GTC,
    'type_filling': 1,
}
result = mt5.order_send(req)
print('Retcode:', result.retcode)
print('Precio:', precio)
print('SL:', round(sl,2))
print('TP:', round(tp,2))
print('Comentario:', result.comment)
mt5.shutdown()

