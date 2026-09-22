import MetaTrader5 as mt5
mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')
pos = mt5.positions_get()
if pos:
    for p in pos:
        tick = mt5.symbol_info_tick(p.symbol)
        ot = mt5.ORDER_TYPE_BUY if p.type == 1 else mt5.ORDER_TYPE_SELL
        req = {
            'action': mt5.TRADE_ACTION_DEAL,
            'symbol': p.symbol,
            'volume': p.volume,
            'type': ot,
            'position': p.ticket,
            'price': tick.ask if p.type == 1 else tick.bid,
            'deviation': 20,
            'magic': p.magic,
            'comment': 'Cierre urgente',
            'type_time': mt5.ORDER_TIME_GTC,
            'type_filling': 1,
        }
        result = mt5.order_send(req)
        print(p.symbol, p.volume, result.retcode, result.comment)
mt5.shutdown()

