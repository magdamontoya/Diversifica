# -*- coding: utf-8 -*-
# ================================================================
# SIMULADOR DEL BOT — "que habria hecho el bot desde que empezaste"
#
# Reproduce, ciclo a ciclo, la ultima version del bot con los datos reales
# de tu broker, desde la fecha que le digas (por defecto, tu primera
# operacion en Pepperstone) hasta hoy, y lo compara con lo que hiciste tu.
#
# Reglas simuladas (las que pasaron la validacion):
#   - Instrumentos: oro (tendencia H1), Nasdaq y US30 (ruptura de 3 horas)
#   - Solo si la tendencia diaria y la horaria coinciden (plan del dia)
#   - Ventana 10:00-22:00 UK, cierre de todo a las 22:00
#   - Entrada con ORDEN LIMITADA en el nodo de volumen (valida 3 horas)
#   - Una posicion a la vez | riesgo 1% | margen minimo 1000%
#   - Stop 2 ATR H1 | objetivo 3 ATR H1 | perdida diaria maxima 3%
#
# Uso:  python C:\diversifica\simulador_bot.py
#       python C:\diversifica\simulador_bot.py 2026-09-01 10500
# ================================================================

import sys, os
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import pytz
import MetaTrader5 as mt5

sys.path.insert(0, 'C:/diversifica/dashboard')
import analisis as A

UK = A.UK
H7 = pd.Timedelta(hours=7)
SALIDA = 'C:/diversifica/informes'

CFG = dict(instrumentos=('XAUUSD', 'NAS100', 'US30'),
           logica={'XAUUSD': 'tendencia', 'NAS100': 'ruptura', 'US30': 'ruptura'},
           riesgo=0.01, sl=2.0, tp=3.0, ventana=(10.0, 22.0), max_pos=1,
           entrada='nivel', validez=36, dist_nivel=1.5, margen_min=10.0,
           perdida_dia=0.03, meta_dia=None)


def velas_desde(sim, tf, desde, extra_dias=40):
    """Todas las velas desde una fecha (con margen para calentar indicadores)."""
    ini = desde - timedelta(days=extra_dias)
    with A.LOCK:
        mt5.symbol_select(sim, True)
        r = mt5.copy_rates_range(sim, A.TF[tf], ini.replace(tzinfo=pytz.UTC),
                                 datetime.now(pytz.UTC) + timedelta(days=1))
    if r is None or len(r) == 0:
        return pd.DataFrame()
    d = pd.DataFrame(r)
    d['time'] = pd.to_datetime(d['time'], unit='s')
    return d.set_index('time').sort_index()


def construir(sim, desde):
    m5 = velas_desde(sim, 'M5', desde); m15 = velas_desde(sim, 'M15', desde)
    h1 = velas_desde(sim, 'H1', desde); d1 = velas_desde(sim, 'D1', desde, 120)
    if len(m5) < 500 or len(h1) < 60:
        return pd.DataFrame()
    F = m5.copy()
    F['spr'] = F['spread'] * mt5.symbol_info(sim).point

    def alinear(src, cols):
        return src[cols].shift(1).reindex(F.index, method='ffill')

    c = h1['close']
    h1['sma20'] = c.rolling(20).mean(); h1['sma200'] = c.rolling(200).mean()
    dl = c.diff()
    g = dl.where(dl > 0, 0.0).rolling(14).mean(); p = (-dl.where(dl < 0, 0.0)).rolling(14).mean()
    h1['rsi'] = 100 - (100 / (1 + g / p.replace(0, 1e-10)))
    h1['atr'] = A.true_range(h1).rolling(14).mean()
    h1['rh'] = h1['high'].shift(1).rolling(3).max(); h1['rl'] = h1['low'].shift(1).rolling(3).min()
    h1['ema20'] = c.ewm(span=20, adjust=False).mean()
    h1['dir'] = np.select([(c > h1['ema20']) & (h1['ema20'] > h1['ema20'].shift()),
                           (c < h1['ema20']) & (h1['ema20'] < h1['ema20'].shift())], [1.0, -1.0], 0.0)
    X = alinear(h1, ['close', 'sma20', 'sma200', 'rsi', 'atr', 'rh', 'rl', 'dir'])
    for k in X.columns: F['h1_' + k] = X[k].values
    d1['s5'] = d1['close'].rolling(5).mean(); d1['s10'] = d1['close'].rolling(10).mean()
    d1['dir'] = np.select([(d1['close'] > d1['s5']) & (d1['close'] > d1['s10']),
                           (d1['close'] < d1['s5']) & (d1['close'] < d1['s10'])], [1.0, -1.0], 0.0)
    F['d1_dir'] = alinear(d1, ['dir'])['dir'].fillna(0).values
    F['plan'] = np.where((F['d1_dir'] == F['h1_dir']) & (F['d1_dir'] != 0), F['d1_dir'], 0)
    P = A.perfil  # perfil de volumen de 4 horas, recalculado cada 30 minutos
    sop = np.full(len(F), np.nan); res = np.full(len(F), np.nan)
    paso = A.INSTRUMENTOS[sim]['paso_m5']
    for fin in range(48, len(F), 6):
        pf, _ = P(F.iloc[fin - 48:fin], paso)
        if len(pf) == 0: continue
        cc = F['close'].values[fin - 1]
        b = pf[(pf['fuerza'] >= 50) & (pf['neto'] > 0) & (pf['nivel'] <= cc)]
        s_ = pf[(pf['fuerza'] >= 50) & (pf['neto'] < 0) & (pf['nivel'] >= cc)]
        ii = np.arange(fin, min(fin + 6, len(F)))
        if len(b): sop[ii] = float(b['nivel'].max())
        if len(s_): res[ii] = float(s_['nivel'].min())
    F['sop'] = sop; F['resis'] = res
    uk = A.a_uk(F.index)
    F['uk_h'] = np.asarray(uk.hour + uk.minute / 60, dtype=float)
    F['uk_dia'] = uk.normalize()
    F['uk'] = uk
    return F.dropna(subset=['h1_atr'])


