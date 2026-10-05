# -*- coding: utf-8 -*-
# ================================================================
# EL BOT NOCTURNO SOBRE TU PERIODO REAL
#
#   Alerta:    ruptura agotada (la invertida: rompe el maximo -> VENDE)
#   Entrada:   orden limitada a 1,5 ATR del precio, caduca en 3 horas
#   Salida:    objetivo 1,5 ATR, stop 1,5 ATR, o 4 horas por tiempo
#   Horario:   23:00 a 11:00 UK
#   Riesgo:    1% del capital por operacion
#
# Simula la CUENTA completa desde el 7 de septiembre con 10.500 USD:
# margen, posiciones simultaneas, curva de capital y drawdown real.
# Y al final compara, dia a dia, lo que hizo el bot con lo que hiciste tu.
#
# Uso en el servidor:
#   python simulador_bot_nocturno.py 2026-09-07 10500
#   python simulador_bot_nocturno.py 2026-09-07 10500 07-11   (otra franja)
# ================================================================

import os
import sys
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import MetaTrader5 as mt5

sys.path.insert(0, r'C:\diversifica\dashboard')
import analisis as A

# --- la configuracion que salio validada en los dos semestres ---
DIST_ATR = 1.5
CADUCIDAD_MIN = 180
OBJETIVO_ATR = 1.5
STOP_ATR = 1.5
MAX_MINUTOS = 240
RIESGO = 0.01
NIVEL_MARGEN = 10.0
MAX_ABIERTAS = 3
INSTRUMENTOS = ['XAUUSD', 'NAS100', 'US30', 'SpotBrent', 'BTCUSD', 'ETHUSD']

FRANJAS = {
    '23-11': lambda h: (h >= 23) | (h < 11),
    '07-11': lambda h: (h >= 7) & (h < 11),
    '23-07': lambda h: (h >= 23) | (h < 7),
    'todo': lambda h: np.ones(len(h), bool),
}


def preparar(sim, desde):
    """Velas de 5 minutos con la alerta, el ATR y la hora de Londres."""
    with A.LOCK:
        mt5.symbol_select(sim, True)
        r = mt5.copy_rates_range(sim, mt5.TIMEFRAME_M5, desde - timedelta(days=6),
                                 datetime.now() + timedelta(days=1))
    if r is None or len(r) < 400:
        return None
    d = pd.DataFrame(r)
    d['time'] = pd.to_datetime(d['time'], unit='s')
    d = d.set_index('time').sort_index()
    i = mt5.symbol_info(sim)
    d['spr'] = d['spread'] * i.point
    d['atr'] = A.true_range(d).rolling(14).mean()
    # la alerta: ruptura de 3 horas, INVERTIDA
    d['max3h'] = d['high'].shift(1).rolling(36).max()
    d['min3h'] = d['low'].shift(1).rolling(36).min()
    d['sig'] = np.where(d['close'] > d['max3h'], -1,
                        np.where(d['close'] < d['min3h'], 1, 0))
    uk = A.a_uk(d.index)
    d['uk'] = uk
    d['hora'] = np.asarray(pd.DatetimeIndex(uk).hour)
    d['vp'] = (i.trade_tick_value / i.trade_tick_size) if i.trade_tick_size else 1.0
    d['vol_min'] = i.volume_min or 0.01
    d['vol_step'] = i.volume_step or 0.01
    return d.dropna(subset=['atr', 'max3h'])


