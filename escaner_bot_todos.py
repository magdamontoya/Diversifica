# -*- coding: utf-8 -*-
# ================================================================
# ESCANER BOT v14 — TODOS LOS INSTRUMENTOS
# Corre la logica del bot sobre cada simbolo por separado
# y los ordena por resultado
# ================================================================

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import pytz

UK_TZ = pytz.timezone('Europe/London')
ET_TZ = pytz.timezone('America/New_York')
MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'

# ---- PARAMETROS ----
LOTES        = 0.2          # fijo, para comparar instrumentos en igualdad
SL_MULT      = 2.0
TP_MULT      = 3.0
D1_SMA_R     = 5
D1_SMA_L     = 10
DIAS_ATRAS   = 60           # cuanto historial usar
ATR_MAX_PCT  = 3.0          # filtro generico de volatilidad
ATR_MIN_PCT  = 0.02
MIN_TRADES   = 3            # minimo para que el resultado cuente

# Cerrar al final de sesion americana como hace el bot
CIERRE_SESION = True


def analizar(sim):
    if not mt5.symbol_select(sim, True):
        return None
    info = mt5.symbol_info(sim)
    tick = mt5.symbol_info_tick(sim)
    if info is None or tick is None or tick.bid == 0:
        return None
    if info.trade_tick_size == 0:
        return None
    vp = info.trade_tick_value / info.trade_tick_size
    if vp == 0:
        return None
    spread_abs = tick.ask - tick.bid

    hasta = datetime.now(pytz.UTC)
    desde = hasta - timedelta(days=DIAS_ATRAS)

    # H1 con indicadores
    r = mt5.copy_rates_range(sim, mt5.TIMEFRAME_H1, desde - timedelta(days=30), hasta)
    if r is None or len(r) < 250:
        return None
    h1 = pd.DataFrame(r)
    h1['time'] = pd.to_datetime(h1['time'], unit='s', utc=True)
    h1 = h1.set_index('time')
    c, h, l = h1['close'], h1['high'], h1['low']
    h1['SMA20'] = c.rolling(20).mean()
    h1['SMA200'] = c.rolling(200).mean()
    dl = c.diff()
    g = dl.where(dl > 0, 0.0).rolling(14).mean()
    p = (-dl.where(dl < 0, 0.0)).rolling(14).mean()
    h1['RSI'] = 100 - (100/(1 + g/p.replace(0, 1e-10)))
    tr = pd.concat([h-l, (h-c.shift()).abs(), (l-c.shift()).abs()], axis=1).max(axis=1)
    h1['ATR'] = tr.rolling(14).mean()
    h1 = h1.dropna()
    if len(h1) < 50:
        return None

    # D1 tendencia
    r = mt5.copy_rates_range(sim, mt5.TIMEFRAME_D1, desde - timedelta(days=90), hasta)
    if r is None or len(r) < 15:
        return None
    d1 = pd.DataFrame(r)
    d1['time'] = pd.to_datetime(d1['time'], unit='s', utc=True)
    d1 = d1.set_index('time')
    cd = d1['close']
    d1['R'] = cd.rolling(D1_SMA_R).mean()
    d1['L'] = cd.rolling(D1_SMA_L).mean()
    d1 = d1.dropna()
    if len(d1) < 5:
        return None
    def clas(row):
        if row['close'] > row['R'] and row['close'] > row['L']: return 'BUY'
        if row['close'] < row['R'] and row['close'] < row['L']: return 'SELL'
        return 'NEUTRO'
    tend_d1 = d1.apply(clas, axis=1)

    # Simulacion sobre H1
    h1s = h1[h1.index >= desde]
    if len(h1s) < 20:
        return None

    trades = []
    abierto = None

    for i in range(len(h1s)):
        ts = h1s.index[i]
        row = h1s.iloc[i]
        et = ts.astimezone(ET_TZ)
        close = float(row['close'])
        hi, lo = float(row['high']), float(row['low'])

        # gestion de la posicion abierta
        if abierto is not None:
            fin = False
            if abierto['dir'] == 'BUY':
                if lo <= abierto['sl']:
                    abierto['res'], abierto['pnl'] = 'SL', -abierto['per']; fin = True
                elif hi >= abierto['tp']:
                    abierto['res'], abierto['pnl'] = 'TP', abierto['gan']; fin = True
            else:
                if hi >= abierto['sl']:
                    abierto['res'], abierto['pnl'] = 'SL', -abierto['per']; fin = True
                elif lo <= abierto['tp']:
                    abierto['res'], abierto['pnl'] = 'TP', abierto['gan']; fin = True

            if not fin and CIERRE_SESION and et.hour >= 16:
                dif = (close - abierto['precio']) if abierto['dir']=='BUY' else (abierto['precio'] - close)
                abierto['pnl'] = dif * vp * LOTES
                abierto['res'] = 'CIERRE'
                fin = True

            if fin:
                abierto['neto'] = abierto['pnl'] - abierto['spread']
                trades.append(abierto)
                abierto = None

        if abierto is not None:
            continue
        if et.weekday() >= 5:
            continue
        if CIERRE_SESION and not (9 <= et.hour < 16):
            continue

        atr = float(row['ATR'])
        ap = atr/close*100
        if ap > ATR_MAX_PCT or ap < ATR_MIN_PCT:
            continue

        fd = tend_d1.index[tend_d1.index <= ts]
        if len(fd) == 0: continue
        tend = tend_d1.loc[fd[-1]]

        sma20 = float(row['SMA20']); sma200 = float(row['SMA200']); rsi = float(row['RSI'])
        d_ = 'NEUTRO'
        if tend == 'BUY':
            if close > sma20 and close > sma200 and 55 < rsi < 85: d_ = 'BUY'
        elif tend == 'SELL':
            if close < sma20 and close < sma200 and 25 < rsi < 45: d_ = 'SELL'
        if d_ == 'NEUTRO':
            continue

        sld = atr*SL_MULT; tpd = atr*TP_MULT
        gan = tpd*vp*LOTES; per = sld*vp*LOTES
        spr = spread_abs*vp*LOTES
        if gan <= spr*2:
            continue

        abierto = {'dir':d_, 'precio':close, 'entrada':ts,
                   'sl': close-sld if d_=='BUY' else close+sld,
                   'tp': close+tpd if d_=='BUY' else close-tpd,
                   'gan':gan, 'per':per, 'spread':spr, 'res':None, 'pnl':0}

    if len(trades) < MIN_TRADES:
        return None

    total = sum(t['neto'] for t in trades)
    gan_n = len([t for t in trades if t['neto'] > 0])
    eq = np.cumsum([t['neto'] for t in trades])
    dd = float(np.min(eq - np.maximum.accumulate(eq))) if len(eq) else 0
    peor = min(t['neto'] for t in trades)
    mejor = max(t['neto'] for t in trades)

    return {'sim':sim, 'n':len(trades), 'gan':gan_n,
            'wr': gan_n/len(trades)*100,
            'total': total, 'dd': dd, 'peor': peor, 'mejor': mejor,
            'prom': total/len(trades)}