def senal(F, sim):
    close = F['h1_close']; atr = F['h1_atr']; atrp = atr / close * 100; d1 = F['d1_dir']
    if CFG['logica'][sim] == 'ruptura':
        ok = atrp <= 2.0
        L = (d1 == 1) & (close > F['h1_rh']); C = (d1 == -1) & (close < F['h1_rl'])
    else:
        ok = ((atrp > 0.1) & (atrp < 1.5)) if sim == 'XAUUSD' else (atrp <= 2.0)
        L = (d1 == 1) & (close > F['h1_sma20']) & (close > F['h1_sma200']) & (F['h1_rsi'] > 55) & (F['h1_rsi'] < 85)
        C = (d1 == -1) & (close < F['h1_sma20']) & (close < F['h1_sma200']) & (F['h1_rsi'] > 25) & (F['h1_rsi'] < 45)
    sig = np.where(ok & L, 1, np.where(ok & C, -1, 0))
    return np.where(sig == F['plan'].values, sig, 0).astype(int)     # solo con la direccion del dia


def simular(DATOS, capital):
    ARR = {s: {k: F[c].values for k, c in [('o', 'open'), ('h', 'high'), ('l', 'low'), ('c', 'close'),
                                           ('sp', 'spr'), ('atr', 'h1_atr'), ('sop', 'sop'), ('res', 'resis')]}
               | {'t': F.index.values, 'uk_h': F['uk_h'].values, 'dia': F['uk_dia'].values,
                  'sig': senal(F, s)} for s, F in DATOS.items()}
    # ciclos de 15 minutos dentro de la ventana
    todos = sorted(set(np.concatenate([ARR[s]['t'] for s in ARR])))
    eq = capital; pos = {}; pend = {}; filas = []; dia = None
    eq_ini = eq; cerr = 0.0; parado = False
    idx = {s: 0 for s in ARR}
    for t in todos:
        for s in ARR:
            A_ = ARR[s]
            k = int(np.searchsorted(A_['t'], t))
            if k >= len(A_['t']) or A_['t'][k] != t: continue
            uh = A_['uk_h'][k]; d = A_['dia'][k]
            if d != dia:
                dia = d; eq_ini = eq; cerr = 0.0; parado = False
            # gestionar posicion abierta
            if s in pos:
                p = pos[s]
                cerrada = None
                if p['dr'] > 0:
                    if A_['l'][k] <= p['sl']: cerrada = (min(p['sl'], A_['o'][k]), 'stop')
                    elif A_['h'][k] >= p['tp']: cerrada = (p['tp'], 'objetivo')
                else:
                    if A_['h'][k] + A_['sp'][k] >= p['sl']: cerrada = (max(p['sl'], A_['o'][k] + A_['sp'][k]), 'stop')
                    elif A_['l'][k] + A_['sp'][k] <= p['tp']: cerrada = (p['tp'], 'objetivo')
                if cerrada is None and uh >= CFG['ventana'][1]:
                    cerrada = (A_['c'][k] + (A_['sp'][k] if p['dr'] < 0 else 0), 'cierre 22h')
                if cerrada:
                    px, motivo = cerrada
                    vp = A.vp_lote(s) if hasattr(A, 'vp_lote') else 1.0
                    pnl = p['dr'] * (px - p['ent']) * p['vp'] * p['lotes']
                    eq += pnl; cerr += pnl
                    filas.append(dict(abierta=p['t'], cerrada=A_['t'][k], simbolo=s,
                                      tipo='COMPRA' if p['dr'] > 0 else 'VENTA', lotes=p['lotes'],
                                      entrada=round(p['ent'], 3), salida=round(px, 3), motivo=motivo,
                                      minutos=int((A_['t'][k] - p['t']) / np.timedelta64(1, 'm')),
                                      pnl=round(pnl, 2), equity=round(eq, 2), R=round(p['dr'] * (px - p['ent']) / p['dist'], 2)))
                    del pos[s]
                    if cerr <= -CFG['perdida_dia'] * eq_ini: parado = True
            # orden limitada pendiente
            if s in pend:
                o_ = pend[s]
                lleno = (A_['l'][k] + A_['sp'][k] <= o_['nivel']) if o_['dr'] > 0 else (A_['h'][k] >= o_['nivel'])
                if lleno and len(pos) == 0:
                    ent = o_['nivel']
                    pos[s] = dict(dr=o_['dr'], ent=ent, sl=ent - o_['dr'] * o_['dist'],
                                  tp=ent + o_['dr'] * CFG['tp'] / CFG['sl'] * o_['dist'], dist=o_['dist'],
                                  lotes=o_['lotes'], vp=o_['vp'], t=A_['t'][k])
                    del pend[s]
                elif k >= o_['expira'] or uh >= CFG['ventana'][1]:
                    del pend[s]
            # nueva senal
            if (not parado and len(pos) == 0 and len(pend) == 0 and s not in pos and s not in pend
                    and CFG['ventana'][0] <= uh < CFG['ventana'][1] and A_['sig'][k] != 0):
                dr = int(A_['sig'][k]); atr = A_['atr'][k]
                if not np.isfinite(atr) or atr <= 0: continue
                nivel = A_['sop'][k] if dr > 0 else A_['res'][k]
                if not np.isfinite(nivel): continue
                gap = dr * (A_['c'][k] - nivel)
                if gap < 0 or gap > CFG['dist_nivel'] * atr: continue
                inf = mt5.symbol_info(s)
                vp = inf.trade_tick_value / inf.trade_tick_size
                dist = CFG['sl'] * atr + A_['sp'][k]
                m_lote = mt5.order_calc_margin(mt5.ORDER_TYPE_BUY if dr > 0 else mt5.ORDER_TYPE_SELL, s, 1.0, nivel) or 0
                lotes = eq * CFG['riesgo'] / (dist * vp)
                if m_lote: lotes = min(lotes, (eq / CFG['margen_min']) / m_lote)
                lotes = np.floor(lotes / inf.volume_step + 1e-9) * inf.volume_step
                if lotes < inf.volume_min: continue
                pend[s] = dict(dr=dr, nivel=nivel, dist=dist, lotes=round(float(lotes), 2), vp=vp,
                               expira=k + CFG['validez'])
    return pd.DataFrame(filas)