def senales(d, sim, franja_fn, desde):
    """Las operaciones que habria hecho el bot, antes de mirar el margen."""
    c = d['close'].values; hi = d['high'].values; lo = d['low'].values
    spr = d['spr'].values; atr = d['atr'].values; sig = d['sig'].values
    hora = d['hora'].values; idx = d.index
    vp = float(d['vp'].iloc[0]); paso = float(d['vol_step'].iloc[0]); vmin = float(d['vol_min'].iloc[0])
    n = len(c)
    cad = int(CADUCIDAD_MIN / 5); mx = int(MAX_MINUTOS / 5)
    m = (sig != 0) & franja_fn(hora) & np.isfinite(atr) & (atr > 0) & (idx >= pd.Timestamp(desde))
    cand = np.flatnonzero(m)
    cand = cand[(cand > 300) & (cand < n - mx - 2)]
    out = []; ultimo = -10 ** 9; sin_llenar = 0
    for i in cand:
        if i <= ultimo: continue
        dr = int(sig[i]); a = atr[i]
        lim = c[i] - dr * DIST_ATR * a
        fin_l = min(i + 1 + cad, n)
        ll = (np.flatnonzero(lo[i + 1:fin_l] + spr[i + 1:fin_l] <= lim) if dr > 0
              else np.flatnonzero(hi[i + 1:fin_l] >= lim))
        if len(ll) == 0:
            sin_llenar += 1; ultimo = i + cad; continue
        e = i + 1 + int(ll[0]); entrada = lim
        if e + mx >= n: continue
        tp = entrada + dr * OBJETIVO_ATR * a
        sl = entrada - dr * STOP_ATR * a
        fin = min(e + mx, n)
        px_s = hi[e:fin] if dr > 0 else lo[e:fin]
        px_c = lo[e:fin] if dr > 0 else hi[e:fin]
        t_tp = (px_s >= tp) if dr > 0 else (px_s + spr[e:fin] <= tp)
        t_sl = (px_c <= sl) if dr > 0 else (px_c + spr[e:fin] >= sl)
        k_tp = int(np.argmax(t_tp)) if t_tp.any() else 10 ** 9
        k_sl = int(np.argmax(t_sl)) if t_sl.any() else 10 ** 9
        if min(k_tp, k_sl) == 10 ** 9:
            k = fin - e - 1; px = c[e + k] + (spr[e + k] if dr < 0 else 0); motivo = 'tiempo'
        elif k_tp <= k_sl:
            k = k_tp; px = tp; motivo = 'objetivo'
        else:
            k = k_sl; px = sl; motivo = 'stop'
        out.append(dict(simbolo=sim, abre=idx[e], cierra=idx[e + k], dr=dr, entrada=entrada,
                        salida=px, motivo=motivo, atr=a, spread=spr[e], vp=vp,
                        paso=paso, vol_min=vmin, riesgo_px=abs(entrada - sl),
                        minutos=(k + 1) * 5, hora=int(hora[e])))
        ultimo = e + k
    return out, sin_llenar


def cuenta(ev, capital):
    """Las ordenes compiten por el mismo margen, como en una cuenta real."""
    eq = capital; abiertas = []; filas = []; rech_margen = 0; rech_limite = 0
    for o in ev:
        vivas = []
        for p in abiertas:
            if p[0] <= o['abre']: eq += p[1]
            else: vivas.append(p)
        abiertas = vivas
        if len(abiertas) >= MAX_ABIERTAS:
            rech_limite += 1; continue
        usado = sum(p[2] for p in abiertas)
        lotes = capital * RIESGO / (o['riesgo_px'] * o['vp'])
        lotes = np.floor(lotes / o['paso'] + 1e-9) * o['paso']
        if lotes < o['vol_min']: continue
        with A.LOCK:
            m_ = mt5.order_calc_margin(mt5.ORDER_TYPE_BUY if o['dr'] > 0 else mt5.ORDER_TYPE_SELL,
                                       o['simbolo'], lotes, o['entrada']) or 0
        if usado + m_ > capital / NIVEL_MARGEN:
            rech_margen += 1; continue
        pnl = o['dr'] * (o['salida'] - o['entrada']) * o['vp'] * lotes
        coste = o['spread'] * o['vp'] * lotes
        abiertas.append((o['cierra'], pnl, m_))
        filas.append(dict(abre=o['abre'], cierra=o['cierra'], simbolo=o['simbolo'],
                          tipo='COMPRA' if o['dr'] > 0 else 'VENTA', lotes=round(lotes, 2),
                          entrada=round(o['entrada'], 3), salida=round(o['salida'], 3),
                          motivo=o['motivo'], minutos=o['minutos'], hora_uk=o['hora'],
                          pnl=round(pnl, 2), coste_spread=round(coste, 2), margen=round(m_, 2)))
    for p in abiertas: eq += p[1]
    r = pd.DataFrame(filas)
    if len(r):
        r = r.sort_values('abre').reset_index(drop=True)
        r['capital'] = (capital + r['pnl'].cumsum()).round(2)
    return r, rech_margen, rech_limite