def main():
    if not mt5.initialize(MT5_PATH):
        print('Error MT5: ' + str(mt5.last_error())); return

    todos = [s.name for s in mt5.symbols_get()]
    print('ESCANER BOT v14 — ' + str(len(todos)) + ' instrumentos')
    print('Periodo: ultimos ' + str(DIAS_ATRAS) + ' dias | Lotes fijos: ' + str(LOTES))
    print('Simulacion sobre H1, cierre al final de sesion americana')
    print('')
    print('Procesando...')

    res = []
    for i, sim in enumerate(todos):
        if i % 25 == 0 and i > 0:
            print('  ' + str(i) + '/' + str(len(todos)) + '...')
        try:
            r = analizar(sim)
            if r: res.append(r)
        except Exception:
            continue

    if not res:
        print('Sin resultados')
        mt5.shutdown(); return

    df = pd.DataFrame(res).sort_values('total', ascending=False)

    print('')
    print('=' * 86)
    print('RANKING — MEJORES 25')
    print('=' * 86)
    print(f"{'SIMBOLO':<14} {'N':>4} {'WR%':>7} {'P&L':>11} {'PROM':>9} {'PEOR':>10} {'DD':>10}")
    print('-' * 86)
    for _, r in df.head(25).iterrows():
        print(f"{r['sim']:<14} {int(r['n']):>4} {r['wr']:>7.1f} {r['total']:>+11.2f} "
              f"{r['prom']:>+9.2f} {r['peor']:>10.2f} {r['dd']:>10.2f}")

    print('')
    print('=' * 86)
    print('RANKING — PEORES 15')
    print('=' * 86)
    for _, r in df.tail(15).iterrows():
        print(f"{r['sim']:<14} {int(r['n']):>4} {r['wr']:>7.1f} {r['total']:>+11.2f} "
              f"{r['prom']:>+9.2f} {r['peor']:>10.2f} {r['dd']:>10.2f}")

    print('')
    print('=' * 86)
    print('RESUMEN GLOBAL')
    print('=' * 86)
    pos = len(df[df['total'] > 0]); neg = len(df[df['total'] <= 0])
    print('  Instrumentos analizados: ' + str(len(df)))
    print('  Rentables:               ' + str(pos) + ' (' + str(round(pos/len(df)*100,1)) + '%)')
    print('  No rentables:            ' + str(neg))
    print('  P&L medio por simbolo:   ' + str(round(df['total'].mean(), 2)))
    print('  Win rate medio:          ' + str(round(df['wr'].mean(), 1)) + '%')
    print('  Total trades simulados:  ' + str(int(df['n'].sum())))
    print('')
    print('  Los que ya opera el bot:')
    for s in ['XAUUSD', 'GER40', 'NAS100']:
        f = df[df['sim'] == s]
        if len(f):
            r = f.iloc[0]
            pos_rank = list(df['sim']).index(s) + 1
            print('    ' + s.ljust(8) + ' puesto ' + str(pos_rank) + '/' + str(len(df)) +
                  ' | P&L ' + str(round(r['total'],2)) + ' | WR ' + str(round(r['wr'],1)) + '%')

    mt5.shutdown()


if __name__ == '__main__':
    main()