def metricas(T, capital):
    if len(T) == 0: return {}
    eq = np.r_[capital, T['equity'].values]; pico = np.maximum.accumulate(eq)
    g = T.loc[T['pnl'] > 0, 'pnl']; p = T.loc[T['pnl'] < 0, 'pnl']
    return dict(operaciones=len(T), aciertos_pct=round((T['pnl'] > 0).mean() * 100, 1),
                pnl_total=round(T['pnl'].sum(), 2), capital_final=round(T['equity'].iloc[-1], 2),
                retorno_pct=round((T['equity'].iloc[-1] / capital - 1) * 100, 2),
                ganancia_media=round(g.mean(), 2) if len(g) else 0, perdida_media=round(p.mean(), 2) if len(p) else 0,
                profit_factor=round(g.sum() / -p.sum(), 2) if len(p) and p.sum() < 0 else None,
                R_medio=round(T['R'].mean(), 3), peor=round(T['pnl'].min(), 2), mejor=round(T['pnl'].max(), 2),
                dd_max_pct=round(((eq - pico) / pico).min() * 100, 2),
                minutos_mediana=int(T['minutos'].median()))


if __name__ == '__main__':
    if not A.conectar():
        print('No se pudo conectar a MT5'); sys.exit(1)
    os.makedirs(SALIDA, exist_ok=True)
    # fecha de inicio: la que pases, o tu primera operacion en la cuenta
    if len(sys.argv) > 1:
        desde = datetime.strptime(sys.argv[1], '%Y-%m-%d')
    else:
        with A.LOCK:
            deals = mt5.history_deals_get(datetime(2026, 1, 1), datetime.now() + timedelta(days=1))
        fechas = [datetime.fromtimestamp(d.time) for d in (deals or []) if d.volume]
        desde = min(fechas).replace(hour=0, minute=0, second=0, microsecond=0) if fechas else datetime(2026, 9, 1)
    capital = float(sys.argv[2]) if len(sys.argv) > 2 else None

    bal, ops, mov = A.historial(desde)
    if capital is None:
        capital = float(mov['balance_inicial'].iloc[0]) if len(mov) and 'balance_inicial' in mov else 10500.0
        if capital <= 0: capital = 10500.0
    print('=' * 92)
    print('SIMULACION DEL BOT desde ' + desde.strftime('%d/%m/%Y') + ' con ' + str(round(capital, 2)) + ' USD')
    print('=' * 92)

    DATOS = {}
    for s in CFG['instrumentos']:
        F = construir(s, desde)
        if len(F): DATOS[s] = F[F.index >= desde]
        print('  ' + s.ljust(10) + (str(len(DATOS.get(s, []))) + ' velas M5').rjust(16))
    if not DATOS:
        print('Sin datos suficientes'); sys.exit(1)

    T = simular(DATOS, capital)
    T.to_csv(os.path.join(SALIDA, 'simulacion_bot.csv'), index=False)
    m = metricas(T, capital)
    print('\n--- EL BOT ---')
    if not m:
        print('  El bot no habria abierto ninguna operacion en este periodo.')
    else:
        for k, v in m.items(): print('  ' + k.ljust(18) + str(v))
        print('\n  Por instrumento:')
        print(T.groupby('simbolo')['pnl'].agg(['count', 'sum', 'mean']).round(2).to_string())
        print('\n  Como termino cada operacion:')
        print(T.groupby('motivo')['pnl'].agg(['count', 'sum', 'mean']).round(2).to_string())
        print('\n  Ultimas 10 operaciones:')
        print(T.tail(10)[['abierta', 'simbolo', 'tipo', 'lotes', 'entrada', 'salida', 'minutos', 'pnl', 'equity']].to_string(index=False))

    print('\n--- TU, EN EL MISMO PERIODO ---')
    if len(ops) == 0:
        print('  Sin operaciones registradas.')
    else:
        g = ops.loc[ops['pnl'] > 0, 'pnl']; p = ops.loc[ops['pnl'] < 0, 'pnl']
        print('  operaciones       ' + str(len(ops)))
        print('  aciertos_pct      ' + str(round((ops['pnl'] > 0).mean() * 100, 1)))
        print('  pnl_total         ' + str(round(ops['pnl'].sum(), 2)))
        print('  ganancia_media    ' + str(round(g.mean(), 2) if len(g) else 0))
        print('  perdida_media     ' + str(round(p.mean(), 2) if len(p) else 0))
        print('  peor              ' + str(round(ops['pnl'].min(), 2)))
        print('  minutos_mediana   ' + str(int(ops['minutos'].median())))
        print('\n  Por instrumento:')
        print(ops.groupby('simbolo')['pnl'].agg(['count', 'sum', 'mean']).round(2).to_string())
    print('\nDetalle en ' + os.path.join(SALIDA, 'simulacion_bot.csv'))
    print('Nota: la simulacion usa las velas de 5 minutos de tu broker. Dentro de una vela se asume lo peor '
          '(si tocan stop y objetivo, cuenta el stop), y no incluye deslizamiento.')
    mt5.shutdown()
