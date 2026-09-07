import MetaTrader5 as mt5
mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')
mt5.symbol_select('AMZN.US.cfd', True)
tick = mt5.symbol_info_tick('AMZN.US.cfd')
precio = tick.ask
tp = 284.60
sl = 275.90
req = {
    'action': mt5.TRADE_ACTION_DEAL,
    'symbol': 'AMZN.US.cfd',
    'volume': 0.15,
    'type': mt5.ORDER_TYPE_BUY,
    'price': precio,
    'sl': sl,
    'tp': tp,
    'deviation': 20,
    'magic': 99999999,
    'comment': 'Manual BUY AMZN',
    'type_time': mt5.ORDER_TIME_GTC,
    'type_filling': 1,
}
result = mt5.order_send(req)
print('Retcode:', result.retcode)
print('Precio:', precio)
print('TP:', tp)
print('SL:', sl)
print('Comentario:', result.comment)
mt5.shutdown()

