import MetaTrader5 as mt5
mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')
mt5.symbol_select('XAUUSD', True)
tick = mt5.symbol_info_tick('XAUUSD')
precio = tick.ask
req = {
    'action': mt5.TRADE_ACTION_DEAL,
    'symbol': 'XAUUSD',
    'volume': 0.03,
    'type': mt5.ORDER_TYPE_BUY,
    'price': precio,
    'sl': 0.0,
    'tp': 0.0,
    'deviation': 20,
    'magic': 99999999,
    'comment': 'Promedio XAUUSD',
    'type_time': mt5.ORDER_TIME_GTC,
    'type_filling': 1,
}
result = mt5.order_send(req)
print('Retcode:', result.retcode)
print('Precio:', precio)
print('Comentario:', result.comment)
print('Nuevo promedio:', round((4088.13 + precio) / 2, 2))
mt5.shutdown()

