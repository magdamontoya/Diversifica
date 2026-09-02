# -*- coding: utf-8 -*-
# ================================================================
# REPLAY BOT v14 — periodo desactivado
# Reproduce exactamente la logica del bot sobre datos reales
# Corre en el servidor, usa MT5 directamente
# ================================================================

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import pytz

UK_TZ = pytz.timezone('Europe/London')
ET_TZ = pytz.timezone('America/New_York')
MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'

# ---- PARAMETROS v14 (identicos a bot.py) ----
CAPITAL_BASE  = 8_000
LOTES_BASE    = 0.25
LOTES_MAX     = 5.0
PCT_COMPOUND  = 0.40
META_DIARIA   = 300
STOP_DIARIO   = 200
VIX_MAX       = 25.0
MAX_TRADES    = 3
SL_MULT       = 2.0
TP_MULT       = 3.0
D1_SMA_R      = 5
D1_SMA_L      = 10
CICLO_MIN     = 15          # el bot corre cada 15 min

INSTRUMENTOS = ['XAUUSD', 'GER40', 'NAS100']
VALOR_PUNTO  = {'XAUUSD':100.0, 'GER40':11.55, 'NAS100':10.0}
SPREADS      = {'XAUUSD':7.0,   'GER40':7.5,   'NAS100':7.0}

# ---- PERIODO: desde que se desactivo ----
DESDE = datetime(2026, 8, 17, 21, 0, tzinfo=UK_TZ)
HASTA = datetime.now(UK_TZ)

CAPITAL_INICIAL = 8876.20   # balance al desactivarlo


def indicadores_h1(sim):
    mt5.symbol_select(sim, True)
    r = mt5.copy_rates_range(sim, mt5.TIMEFRAME_H1,
                             DESDE - timedelta(days=30), HASTA)
    if r is None or len(r) < 210:
        return None
    d = pd.DataFrame(r)
    d['time'] = pd.to_datetime(d['time'], unit='s', utc=True)
    d = d.set_index('time')
    c, h, l = d['close'], d['high'], d['low']
    d['SMA20']  = c.rolling(20).mean()
    d['SMA200'] = c.rolling(200).mean()
    delta = c.diff()
    g = delta.where(delta > 0, 0.0).rolling(14).mean()
    p = (-delta.where(delta < 0, 0.0)).rolling(14).mean()
    d['RSI'] = 100 - (100/(1 + g/p.replace(0, 1e-10)))
    tr = pd.concat([h-l, (h-c.shift()).abs(), (l-c.shift()).abs()], axis=1).max(axis=1)
    d['ATR'] = tr.rolling(14).mean()
    d['R_HIGH'] = h.shift(1).rolling(3).max()
    d['R_LOW']  = l.shift(1).rolling(3).min()
    return d.dropna()


def tendencia_d1(sim):
    mt5.symbol_select(sim, True)
    r = mt5.copy_rates_range(sim, mt5.TIMEFRAME_D1,
                             DESDE - timedelta(days=90), HASTA)
    if r is None:
        return None
    d = pd.DataFrame(r)
    d['time'] = pd.to_datetime(d['time'], unit='s', utc=True)
    d = d.set_index('time')
    c = d['close']
    d['R'] = c.rolling(D1_SMA_R).mean()
    d['L'] = c.rolling(D1_SMA_L).mean()
    d = d.dropna()
    def cl(row):
        if row['close'] > row['R'] and row['close'] > row['L']: return 'BUY'
        if row['close'] < row['R'] and row['close'] < row['L']: return 'SELL'
        return 'NEUTRO'
    return d.apply(cl, axis=1)


def barras_m15(sim):
    mt5.symbol_select(sim, True)
    r = mt5.copy_rates_range(sim, mt5.TIMEFRAME_M15, DESDE, HASTA)
    if r is None or len(r) == 0:
        return None
    d = pd.DataFrame(r)
    d['time'] = pd.to_datetime(d['time'], unit='s', utc=True)
    return d.set_index('time')


def senal_tendencia(sim, close, sma20, sma200, rsi, atr, tend):
    ap = atr/close*100
    if sim == 'XAUUSD':
        if ap > 1.5 or ap < 0.1: return 'NEUTRO'
    elif sim == 'GER40':
        if ap > 2.0: return 'NEUTRO'
    if tend == 'BUY':
        if close > sma20 and close > sma200 and 55 < rsi < 85: return 'BUY'
        return 'NEUTRO'
    else:
        if close < sma20 and close < sma200 and 25 < rsi < 45: return 'SELL'
        return 'NEUTRO'


