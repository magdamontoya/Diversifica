# -*- coding: utf-8 -*-
import pandas as pd
import numpy as np

FAST_LENGTH   = 10
SLOW_LENGTH   = 20
RSI_LENGTH    = 14
RSI_THRESHOLD = 30
MACD_SHORT    = 12
MACD_LONG     = 26
MACD_SIGNAL   = 9
STOCH_LENGTH  = 14
AO_FAST       = 5
AO_SLOW       = 34


def calcular_indicadores(df):
    d = df.copy()
    cols = {c.lower(): c for c in d.columns}
    c = d[cols.get('close', 'close')]
    h = d[cols.get('high', 'high')]
    l = d[cols.get('low', 'low')]

    d['fastMA'] = c.rolling(FAST_LENGTH).mean()
    d['slowMA'] = c.rolling(SLOW_LENGTH).mean()

    delta = c.diff()
    gain = delta.where(delta > 0, 0.0).rolling(RSI_LENGTH).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(RSI_LENGTH).mean()
    d['rsi'] = 100 - (100 / (1 + gain / loss.replace(0, 1e-10)))

    ema_s = c.ewm(span=MACD_SHORT, adjust=False).mean()
    ema_l = c.ewm(span=MACD_LONG, adjust=False).mean()
    d['macd'] = ema_s - ema_l
    d['macd_signal'] = d['macd'].ewm(span=MACD_SIGNAL, adjust=False).mean()

    ll = l.rolling(STOCH_LENGTH).min()
    hh = h.rolling(STOCH_LENGTH).max()
    d['stoch'] = 100 * (c - ll) / (hh - ll).replace(0, 1e-10)

    d['ao'] = c.rolling(AO_FAST).mean() - c.rolling(AO_SLOW).mean()
    return d.dropna()


def analizar_confluencia(df, nombre_tf='H1'):
    d = calcular_indicadores(df)
    if len(d) < 3:
        return None
    r = d.iloc[-1]
    rp = d.iloc[-2]

    fast, slow = float(r['fastMA']), float(r['slowMA'])
    fast_p, slow_p = float(rp['fastMA']), float(rp['slowMA'])
    rsi = float(r['rsi'])
    macd = float(r['macd'])
    sig = float(r['macd_signal'])
    stoch = float(r['stoch'])
    ao = float(r['ao'])

    cross_up = fast_p <= slow_p and fast > slow
    cross_down = fast_p >= slow_p and fast < slow

    c1b = fast > slow
    c2b = rsi > RSI_THRESHOLD
    c3b = macd > sig
    c4b = stoch > 50
    c5b = ao > 0

    c1s = fast < slow
    c2s = rsi < (100 - RSI_THRESHOLD)
    c3s = macd < sig
    c4s = stoch < 50
    c5s = ao < 0

    n_buy = sum([c1b, c2b, c3b, c4b, c5b])
    n_sell = sum([c1s, c2s, c3s, c4s, c5s])

    buy_estricto = cross_up and c2b and c3b and c4b and c5b
    sell_estricto = cross_down and c2s and c3s and c4s and c5s
    buy_flex = c1b and c2b and c3b and c4b and c5b
    sell_flex = c1s and c2s and c3s and c4s and c5s

    if buy_estricto:
        veredicto = 'BUY CRUCE CONFIRMADO'
    elif sell_estricto:
        veredicto = 'SELL CRUCE CONFIRMADO'
    elif buy_flex:
        veredicto = 'BUY alineado 5/5 (sin cruce)'
    elif sell_flex:
        veredicto = 'SELL alineado 5/5 (sin cruce)'
    elif n_buy >= 4:
        veredicto = 'BUY parcial ' + str(n_buy) + '/5'
    elif n_sell >= 4:
        veredicto = 'SELL parcial ' + str(n_sell) + '/5'
    else:
        veredicto = 'SIN CONFLUENCIA'

    return {'tf': nombre_tf, 'fastMA': round(fast,2), 'slowMA': round(slow,2),
            'rsi': round(rsi,1), 'macd': round(macd,4), 'signal': round(sig,4),
            'stoch': round(stoch,1), 'ao': round(ao,4),
            'cross_up': cross_up, 'cross_down': cross_down,
            'n_buy': n_buy, 'n_sell': n_sell, 'veredicto': veredicto,
            'c1b': c1b, 'c2b': c2b, 'c3b': c3b, 'c4b': c4b, 'c5b': c5b}


def imprimir_confluencia(res):
    if res is None:
        print('  Sin datos suficientes')
        return
    print('-' * 60)
    print('CONFLUENCIA MULTI-INDICADOR (' + res['tf'] + ')')
    print('-' * 60)
    dirma = 'ALCISTA' if res['fastMA'] > res['slowMA'] else 'BAJISTA'
    print('  MA10:  ' + str(res['fastMA']) + ' | MA20: ' + str(res['slowMA']) + ' | ' + dirma)
    if res['cross_up']:
        print('         >>> CRUCE ALCISTA en esta vela')
    if res['cross_down']:
        print('         >>> CRUCE BAJISTA en esta vela')
    print('  RSI:   ' + str(res['rsi']))
    dirmacd = 'MACD>Signal' if res['macd'] > res['signal'] else 'MACD<Signal'
    print('  MACD:  ' + str(res['macd']) + ' vs ' + str(res['signal']) + ' | ' + dirmacd)
    print('  Stoch: ' + str(res['stoch']))
    print('  AO:    ' + str(res['ao']))
    print('')
    print('  BUY: ' + str(res['n_buy']) + '/5   SELL: ' + str(res['n_sell']) + '/5')
    print('    ' + ('[X]' if res['c1b'] else '[ ]') + ' MA fast > slow')
    print('    ' + ('[X]' if res['c2b'] else '[ ]') + ' RSI > 30')
    print('    ' + ('[X]' if res['c3b'] else '[ ]') + ' MACD > Signal')
    print('    ' + ('[X]' if res['c4b'] else '[ ]') + ' Stoch > 50')
    print('    ' + ('[X]' if res['c5b'] else '[ ]') + ' AO > 0')
    print('')
    print('  >>> ' + res['veredicto'])
    print('-' * 60)


if __name__ == '__main__':
    import sys
    import MetaTrader5 as mt5
    simbolo = sys.argv[1] if len(sys.argv) > 1 else 'XAUUSD'
    mt5.initialize("C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe")
    mt5.symbol_select(simbolo, True)
    print('=' * 60)
    print('CONFLUENCIA - ' + simbolo)
    tick = mt5.symbol_info_tick(simbolo)
    print('Precio: ' + str(tick.bid))
    print('=' * 60)
    for tf_nombre, tf in [('H1', mt5.TIMEFRAME_H1), ('M5', mt5.TIMEFRAME_M5)]:
        rates = mt5.copy_rates_from_pos(simbolo, tf, 0, 120)
        if rates is None or len(rates) < 40:
            print(tf_nombre + ': sin datos')
            continue
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s', utc=True)
        df = df.set_index('time')
        imprimir_confluencia(analizar_confluencia(df, tf_nombre))
        print('')
    mt5.shutdown()
