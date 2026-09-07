import MetaTrader5 as mt5
mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')
mt5.symbol_select('NAS100', True)
tick = mt5.symbol_info_tick('NAS100')
precio = tick.ask
sl = 29713.75
tp = 29826.0
req = {
    'action': mt5.TRADE_ACTION_DEAL,
    'symbol': 'NAS100',
    'volume': 0.10,
    'type': mt5.ORDER_TYPE_BUY,
    'price': precio,
    'sl': sl,
    'tp': tp,
    'deviation': 20,
    'magic': 99999999,
    'comment': 'Manual BUY NAS100',
    'type_time': mt5.ORDER_TIME_GTC,
    'type_filling': 1,
}
result = mt5.order_send(req)
print('Retcode:', result.retcode)
print('Precio:', precio)
print('SL:', sl)
print('TP:', tp)
print('Ganancia potencial: $' + str(round((tp-precio)*0.10*10,2)))
print('Perdida maxima: $' + str(round((precio-sl)*0.10*10,2)))
print('Comentario:', result.comment)
mt5.shutdown()

