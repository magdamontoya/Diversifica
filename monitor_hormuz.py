import requests
import time
import MetaTrader5 as mt5
from datetime import datetime, timezone, timedelta
import pytz

UK_TZ = pytz.timezone('Europe/London')
from claves import NEWSAPI_KEY

KEYWORDS = [
    'hormuz reopened', 'hormuz officially open', 'hormuz deal signed',
    'strait of hormuz reopens', 'hormuz confirmed open',
    'iran oman agreement signed', 'hormuz traffic resumed',
    'hormuz officially reopened', 'hormuz open confirmed',
    'strait reopened', 'hormuz open today'
]

def ejecutar_sell():
    mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')
    for sim, filling in [('SpotBrent', 0), ('SpotCrude', 0)]:
        mt5.symbol_select(sim, True)
        tick = mt5.symbol_info_tick(sim)
        req = {
            'action': mt5.TRADE_ACTION_DEAL,
            'symbol': sim,
            'volume': 0.5,
            'type': mt5.ORDER_TYPE_SELL,
            'price': tick.bid,
            'sl': 0.0, 'tp': 0.0,
            'deviation': 20,
            'magic': 99999999,
            'comment': 'AUTO SELL Hormuz',
            'type_time': mt5.ORDER_TIME_GTC,
            'type_filling': filling,
        }
        result = mt5.order_send(req)
        print('ORDEN ' + sim + ' @ ' + str(round(tick.bid,3)) + ' Retcode:' + str(result.retcode))
    mt5.shutdown()

print('MONITOR HORMUZ - AUTO SELL PETROLEO')
print('Lotes: 0.5 XBRUSD + 0.5 XTIUSD | Sin SL/TP')
print('Solo noticias de menos de 2 horas')
print('Ctrl+C para detener')
print()

ejecutado = False
alertados = set()

while True:
    try:
        r = requests.get('https://newsapi.org/v2/everything',
            params={'q': 'Hormuz Iran open strait deal signed',
                    'language': 'en', 'sortBy': 'publishedAt',
                    'pageSize': 5, 'apiKey': NEWSAPI_KEY}, timeout=10)
        data = r.json()

        if data.get('status') == 'ok' and not ejecutado:
            ahora = datetime.now(timezone.utc)
            for art in data['articles']:
                pub = art.get('publishedAt', '')
                if pub in alertados:
                    continue
                try:
                    pub_dt = datetime.fromisoformat(pub.replace('Z', '+00:00'))
                    if (ahora - pub_dt).total_seconds() > 7200:
                        continue
                except:
                    continue

                titulo = art['title'].lower()
                desc = (art.get('description') or '').lower()

                for kw in KEYWORDS:
                    if kw in titulo or kw in desc:
                        print()
                        print('!' * 60)
                        print('ACUERDO HORMUZ CONFIRMADO - EJECUTANDO SELL')
                        print(datetime.now(UK_TZ).strftime('%H:%M:%S UK'))
                        print('Titulo: ' + art['title'])
                        print('Fuente: ' + art['source']['name'])
                        print('!' * 60)
                        ejecutar_sell()
                        ejecutado = True
                        alertados.add(pub)
                        break

        if ejecutado:
            print('Ordenes ejecutadas - deteniendo monitor')
            break

        hora = datetime.now(UK_TZ).strftime('%H:%M:%S')
        print(hora + ' | Monitoreando... sin acuerdo confirmado', end='\r')
        time.sleep(60)

    except KeyboardInterrupt:
        print('\nDetenido')
        break
    except Exception as e:
        print('\nError: ' + str(e))
        time.sleep(60)

