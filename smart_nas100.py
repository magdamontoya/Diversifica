import MetaTrader5 as mt5
import pandas as pd
import time
from datetime import datetime

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')

SIMBOLO   = 'NAS100'
FILLING   = 1
LOTES_INI = 0.10
LOTES_ADD = 0.05
MAX_LOTES = 0.35

def get_rsi(rates, periodo=14):
    df = pd.DataFrame(rates)
    delta = df['close'].diff()
    gain = delta.where(delta>0,0.0).rolling(periodo).mean()
    loss = (-delta.where(delta<0,0.0)).rolling(periodo).mean()
    rsi = 100-(100/(1+gain/loss.replace(0,1e-10)))
    return round(float(rsi.iloc[-1]),1)

def get_tendencia_15m():
    rates = mt5.copy_rates_from_pos(SIMBOLO, mt5.TIMEFRAME_M15, 0, 30)
    if rates is None: return 'NEUTRO'
    df = pd.DataFrame(rates)
    df['SMA5']  = df['close'].rolling(5).mean()
    df['SMA10'] = df['close'].rolling(10).mean()
    df = df.dropna()
    r = df.iloc[-1]
    c=float(r['close']); s5=float(r['SMA5']); s10=float(r['SMA10'])
    if c>s5 and c>s10: return 'BUY'
    if c<s5 and c<s10: return 'SELL'
    return 'NEUTRO'

def get_velas_m1():
    rates = mt5.copy_rates_from_pos(SIMBOLO, mt5.TIMEFRAME_M1, 0, 5)
    if rates is None: return []
    df = pd.DataFrame(rates)
    return ['SUBE' if df.iloc[i]['close']>df.iloc[i]['open'] else 'BAJA' for i in range(len(df))]

def agregar_posicion(comentario):
    tick = mt5.symbol_info_tick(SIMBOLO)
    req = {
        'action': mt5.TRADE_ACTION_DEAL,
        'symbol': SIMBOLO,
        'volume': LOTES_ADD,
        'type': mt5.ORDER_TYPE_BUY,
        'price': tick.ask,
        'sl': 0.0,
        'tp': 0.0,
        'deviation': 20,
        'magic': 99999999,
        'comment': comentario,
        'type_time': mt5.ORDER_TIME_GTC,
        'type_filling': FILLING,
    }
    result = mt5.order_send(req)
    return result.retcode == 10009, tick.ask

# Verificar posicion existente o abrir nueva
mt5.symbol_select(SIMBOLO, True)
pos_exist = mt5.positions_get(symbol=SIMBOLO)
if pos_exist:
    entrada_orig    = float(pos_exist[0].price_open)
    ultimo_promedio = entrada_orig
    ultimo_pyramid  = entrada_orig
    lotes_exist     = sum(p.volume for p in pos_exist)
    pnl_exist       = sum(p.profit for p in pos_exist)
    print('Posicion existente @ ' + str(round(entrada_orig,2)) + ' | Lotes:' + str(lotes_exist) + ' | P&L:$' + str(round(pnl_exist,2)))
else:
    tick = mt5.symbol_info_tick(SIMBOLO)
    req_ini = {
        'action': mt5.TRADE_ACTION_DEAL,
        'symbol': SIMBOLO,
        'volume': LOTES_INI,
        'type': mt5.ORDER_TYPE_BUY,
        'price': tick.ask,
        'sl': 0.0,
        'tp': 0.0,
        'deviation': 20,
        'magic': 99999999,
        'comment': 'NAS100 inicial',
        'type_time': mt5.ORDER_TIME_GTC,
        'type_filling': FILLING,
    }
    result = mt5.order_send(req_ini)
    if result.retcode == 10009:
        entrada_orig    = tick.ask
        ultimo_promedio = entrada_orig
        ultimo_pyramid  = entrada_orig
        print('Entrada inicial NAS100 @ ' + str(round(entrada_orig,2)) + ' | ' + str(LOTES_INI) + ' lotes')
    else:
        print('Error:', result.retcode, result.comment)
        mt5.shutdown()
        exit()

print('Promedio si baja 30pts + 15m BUY')
print('Pyramid si sube 30pts + 15m BUY + RSI<80 + 2 velas SUBE')
print('Ctrl+C para detener\n')

while True:
    try:
        pos = mt5.positions_get(symbol=SIMBOLO)
        if not pos:
            print('Sin posiciones')
            break

        lotes_total = sum(p.volume for p in pos)
        pnl_total   = sum(p.profit for p in pos)

        mt5.symbol_select(SIMBOLO, True)
        tick   = mt5.symbol_info_tick(SIMBOLO)
        precio = float(tick.bid)

        tend_15m = get_tendencia_15m()
        velas    = get_velas_m1()
        rates_m1 = mt5.copy_rates_from_pos(SIMBOLO, mt5.TIMEFRAME_M1, 0, 20)
        rsi_m1   = get_rsi(rates_m1) if rates_m1 is not None else 50

        hora = datetime.now().strftime('%H:%M:%S')
        print(hora + ' | ' + str(round(precio,2)) +
              ' | 15m:' + tend_15m +
              ' | RSI:' + str(rsi_m1) +
              ' | Velas:' + ''.join(['↑' if v=='SUBE' else '↓' for v in velas]) +
              ' | Lotes:' + str(round(lotes_total,2)) +
              ' | P&L:$' + str(round(pnl_total,2)), end='\r')

        # PROMEDIO A LA BAJA
        if (precio <= ultimo_promedio - 30 and
            tend_15m == 'BUY' and
            lotes_total < MAX_LOTES):
            ok, ask = agregar_posicion('Promedio NAS100')
            if ok:
                ultimo_promedio = precio
                print('\n⬇️  PROMEDIO @ ' + str(round(ask,2)) + ' | Lotes:' + str(round(lotes_total+LOTES_ADD,2)))

        # PYRAMIDING AL ALZA
        if (precio >= ultimo_pyramid + 30 and
            tend_15m == 'BUY' and
            rsi_m1 < 80 and
            len(velas) >= 2 and velas[-1] == 'SUBE' and velas[-2] == 'SUBE' and
            lotes_total < MAX_LOTES):
            ok, ask = agregar_posicion('Pyramid NAS100')
            if ok:
                ultimo_pyramid = precio
                print('\n⬆️  PYRAMID @ ' + str(round(ask,2)) + ' | Lotes:' + str(round(lotes_total+LOTES_ADD,2)))

        time.sleep(3)

    except KeyboardInterrupt:
        print('\nDetenido')
        break

mt5.shutdown()
