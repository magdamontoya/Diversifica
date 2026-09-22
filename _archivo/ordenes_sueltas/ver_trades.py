import MetaTrader5 as mt5
import pytz
from datetime import datetime

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')

UK_TZ = pytz.timezone('Europe/London')
inicio = datetime(2026, 7, 29, 0, 0, 0, tzinfo=UK_TZ)
fin    = datetime(2026, 7, 30, 0, 0, 0, tzinfo=UK_TZ)

deals = mt5.history_deals_get(inicio, fin)
if deals:
    print('Total deals: ' + str(len(deals)))
    pnl_total = 0
    for d in deals:
        if d.entry == mt5.DEAL_ENTRY_OUT or d.entry == mt5.DEAL_ENTRY_INOUT:
            hora = datetime.fromtimestamp(d.time, tz=UK_TZ).strftime('%H:%M')
            tipo = 'BUY' if d.type == mt5.DEAL_TYPE_BUY else 'SELL'
            print(hora + ' | ' + d.symbol + ' | ' + tipo + ' | Vol:' + str(d.volume) + 
                  ' | Precio:' + str(round(d.price,3)) + ' | PnL:' + str(round(d.profit,2)) + 
                  ' | ' + d.comment)
            pnl_total += d.profit
    print('PnL TOTAL: ' + str(round(pnl_total,2)))
else:
    print('Sin deals')
mt5.shutdown()
