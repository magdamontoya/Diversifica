# -*- coding: utf-8 -*-
# ================================================================
# REPLAY BOT v14 + FILTRO DELTA DE VOLUMEN
# Compara el bot actual vs versiones con filtro de flujo
# ================================================================

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import pytz

UK_TZ = pytz.timezone('Europe/London')
ET_TZ = pytz.timezone('America/New_York')
MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'

CAPITAL_BASE  = 8_000
LOTES_BASE    = 0.25
LOTES_MAX     = 5.0
PCT_COMPOUND  = 0.40
META_DIARIA   = 300
STOP_DIARIO   = 200
MAX_TRADES    = 3
SL_MULT       = 2.0
TP_MULT       = 3.0
D1_SMA_R      = 5
D1_SMA_L      = 10

INSTRUMENTOS = ['XAUUSD', 'GER40', 'NAS100']
VALOR_PUNTO  = {'XAUUSD':100.0, 'GER40':11.55, 'NAS100':10.0}
SPREADS      = {'XAUUSD':7.0,   'GER40':7.5,   'NAS100':7.0}

DESDE = datetime(2026, 8, 17, 21, 0, tzinfo=UK_TZ)
HASTA = datetime.now(UK_TZ)
CAPITAL_INICIAL = 8876.20

H1 = {}; D1 = {}; M15 = {}


def cargar():
    for sim in INSTRUMENTOS:
        mt5.symbol_select(sim, True)

        # H1 con indicadores
        r = mt5.copy_rates_range(sim, mt5.TIMEFRAME_H1, DESDE - timedelta(days=30), HASTA)
        if r is None or len(r) < 210:
            H1[sim] = None
        else:
            d = pd.DataFrame(r)
            d['time'] = pd.to_datetime(d['time'], unit='s', utc=True)
            d = d.set_index('time')
            c, h, l = d['close'], d['high'], d['low']
            d['SMA20'] = c.rolling(20).mean()
            d['SMA200'] = c.rolling(200).mean()
            dl = c.diff()
            g = dl.where(dl > 0, 0.0).rolling(14).mean()
            p = (-dl.where(dl < 0, 0.0)).rolling(14).mean()
            d['RSI'] = 100 - (100/(1 + g/p.replace(0, 1e-10)))
            tr = pd.concat([h-l, (h-c.shift()).abs(), (l-c.shift()).abs()], axis=1).max(axis=1)
            d['ATR'] = tr.rolling(14).mean()
            d['R_HIGH'] = h.shift(1).rolling(3).max()
            d['R_LOW'] = l.shift(1).rolling(3).min()
            H1[sim] = d.dropna()

        # D1 tendencia
        r = mt5.copy_rates_range(sim, mt5.TIMEFRAME_D1, DESDE - timedelta(days=90), HASTA)
        if r is None:
            D1[sim] = None
        else:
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
            D1[sim] = d.apply(cl, axis=1)

        # M15 + DELTA DE VOLUMEN
        r = mt5.copy_rates_range(sim, mt5.TIMEFRAME_M15, DESDE - timedelta(days=2), HASTA)
        if r is None or len(r) == 0:
            M15[sim] = None
        else:
            d = pd.DataFrame(r)
            d['time'] = pd.to_datetime(d['time'], unit='s', utc=True)
            d = d.set_index('time')
            # delta por vela: direccion ponderada por volumen
            rango = (d['high'] - d['low']).replace(0, 1e-10)
            d['DV'] = (d['close'] - d['open']) / rango * d['tick_volume']
            # ventanas acumuladas
            d['DV3']  = d['DV'].rolling(3).sum()
            d['DV6']  = d['DV'].rolling(6).sum()
            # aceleracion: la ventana corta vs la anterior de mismo tamano
            d['DV3_ant'] = d['DV3'].shift(3)
            d['DV_ACEL'] = d['DV3'] - d['DV3_ant']
            M15[sim] = d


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


def filtro_delta(modo, direccion, dv3, dv6, acel):
    """Devuelve True si la operacion PASA el filtro."""
    if modo == 'ninguno':
        return True

    if modo == 'signo':
        # el flujo debe ir en la direccion del trade
        if direccion == 'BUY':  return dv3 > 0
        else:                   return dv3 < 0

    if modo == 'acelerando':
        # el flujo debe ir en la direccion Y estar aumentando
        if direccion == 'BUY':  return dv3 > 0 and acel > 0
        else:                   return dv3 < 0 and acel < 0

    if modo == 'no_contra':
        # solo bloquea si el flujo va claramente EN CONTRA
        if direccion == 'BUY':  return not (dv3 < 0 and acel < 0)
        else:                   return not (dv3 > 0 and acel > 0)

    if modo == 'dos_ventanas':
        # las dos ventanas deben coincidir con la direccion
        if direccion == 'BUY':  return dv3 > 0 and dv6 > 0
        else:                   return dv3 < 0 and dv6 < 0

    return True