def senal_breakout(close, atr, rh, rl, tend):
    if atr/close*100 > 2.0: return 'NEUTRO'
    if tend == 'BUY':  return 'BUY'  if close > rh else 'NEUTRO'
    else:              return 'SELL' if close < rl else 'NEUTRO'


def calc_lotes(cap):
    f = max(1.0, 1.0 + PCT_COMPOUND*(cap/CAPITAL_BASE - 1.0))
    return round(min(LOTES_BASE*f, LOTES_MAX), 2)


# ================================================================
def main():
    if not mt5.initialize(MT5_PATH):
        print('Error MT5: ' + str(mt5.last_error()))
        return

    print('=' * 72)
    print('REPLAY BOT v14 — periodo desactivado')
    print('Desde: ' + DESDE.strftime('%Y-%m-%d %H:%M UK'))
    print('Hasta: ' + HASTA.strftime('%Y-%m-%d %H:%M UK'))
    print('Capital inicial: ' + str(CAPITAL_INICIAL))
    print('=' * 72)

    H1 = {}; D1 = {}; M15 = {}
    for s in INSTRUMENTOS:
        H1[s]  = indicadores_h1(s)
        D1[s]  = tendencia_d1(s)
        M15[s] = barras_m15(s)
        ok = 'OK' if (H1[s] is not None and M15[s] is not None) else 'SIN DATOS'
        n = len(M15[s]) if M15[s] is not None else 0
        print('  ' + s.ljust(8) + ok + '  (' + str(n) + ' barras M15)')

    disponibles = [s for s in INSTRUMENTOS if H1[s] is not None and M15[s] is not None]
    if not disponibles:
        print('Sin datos suficientes')
        mt5.shutdown(); return

    # timeline cada 15 min
    todas = sorted(set(ts for s in disponibles for ts in M15[s].index))
    print('')
    print('Barras a evaluar: ' + str(len(todas)))
    print('')

    trades = []; abiertos = []; pnl_dia = {}
    capital = CAPITAL_INICIAL

    for ts in todas:
        dia = ts.astimezone(UK_TZ).date()
        et  = ts.astimezone(ET_TZ)
        if dia not in pnl_dia: pnl_dia[dia] = 0.0

        # --- SL / TP ---
        quedan = []
        for t in abiertos:
            df = M15[t['sim']]
            if ts not in df.index:
                quedan.append(t); continue
            b = df.loc[ts]
            hi, lo = float(b['high']), float(b['low'])
            fin = False
            if t['dir'] == 'BUY':
                if lo <= t['sl']: t['res'], t['pnl'] = 'SL', -t['per']; fin = True
                elif hi >= t['tp']: t['res'], t['pnl'] = 'TP', t['gan']; fin = True
            else:
                if hi >= t['sl']: t['res'], t['pnl'] = 'SL', -t['per']; fin = True
                elif lo <= t['tp']: t['res'], t['pnl'] = 'TP', t['gan']; fin = True
            if fin:
                neto = t['pnl'] - t['spread']
                pnl_dia[dia] += neto; capital += neto
                t['salida'] = ts; t['precio_sal'] = t['tp'] if t['res']=='TP' else t['sl']
                trades.append(t)
            else:
                quedan.append(t)
        abiertos = quedan

        # --- cierre 16:00 ET ---
        if et.weekday() < 5 and et.hour == 16 and et.minute < 15:
            for t in abiertos:
                df = M15[t['sim']]
                pc = float(df.loc[ts]['close']) if ts in df.index else t['precio']
                dif = (pc - t['precio']) if t['dir']=='BUY' else (t['precio'] - pc)
                t['pnl'] = round(dif * VALOR_PUNTO[t['sim']] * t['lotes'], 2)
                t['res'], t['salida'], t['precio_sal'] = 'CIERRE_SESION', ts, pc
                neto = t['pnl'] - t['spread']
                pnl_dia[dia] += neto; capital += neto
                trades.append(t)
            abiertos = []
            continue

        # --- filtros de horario y limites ---
        if et.weekday() >= 5: continue
        if not (9 <= et.hour < 16): continue
        if pnl_dia[dia] >= META_DIARIA: continue
        if pnl_dia[dia] <= -STOP_DIARIO: continue

        sims_ab = {t['sim'] for t in abiertos}
        if len(sims_ab) >= MAX_TRADES: continue

        lotes = calc_lotes(capital)

        for sim in disponibles:
            if sim in sims_ab: continue
            if len(sims_ab) >= MAX_TRADES: break
            h1 = H1[sim]
            prev = h1.index[h1.index <= ts]
            if len(prev) == 0: continue
            r = h1.loc[prev[-1]]

            df = M15[sim]
            if ts not in df.index: continue
            close = float(df.loc[ts]['close'])

            if D1[sim] is None: continue
            fd = D1[sim].index[D1[sim].index <= ts]
            if len(fd) == 0: continue
            tend = D1[sim].loc[fd[-1]]

            atr = float(r['ATR'])
            if sim == 'NAS100':
                d_ = senal_breakout(close, atr, float(r['R_HIGH']), float(r['R_LOW']), tend)
            else:
                d_ = senal_tendencia(sim, close, float(r['SMA20']), float(r['SMA200']),
                                     float(r['RSI']), atr, tend)
            if d_ == 'NEUTRO': continue

            sld = atr*SL_MULT; tpd = atr*TP_MULT
            sl = close - sld if d_=='BUY' else close + sld
            tp = close + tpd if d_=='BUY' else close - tpd
            vp = VALOR_PUNTO[sim]
            gan = round(tpd*vp*lotes, 2); per = round(sld*vp*lotes, 2)
            spr = SPREADS[sim]*lotes
            if gan <= spr: continue

            abiertos.append({'sim':sim, 'dir':d_, 'entrada':ts, 'salida':None,
                             'precio':close, 'precio_sal':None, 'sl':sl, 'tp':tp,
                             'lotes':lotes, 'gan':gan, 'per':per, 'spread':spr,
                             'res':None, 'pnl':0})
            sims_ab.add(sim)

    for t in abiertos:
        t['res'] = 'ABIERTO'; trades.append(t)

    # ================= REPORTE =================
    if not trades:
        print('El bot NO habria abierto ninguna posicion en este periodo.')
        print('(las senales no se cumplieron o los filtros lo impidieron)')
        mt5.shutdown(); return

    print('=' * 72)
    print('OPERACIONES QUE HABRIA HECHO')
    print('=' * 72)
    print('ENTRADA          | SIM      | DIR  | LOTE | PRECIO   | SALIDA          | RES      | P&L')
    print('-' * 100)
    for t in sorted(trades, key=lambda x: x['entrada']):
        ent = t['entrada'].astimezone(UK_TZ).strftime('%d/%m %H:%M')
        sal = t['salida'].astimezone(UK_TZ).strftime('%d/%m %H:%M') if t['salida'] else '  ABIERTA   '
        pr  = str(round(t['precio'], 2)).ljust(8)
        neto = round(t['pnl'] - t['spread'], 2) if t['res'] != 'ABIERTO' else 0
        print(ent + ' | ' + t['sim'].ljust(8) + ' | ' + t['dir'].ljust(4) + ' | ' +
              str(t['lotes']).ljust(4) + ' | ' + pr + ' | ' + sal + ' | ' +
              str(t['res']).ljust(8) + ' | ' + str(neto).rjust(8))

    cerrados = [t for t in trades if t['res'] != 'ABIERTO']
    total = sum(t['pnl'] - t['spread'] for t in cerrados)
    gan_n = len([t for t in cerrados if (t['pnl']-t['spread']) > 0])

    print('-' * 100)
    print('')
    print('RESUMEN')
    print('  Trades cerrados:   ' + str(len(cerrados)))
    print('  Ganadores:         ' + str(gan_n) + ' / ' + str(len(cerrados)))
    if cerrados:
        print('  Win rate:          ' + str(round(gan_n/len(cerrados)*100, 1)) + '%')
    print('  P&L TOTAL:         ' + str(round(total, 2)) + ' USD')
    print('  Capital final:     ' + str(round(CAPITAL_INICIAL + total, 2)))
    print('')
    print('  POR INSTRUMENTO:')
    for s in INSTRUMENTOS:
        ds = [t for t in cerrados if t['sim'] == s]
        if not ds: continue
        p = sum(t['pnl']-t['spread'] for t in ds)
        g = len([t for t in ds if (t['pnl']-t['spread']) > 0])
        print('    ' + s.ljust(8) + str(len(ds)).rjust(3) + ' trades | ' +
              str(g) + ' ganados | ' + str(round(p,2)).rjust(9))
    print('')
    print('  POR DIA:')
    for d in sorted(pnl_dia.keys()):
        if abs(pnl_dia[d]) < 0.01: continue
        print('    ' + str(d) + '  ' + str(round(pnl_dia[d], 2)).rjust(9))

    mt5.shutdown()


if __name__ == '__main__':
    main()