if __name__ == '__main__':
    desde = pd.Timestamp(sys.argv[1] if len(sys.argv) > 1 else '2026-09-07')
    capital = float(sys.argv[2]) if len(sys.argv) > 2 else 10500.0
    franja = sys.argv[3] if len(sys.argv) > 3 else '23-11'
    fn = FRANJAS.get(franja, FRANJAS['23-11'])

    A.conectar()
    print('=' * 100)
    print('BOT NOCTURNO desde ' + str(desde)[:10] + ' con ' + str(capital) + ' USD | franja ' + franja)
    print('ruptura agotada · limitada 1,5 ATR · objetivo y stop 1,5 ATR · maximo ' +
          str(MAX_ABIERTAS) + ' posiciones')
    print('=' * 100)

    todas = []; sin_llenar = 0
    for s in INSTRUMENTOS:
        d = preparar(s, desde.to_pydatetime())
        if d is None:
            print('  ' + s.ljust(10) + 'sin datos'); continue
        ops, nl = senales(d, s, fn, desde)
        sin_llenar += nl
        print('  ' + s.ljust(10) + str(len(d)).rjust(6) + ' velas | ' + str(len(ops)).rjust(4) +
              ' operaciones | ' + str(nl).rjust(4) + ' ordenes sin llenar')
        todas += ops
    if not todas:
        print('\nEl bot no habria operado en este periodo.'); sys.exit(0)
    todas.sort(key=lambda x: x['abre'])

    R, rm, rl = cuenta(todas, capital)
    if len(R) == 0:
        print('\nNinguna operacion paso el filtro de margen.'); sys.exit(0)

    dias = max(R['abre'].dt.normalize().nunique(), 1)
    eqc = R['capital']; pico = eqc.cummax(); dd = ((eqc - pico) / pico * 100)
    diario = R.groupby(R['abre'].dt.normalize())['pnl'].sum()
    print('\n--- EL BOT ---')
    print('  operaciones       ' + str(len(R)) + '  (rechazadas: ' + str(rm) + ' por margen, ' +
          str(rl) + ' por limite de posiciones)')
    print('  ordenes sin llenar ' + str(sin_llenar) + '  (' +
          str(round(len(R) / max(len(R) + sin_llenar, 1) * 100, 1)) + '% de llenado)')
    print('  por dia           ' + str(round(len(R) / dias, 1)))
    print('  aciertos          ' + str(round(float((R['pnl'] > 0).mean() * 100), 1)) + '%')
    print('  resultado         ' + str(round(float(R['pnl'].sum()), 2)) + ' USD')
    print('  capital final     ' + str(round(capital + float(R['pnl'].sum()), 2)) + ' USD')
    print('  rentabilidad      ' + str(round(float(R['pnl'].sum() / capital * 100), 2)) + '%')
    print('  por operacion     ' + str(round(float(R['pnl'].mean()), 2)) + ' USD')
    print('  coste de spread   ' + str(round(float(R['coste_spread'].sum()), 2)) + ' USD')
    print('  drawdown maximo   ' + str(round(float(dd.min()), 2)) + '%')
    print('  peor operacion    ' + str(round(float(R['pnl'].min()), 2)) +
          ' | mejor ' + str(round(float(R['pnl'].max()), 2)))
    print('  peor dia          ' + str(round(float(diario.min()), 2)) +
          ' | mejor dia ' + str(round(float(diario.max()), 2)))
    print('  dias positivos    ' + str(round(float((diario > 0).mean() * 100), 1)) + '%')
    print('  duracion mediana  ' + str(int(R['minutos'].median())) + ' minutos')

    print('\n  Por instrumento:')
    g = R.groupby('simbolo').agg(ops=('pnl', 'size'), resultado=('pnl', 'sum'),
                                 media=('pnl', 'mean'),
                                 aciertos=('pnl', lambda x: round((x > 0).mean() * 100, 1)),
                                 peor=('pnl', 'min')).round(2)
    print(g.sort_values('resultado', ascending=False).to_string())

    print('\n  Como termino cada operacion:')
    print(R.groupby('motivo').agg(ops=('pnl', 'size'), resultado=('pnl', 'sum'),
                                  media=('pnl', 'mean')).round(2).to_string())

    print('\n  Por hora de Londres:')
    print(R.groupby('hora_uk').agg(ops=('pnl', 'size'), resultado=('pnl', 'sum'),
                                   media=('pnl', 'mean')).round(2).to_string())

    print('\n  Semana a semana:')
    sem = R.groupby(R['abre'].dt.to_period('W')).agg(ops=('pnl', 'size'),
                                                     resultado=('pnl', 'sum')).round(2)
    sem['acumulado'] = sem['resultado'].cumsum().round(2)
    print(sem.to_string())

    print('\n  Ultimas 12 operaciones:')
    print(R.tail(12)[['abre', 'simbolo', 'tipo', 'lotes', 'entrada', 'salida', 'motivo',
                      'minutos', 'pnl', 'capital']].to_string(index=False))

    # --- comparacion con lo que hiciste tu ---
    with A.LOCK:
        dl = mt5.history_deals_get(desde.to_pydatetime(), datetime.now() + timedelta(days=1))
    if dl:
        d_ = pd.DataFrame(list(dl), columns=dl[0]._asdict().keys())
        mias = d_[d_['entry'] == 1].copy()
        mias['uk'] = A.a_uk(pd.to_datetime(mias['time'], unit='s'))
        print('\n--- TU, EN EL MISMO PERIODO ---')
        print('  operaciones       ' + str(len(mias)))
        print('  aciertos          ' + str(round(float((mias['profit'] > 0).mean() * 100), 1)) + '%')
        print('  resultado         ' + str(round(float(mias['profit'].sum()), 2)) + ' USD')
        print('  ganancia media    ' + str(round(float(mias.loc[mias['profit'] > 0, 'profit'].mean()), 2)))
        print('  perdida media     ' + str(round(float(mias.loc[mias['profit'] < 0, 'profit'].mean()), 2)))
        print('  peor operacion    ' + str(round(float(mias['profit'].min()), 2)))
        noche = mias[(mias['uk'].dt.hour >= 23) | (mias['uk'].dt.hour < 11)]
        if len(noche):
            print('  de noche (23-11)  ' + str(len(noche)) + ' operaciones | ' +
                  str(round(float(noche['profit'].sum()), 2)) + ' USD')

    carpeta = os.environ.get('DIVERSIFICA_INFORMES', 'C:/diversifica/informes')
    os.makedirs(carpeta, exist_ok=True)
    salida = os.path.join(carpeta, 'bot_nocturno.csv')
    R.to_csv(salida, index=False)
    print('\nDetalle en ' + salida)
    print('Nota: dentro de una vela de 5 minutos no se sabe que se toco primero; si el objetivo y el')
    print('stop caen en la misma vela, se cuenta el objetivo. Con ticks el resultado seria algo menor.')