def correr(modo):
    disponibles = [s for s in INSTRUMENTOS if H1[s] is not None and M15[s] is not None]
    todas = sorted(set(ts for s in disponibles for ts in M15[s].index if ts >= DESDE))

    trades = []; abiertos = []; pnl_dia = {}
    capital = CAPITAL_INICIAL
    bloqueados = 0

    for ts in todas:
        dia = ts.astimezone(UK_TZ).date()
        et = ts.astimezone(ET_TZ)
        if dia not in pnl_dia: pnl_dia[dia] = 0.0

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
                t['salida'] = ts; trades.append(t)
            else:
                quedan.append(t)
        abiertos = quedan

        if et.weekday() < 5 and et.hour == 16 and et.minute < 15:
            for t in abiertos:
                df = M15[t['sim']]
                pc = float(df.loc[ts]['close']) if ts in df.index else t['precio']
                dif = (pc - t['precio']) if t['dir']=='BUY' else (t['precio'] - pc)
                t['pnl'] = round(dif * VALOR_PUNTO[t['sim']] * t['lotes'], 2)
                t['res'], t['salida'] = 'CIERRE_SESION', ts
                neto = t['pnl'] - t['spread']
                pnl_dia[dia] += neto; capital += neto
                trades.append(t)
            abiertos = []
            continue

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
            fila = df.loc[ts]
            close = float(fila['close'])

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

            # ---- FILTRO DE DELTA ----
            dv3  = float(fila['DV3'])     if pd.notna(fila['DV3'])     else 0
            dv6  = float(fila['DV6'])     if pd.notna(fila['DV6'])     else 0
            acel = float(fila['DV_ACEL']) if pd.notna(fila['DV_ACEL']) else 0
            if not filtro_delta(modo, d_, dv3, dv6, acel):
                bloqueados += 1
                continue

            sld = atr*SL_MULT; tpd = atr*TP_MULT
            sl = close - sld if d_=='BUY' else close + sld
            tp = close + tpd if d_=='BUY' else close - tpd
            vp = VALOR_PUNTO[sim]
            gan = round(tpd*vp*lotes, 2); per = round(sld*vp*lotes, 2)
            spr = SPREADS[sim]*lotes
            if gan <= spr: continue

            abiertos.append({'sim':sim, 'dir':d_, 'entrada':ts, 'salida':None,
                             'precio':close, 'sl':sl, 'tp':tp, 'lotes':lotes,
                             'gan':gan, 'per':per, 'spread':spr,
                             'res':None, 'pnl':0, 'dv3':dv3, 'acel':acel})
            sims_ab.add(sim)

    for t in abiertos:
        t['res'] = 'ABIERTO'; trades.append(t)

    cerrados = [t for t in trades if t['res'] != 'ABIERTO']
    total = sum(t['pnl'] - t['spread'] for t in cerrados)
    gan_n = len([t for t in cerrados if (t['pnl']-t['spread']) > 0])
    peor  = min([t['pnl']-t['spread'] for t in cerrados], default=0)
    return {'modo':modo, 'trades':trades, 'cerrados':cerrados,
            'total':total, 'gan':gan_n, 'bloq':bloqueados, 'peor':peor}


def main():
    if not mt5.initialize(MT5_PATH):
        print('Error MT5: ' + str(mt5.last_error())); return

    print('Cargando datos...')
    cargar()
    for s in INSTRUMENTOS:
        n = len(M15[s]) if M15[s] is not None else 0
        print('  ' + s.ljust(8) + str(n) + ' barras M15')
    print('')

    modos = ['ninguno', 'signo', 'acelerando', 'no_contra', 'dos_ventanas']
    res = [correr(m) for m in modos]

    print('=' * 82)
    print('COMPARATIVA — FILTRO DE DELTA DE VOLUMEN')
    print('=' * 82)
    print(f"{'MODO':<15} {'N':>4} {'GAN':>5} {'WR%':>7} {'BLOQ':>6} {'PEOR':>10} {'P&L':>12}")
    print('-' * 82)
    for r in res:
        n = len(r['cerrados'])
        wr = r['gan']/n*100 if n else 0
        print(f"{r['modo']:<15} {n:>4} {r['gan']:>5} {wr:>7.1f} {r['bloq']:>6} "
              f"{r['peor']:>10.2f} {r['total']:>+12.2f}")

    print('')
    print('DESCRIPCION DE MODOS:')
    print('  ninguno       — bot actual, sin filtro')
    print('  signo         — el flujo debe ir en la direccion del trade')
    print('  acelerando    — el flujo va en la direccion Y va aumentando')
    print('  no_contra     — solo bloquea si el flujo va claramente en contra')
    print('  dos_ventanas  — las ventanas de 3 y 6 velas deben coincidir')

    mejor = max(res, key=lambda x: x['total'])
    print('')
    print('=' * 82)
    print('DETALLE — MEJOR MODO: ' + mejor['modo'])
    print('=' * 82)
    print('ENTRADA       | SIM      | DIR  | DV3      | ACEL     | RES      | P&L')
    print('-' * 82)
    for t in sorted(mejor['trades'], key=lambda x: x['entrada']):
        ent = t['entrada'].astimezone(UK_TZ).strftime('%d/%m %H:%M')
        neto = round(t['pnl']-t['spread'], 2) if t['res'] != 'ABIERTO' else 0
        print(ent + ' | ' + t['sim'].ljust(8) + ' | ' + t['dir'].ljust(4) + ' | ' +
              str(int(t.get('dv3',0))).rjust(8) + ' | ' + str(int(t.get('acel',0))).rjust(8) +
              ' | ' + str(t['res']).ljust(8) + ' | ' + str(neto).rjust(8))

    mt5.shutdown()


if __name__ == '__main__':
    main()