import MetaTrader5 as mt5
mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')
mt5.symbol_select('NatGas', True)

precio_entrada = 2.6850
tp = round(precio_entrada - 0.10, 4)
lotes = 0.10

req = {
    'action': mt5.TRADE_ACTION_PENDING,
    'symbol': 'NatGas',
    'volume': lotes,
    'type': mt5.ORDER_TYPE_SELL_LIMIT,
    'price': precio_entrada,
    'sl': 0.0,
    'tp': tp,
    'deviation': 20,
    'magic': 99999999,
    'comment': 'Manual SELL LIMIT XNGUSD',
    'type_time': mt5.ORDER_TIME_GTC,
    'type_filling': 1,
}
result = mt5.order_send(req)
print('Retcode:', result.retcode)
print('Precio entrada:', precio_entrada)
print('TP:', tp)
print('Lotes:', lotes)
print('Comentario:', result.comment)
mt5.shutdown()

