# -*- coding: utf-8 -*-
# ================================================================
# SEGURO.PY v2 — el plan diario, convertido en reglas que no se saltan
#
# Antes de operar:
#   python seguro.py plan                  -> tendencia D1/H1 de los 5 instrumentos
#   python seguro.py plan oro buy btc sell -> fija el plan de hoy (max 2, con direccion)
#
# Durante:
#   python seguro.py setup oro             -> revisa tu entrada: squeeze M1 + flujo 5 min
#   python seguro.py oro buy               -> orden con todas las reglas (riesgo 1%)
#   python seguro.py oro buy 2             -> riesgo 2%
#   python seguro.py breakeven             -> stop a la entrada si ya gana 1R
#
# Siempre:
#   python seguro.py estado                -> meta, limite, margen, si puedes operar
#   python seguro.py cerrar                -> cierra todo
#
# Cada orden queda anotada en C:\diversifica\diario_trading.csv
# ================================================================

import sys, os, json, csv
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
import pytz
import MetaTrader5 as mt5

MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'
UK = pytz.timezone('Europe/London')
CARPETA = 'C:/diversifica'
PLAN = os.path.join(CARPETA, 'plan_hoy.json')
DIARIO = os.path.join(CARPETA, 'diario_trading.csv')

# ---------------- REGLAS (edita aqui) ----------------
RIESGO_PCT            = 1.0     # % del capital que arriesgas por operacion
RIESGO_MAX_PCT        = 2.0     # techo absoluto
META_DIA_PCT          = 3.0     # al ganar esto en el dia, se acabo el dia
PERDIDA_MAX_DIA_PCT   = 3.0     # al perder esto en el dia, se acabo el dia
MAX_PERDIDAS_SEGUIDAS = 3
MAX_POSICIONES        = 1       # una operacion a la vez
MAX_INSTRUMENTOS      = 2       # instrumentos por dia
NIVEL_MARGEN_MIN      = 1000.0  # % de margen minimo despues de abrir
VENTANA_UK            = (13.0, 19.0)   # horas en las que se permite abrir (hora UK)
RR                    = 1.5     # take profit = 1.5 x riesgo
ATR_TF                = mt5.TIMEFRAME_M5
ATR_MULT              = 1.5     # stop = 1.5 x ATR(M5) + spread
FLUJO_MIN             = 0.55    # compradores >= 55% en los ultimos 5 min (vendedores para cortos)
EXIGIR_SETUP          = True    # sin tu setup, no hay orden

ALIAS = {'oro': 'XAUUSD', 'gold': 'XAUUSD', 'xauusd': 'XAUUSD',
         'btc': 'BTCUSD', 'bitcoin': 'BTCUSD', 'btcusd': 'BTCUSD',
         'dow': 'US30', 'us30': 'US30',
         'nasdaq': 'NAS100', 'nas': 'NAS100', 'nas100': 'NAS100',
         'brent': 'SpotBrent', 'spotbrent': 'SpotBrent'}
TODOS = ['XAUUSD', 'US30', 'NAS100', 'SpotBrent', 'BTCUSD']


# ================================================================
# UTILIDADES
# ================================================================
def conectar():
    if not mt5.initialize(MT5_PATH):
        print('No se pudo conectar a MT5'); sys.exit(1)


def hoy():
    return datetime.now(UK).date().isoformat()


def hora_uk():
    n = datetime.now(UK)
    return n.hour + n.minute / 60


def vp_lote(sim):
    i = mt5.symbol_info(sim)
    return i.trade_tick_value / i.trade_tick_size if i.trade_tick_size else 1.0


def true_range(d):
    c = d['close']
    return pd.concat([d['high'] - d['low'], (d['high'] - c.shift()).abs(), (d['low'] - c.shift()).abs()], axis=1).max(axis=1)


def atr(sim, n=14):
    d = pd.DataFrame(mt5.copy_rates_from_pos(sim, ATR_TF, 1, n + 30))
    return float(true_range(d).rolling(n).mean().iloc[-1])


def linreg_fin(y, L):
    y = np.asarray(y, float); out = np.full(len(y), np.nan)
    if len(y) < L: return out
    w = np.lib.stride_tricks.sliding_window_view(y, L)
    x = np.arange(L); xm = x.mean(); xc = x - xm
    out[L - 1:] = w.mean(1) + (w @ xc) / (xc ** 2).sum() * (L - 1 - xm)
    return out


def cerradas_hoy():
    ahora = datetime.now(UK)
    ini = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
    deals = mt5.history_deals_get(ini - timedelta(hours=3), ahora + timedelta(hours=3)) or []
    res = []
    for d in sorted(deals, key=lambda x: x.time):
        if d.entry != 1 or not d.volume: continue
        if datetime.fromtimestamp(d.time, tz=pytz.UTC).astimezone(UK).date() != ahora.date(): continue
        res.append(d.profit + d.commission + d.swap)
    return res


def situacion():
    i = mt5.account_info()
    hoy_ = cerradas_hoy()
    pnl = sum(hoy_)
    base = i.balance - pnl                 # capital al empezar el dia
    meta = base * META_DIA_PCT / 100
    limite = -base * PERDIDA_MAX_DIA_PCT / 100
    seguidas = 0
    for x in reversed(hoy_):
        if x < 0: seguidas += 1
        else: break
    bloqueos = []
    if pnl >= meta:
        bloqueos.append('META CUMPLIDA (+' + str(round(pnl, 2)) + '). Se acabo el dia.')
    if pnl <= limite:
        bloqueos.append('Perdida del dia ' + str(round(pnl, 2)) + ' alcanza el limite ' + str(round(limite, 2)))
    if seguidas >= MAX_PERDIDAS_SEGUIDAS:
        bloqueos.append(str(seguidas) + ' perdidas seguidas')
    return i, pnl, meta, limite, seguidas, bloqueos


# ================================================================
# PLAN DEL DIA
# ================================================================
def leer_plan():
    if not os.path.exists(PLAN): return None
    try:
        p = json.load(open(PLAN))
    except Exception:
        return None
    return p if p.get('fecha') == hoy() else None


def contexto(sim):
    d1 = pd.DataFrame(mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_D1, 1, 15))
    c = d1['close']; s5 = c.rolling(5).mean().iloc[-1]; s10 = c.rolling(10).mean().iloc[-1]; u = c.iloc[-1]
    d1dir = 'BUY' if (u > s5 and u > s10) else ('SELL' if (u < s5 and u < s10) else 'MIXTO')
    h1 = pd.DataFrame(mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_H1, 1, 60))
    e = h1['close'].ewm(span=20, adjust=False).mean()
    uc = h1['close'].iloc[-1]
    h1dir = 'BUY' if (uc > e.iloc[-1] and e.iloc[-1] > e.iloc[-2]) else ('SELL' if (uc < e.iloc[-1] and e.iloc[-1] < e.iloc[-2]) else 'MIXTO')
    ult = h1.tail(24)
    return d1dir, h1dir, float(ult['high'].max()), float(ult['low'].min())


def mostrar_contexto():
    print('=' * 78)
    print('ANALISIS PREVIO  ' + datetime.now(UK).strftime('%d/%m %H:%M UK'))
    print('=' * 78)
    print('INSTRUMENTO   PRECIO        D1      H1      MAX 24H      MIN 24H     LECTURA')
    print('-' * 78)
    for s in TODOS:
        if not mt5.symbol_select(s, True): continue
        d1, h1, hi, lo = contexto(s)
        p = mt5.symbol_info_tick(s).bid
        if d1 == h1 and d1 != 'MIXTO': lect = 'DIRECCION CLARA: ' + d1
        elif d1 == 'MIXTO' or h1 == 'MIXTO': lect = 'sin direccion'
        else: lect = 'D1 y H1 se contradicen'
        print(s.ljust(12) + str(round(p, 2)).rjust(10) + d1.rjust(8) + h1.rjust(8) +
              str(round(hi, 2)).rjust(13) + str(round(lo, 2)).rjust(13) + '   ' + lect)
    print('')
    print('Elige MAXIMO ' + str(MAX_INSTRUMENTOS) + ', idealmente con DIRECCION CLARA. Ejemplo:')
    print('   python seguro.py plan oro buy nasdaq sell')
    print('Si ninguno tiene direccion clara, hoy no es dia de operar. Eso tambien es un plan.')


def fijar_plan(args):
    if len(args) % 2 != 0:
        print('Formato: python seguro.py plan oro buy btc sell'); return
    plan = {}
    for k in range(0, len(args), 2):
        sim = ALIAS.get(args[k], args[k].upper()); lado = args[k + 1]
        if lado not in ('buy', 'sell'):
            print('Direccion invalida: ' + lado); return
        if not mt5.symbol_select(sim, True):
            print('Instrumento desconocido: ' + args[k]); return
        plan[sim] = lado
    if len(plan) > MAX_INSTRUMENTOS:
        print('Maximo ' + str(MAX_INSTRUMENTOS) + ' instrumentos por dia.'); return
    existente = leer_plan()
    if existente:
        print('Ya hay un plan para hoy: ' + str(existente['instrumentos']))
        if input('Reemplazarlo? (s/n): ').strip().lower() != 's':
            print('Se mantiene el plan anterior.'); return
    print('')
    for sim, lado in plan.items():
        d1, h1, _, _ = contexto(sim)
        aviso = ''
        if (lado == 'buy' and 'SELL' in (d1, h1)) or (lado == 'sell' and 'BUY' in (d1, h1)):
            aviso = '   <<< va CONTRA la tendencia (D1 ' + d1 + ', H1 ' + h1 + ')'
        print('  ' + sim.ljust(10) + lado.upper().ljust(5) + aviso)
    json.dump({'fecha': hoy(), 'instrumentos': plan, 'creado': datetime.now(UK).strftime('%H:%M')}, open(PLAN, 'w'))
    print('\nPlan de hoy guardado. Solo podras abrir estos instrumentos en estas direcciones.')


# ================================================================
# TU SETUP: squeeze M1 + flujo 5 minutos
# ================================================================
def squeeze_m1(sim, L=20):
    r = pd.DataFrame(mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_M1, 1, 150))   # solo velas cerradas
    c = r['close']
    basis = c.rolling(L).mean(); dev = 2 * c.rolling(L).std(ddof=0)
    dk = true_range(r).rolling(L).mean()
    d, k = dev.iloc[-1], dk.iloc[-1]
    punto = 'naranja' if d <= k else ('rojo' if d <= 1.5 * k else ('negro' if d <= 2 * k else 'verde'))
    hh = r['high'].rolling(L).max(); ll = r['low'].rolling(L).min()
    m = linreg_fin((c - ((hh + ll) / 2 + basis) / 2).values, L)
    m1, m0 = m[-1], m[-2]
    barra = ('aqua' if m1 > m0 else 'azul') if m1 > 0 else ('amarilla' if m1 > m0 else 'roja')
    return punto, barra


def flujo(sim):
    t_ult = mt5.symbol_info_tick(sim).time
    desde = datetime.fromtimestamp(t_ult - 600, tz=pytz.UTC)
    hasta = datetime.fromtimestamp(t_ult + 1, tz=pytz.UTC)
    tk = mt5.copy_ticks_range(sim, desde, hasta, mt5.COPY_TICKS_ALL)
    if tk is None or len(tk) < 10: return 0.5, 0.5
    df = pd.DataFrame(tk)
    dirs = np.sign(np.diff(df['bid'].values)); t = df['time'].values[1:]
    reciente = t > (t_ult - 300)

    def cuota(m):
        up = int((dirs[m] > 0).sum()); dn = int((dirs[m] < 0).sum())
        return up / (up + dn) if (up + dn) else 0.5
    return cuota(reciente), cuota(~reciente)


def evaluar_setup(sim, lado):
    punto, barra = squeeze_m1(sim)
    f_ahora, f_antes = flujo(sim)
    if lado == 'buy':
        checks = [('Punto verde (sin compresion)', punto == 'verde', punto),
                  ('Barra amarilla (venta perdiendo fuerza)', barra == 'amarilla', barra),
                  ('Compradores >= ' + str(int(FLUJO_MIN * 100)) + '% ultimos 5 min', f_ahora >= FLUJO_MIN, str(round(f_ahora * 100, 1)) + '%'),
                  ('Compradores creciendo vs 5 min antes', f_ahora > f_antes, str(round(f_antes * 100, 1)) + '% -> ' + str(round(f_ahora * 100, 1)) + '%')]
    else:
        checks = [('Punto verde (sin compresion)', punto == 'verde', punto),
                  ('Barra azul oscuro (compra perdiendo fuerza)', barra == 'azul', barra),
                  ('Vendedores >= ' + str(int(FLUJO_MIN * 100)) + '% ultimos 5 min', (1 - f_ahora) >= FLUJO_MIN, str(round((1 - f_ahora) * 100, 1)) + '%'),
                  ('Vendedores creciendo vs 5 min antes', f_ahora < f_antes, str(round((1 - f_antes) * 100, 1)) + '% -> ' + str(round((1 - f_ahora) * 100, 1)) + '%')]
    ok = all(c[1] for c in checks)
    return ok, checks, punto, barra, f_ahora


def mostrar_setup(sim, lado):
    ok, checks, *_ = evaluar_setup(sim, lado)
    print('SETUP ' + lado.upper() + ' ' + sim)
    for nombre, cumple, valor in checks:
        print('  [' + ('OK' if cumple else 'NO') + '] ' + nombre.ljust(44) + valor)
    print('  >>> ' + ('SETUP COMPLETO' if ok else 'Todavia no. Espera.'))
    return ok


def setup_cmd(nombre):
    sim = ALIAS.get(nombre, nombre.upper())
    if not mt5.symbol_select(sim, True):
        print('Instrumento desconocido: ' + nombre); return
    plan = leer_plan()
    if plan and sim in plan['instrumentos']:
        mostrar_setup(sim, plan['instrumentos'][sim])
    else:
        mostrar_setup(sim, 'buy'); print(''); mostrar_setup(sim, 'sell')


# ================================================================
# ESTADO
# ================================================================
def estado():
    i, pnl, meta, limite, seguidas, bloqueos = situacion()
    plan = leer_plan()
    print('=' * 70)
    print('ESTADO  ' + datetime.now(UK).strftime('%d/%m %H:%M UK'))
    print('=' * 70)
    print('Plan de hoy        ' + (', '.join(s + ' ' + l.upper() for s, l in plan['instrumentos'].items()) if plan else 'SIN PLAN (python seguro.py plan)'))
    print('Equity             ' + str(round(i.equity, 2)))
    print('Nivel de margen    ' + (str(round(i.margin_level, 1)) + '%' if i.margin_level else 'sin margen usado') +
          '   (minimo ' + str(int(NIVEL_MARGEN_MIN)) + '%)')
    print('')
    prog = pnl / meta * 100 if meta > 0 else 0
    print('Meta del dia       +' + str(round(meta, 2)) + '   llevas ' + str(round(pnl, 2)) + '  (' + str(round(prog)) + '%)')
    print('Limite de perdida  ' + str(round(limite, 2)))
    print('Perdidas seguidas  ' + str(seguidas) + ' de ' + str(MAX_PERDIDAS_SEGUIDAS))
    print('Riesgo por trade   ' + str(RIESGO_PCT) + '% = ' + str(round(i.equity * RIESGO_PCT / 100, 2)))
    print('Ventana            ' + str(int(VENTANA_UK[0])) + ':00 - ' + str(int(VENTANA_UK[1])) + ':00 UK')
    print('')
    pos = mt5.positions_get() or []
    print('Posiciones: ' + str(len(pos)) + ' de ' + str(MAX_POSICIONES))
    for p in pos:
        t = 'BUY ' if p.type == 0 else 'SELL'
        print('  ' + p.symbol.ljust(10) + t + ' ' + str(p.volume).ljust(5) + '@ ' + str(round(p.price_open, 2)).ljust(10) +
              '| SL ' + (str(round(p.sl, 2)) if p.sl else 'NINGUNO').ljust(10) +
              '| TP ' + (str(round(p.tp, 2)) if p.tp else 'NINGUNO').ljust(10) + '| ' + str(round(p.profit, 2)))
    print('')
    if bloqueos: print('>>> ' + ' | '.join(bloqueos))
    elif not plan: print('>>> Falta el plan del dia')
    else: print('>>> Puedes operar')


# ================================================================
# ORDEN
# ================================================================
def anotar(fila):
    nuevo = not os.path.exists(DIARIO)
    with open(DIARIO, 'a', newline='') as f:
        w = csv.writer(f)
        if nuevo:
            w.writerow(['fecha', 'hora_uk', 'instrumento', 'lado', 'lotes', 'entrada', 'sl', 'tp',
                        'riesgo_usd', 'objetivo_usd', 'punto_m1', 'barra_m1', 'flujo_compra', 'retcode'])
        w.writerow(fila)


def orden(nombre, lado, riesgo_pct):
    sim = ALIAS.get(nombre, nombre.upper())
    if not mt5.symbol_select(sim, True):
        print('Instrumento desconocido: ' + nombre); return
    if lado not in ('buy', 'sell'):
        print('La direccion debe ser buy o sell'); return
    riesgo_pct = min(riesgo_pct, RIESGO_MAX_PCT)

    # 1. reglas del dia
    i, pnl, meta, limite, seguidas, bloqueos = situacion()
    if bloqueos:
        print('BLOQUEADO: ' + ' | '.join(bloqueos)); return
    h = hora_uk()
    if not (VENTANA_UK[0] <= h < VENTANA_UK[1]):
        print('Fuera de la ventana de trading (' + str(int(VENTANA_UK[0])) + ':00-' + str(int(VENTANA_UK[1])) + ':00 UK).'); return

    # 2. plan
    plan = leer_plan()
    if not plan:
        print('No hay plan para hoy. Primero: python seguro.py plan'); return
    if sim not in plan['instrumentos']:
        print(sim + ' no esta en el plan de hoy (' + ', '.join(plan['instrumentos']) + ').'); return
    if plan['instrumentos'][sim] != lado:
        print('El plan de hoy para ' + sim + ' es ' + plan['instrumentos'][sim].upper() + ', no ' + lado.upper() + '.'); return

    # 3. una posicion a la vez
    pos = mt5.positions_get() or []
    if len(pos) >= MAX_POSICIONES:
        print('Ya tienes ' + str(len(pos)) + ' posicion abierta. Una a la vez.'); return

    # 4. tu setup
    ok, checks, punto, barra, f_ahora = evaluar_setup(sim, lado)
    for n_, c_, v_ in checks:
        print('  [' + ('OK' if c_ else 'NO') + '] ' + n_.ljust(44) + v_)
    if EXIGIR_SETUP and not ok:
        print('\nSetup incompleto. No se abre. Vuelve a mirar con: python seguro.py setup ' + nombre); return

    # 5. tamano: el menor entre el que permite el riesgo y el que permite el margen
    inf = mt5.symbol_info(sim); t = mt5.symbol_info_tick(sim)
    spread = t.ask - t.bid
    dist = atr(sim) * ATR_MULT + spread
    vp = vp_lote(sim)
    riesgo_usd = i.equity * riesgo_pct / 100
    lotes_riesgo = riesgo_usd / (dist * vp)
    tipo = mt5.ORDER_TYPE_BUY if lado == 'buy' else mt5.ORDER_TYPE_SELL
    precio = t.ask if lado == 'buy' else t.bid
    m_lote = mt5.order_calc_margin(tipo, sim, 1.0, precio) or 0
    margen_max = i.equity * 100 / NIVEL_MARGEN_MIN - i.margin
    lotes_margen = margen_max / m_lote if m_lote else 0
    paso = inf.volume_step
    lotes = int(min(lotes_riesgo, lotes_margen, inf.volume_max) / paso) * paso
    lotes = round(lotes, 2)
    if lotes < inf.volume_min:
        motivo = ('el margen minimo del ' + str(int(NIVEL_MARGEN_MIN)) + '%') if lotes_margen < lotes_riesgo \
            else ('tu riesgo de ' + str(round(riesgo_usd, 2)) + ' USD')
        print('\nNo cabe ni el lote minimo con ' + motivo + '. No se opera.'); return

    if lado == 'buy': sl = precio - dist; tp = precio + dist * RR
    else:             sl = precio + dist; tp = precio - dist * RR
    sl = round(sl, inf.digits); tp = round(tp, inf.digits)
    perdida = abs(precio - sl) * vp * lotes
    ganancia = abs(tp - precio) * vp * lotes
    margen = (mt5.order_calc_margin(tipo, sim, lotes, precio) or 0)
    nivel = i.equity / (i.margin + margen) * 100 if (i.margin + margen) else 0

    print('')
    print('=' * 70)
    print('PLAN  ' + lado.upper() + ' ' + sim)
    print('=' * 70)
    print('Lotes        ' + str(lotes))
    print('Entrada      ' + str(round(precio, inf.digits)))
    print('Stop loss    ' + str(sl) + '   ->  -' + str(round(perdida, 2)) + ' USD')
    print('Take profit  ' + str(tp) + '   ->  +' + str(round(ganancia, 2)) + ' USD')
    print('Margen       ' + str(round(margen, 2)) + '   | nivel despues ' + str(round(nivel, 1)) + '%')
    print('Hoy          ' + str(round(pnl, 2)) + ' de +' + str(round(meta, 2)) + ' | limite ' + str(round(limite, 2)))
    print('')
    if input('Confirmar? (s/n): ').strip().lower() != 's':
        print('Cancelado.'); return

    req = {'action': mt5.TRADE_ACTION_DEAL, 'symbol': sim, 'volume': lotes, 'type': tipo,
           'price': precio, 'sl': sl, 'tp': tp, 'deviation': 30, 'magic': 77777777,
           'comment': 'seguro v2', 'type_time': mt5.ORDER_TIME_GTC, 'type_filling': 1}
    r = mt5.order_send(req)
    print('Retcode: ' + str(r.retcode) + ' | ' + r.comment)
    ahora = datetime.now(UK)
    anotar([ahora.date().isoformat(), ahora.strftime('%H:%M'), sim, lado, lotes, round(precio, inf.digits), sl, tp,
            round(perdida, 2), round(ganancia, 2), punto, barra, round(f_ahora, 3), r.retcode])


# ================================================================
# BREAK EVEN Y CIERRE
# ================================================================
def breakeven():
    movidas = 0
    for p in mt5.positions_get() or []:
        if not p.sl: continue
        t = mt5.symbol_info_tick(p.symbol)
        r = abs(p.price_open - p.sl); spread = t.ask - t.bid
        if p.type == 0:
            if t.bid - p.price_open < r or p.sl >= p.price_open: continue
            nuevo = p.price_open + spread
        else:
            if p.price_open - t.ask < r or p.sl <= p.price_open: continue
            nuevo = p.price_open - spread
        nuevo = round(nuevo, mt5.symbol_info(p.symbol).digits)
        res = mt5.order_send({'action': mt5.TRADE_ACTION_SLTP, 'position': p.ticket,
                              'symbol': p.symbol, 'sl': nuevo, 'tp': p.tp, 'magic': p.magic})
        print(p.symbol + ' -> stop a break even ' + str(nuevo) + ' | ' + str(res.retcode))
        movidas += 1
    if not movidas:
        print('Ninguna posicion ha avanzado 1R todavia (o ya esta en break even).')


def cerrar():
    pos = mt5.positions_get() or []
    if not pos:
        print('Sin posiciones'); return
    if input('Cerrar ' + str(len(pos)) + ' posiciones? (s/n): ').strip().lower() != 's':
        print('Cancelado.'); return
    for p in pos:
        t = mt5.symbol_info_tick(p.symbol)
        tipo = mt5.ORDER_TYPE_SELL if p.type == 0 else mt5.ORDER_TYPE_BUY
        precio = t.bid if p.type == 0 else t.ask
        r = mt5.order_send({'action': mt5.TRADE_ACTION_DEAL, 'position': p.ticket, 'symbol': p.symbol,
                            'volume': p.volume, 'type': tipo, 'price': precio, 'deviation': 30,
                            'magic': p.magic, 'type_filling': 1})
        print(p.symbol + ' ' + str(p.volume) + ' | P&L ' + str(round(p.profit, 2)) + ' | ' + str(r.retcode))


# ================================================================
if __name__ == '__main__':
    conectar()
    a = [x.lower() for x in sys.argv[1:]]
    try:
        if not a or a[0] == 'estado':
            estado()
        elif a[0] == 'plan':
            if len(a) == 1: mostrar_contexto()
            else: fijar_plan(a[1:])
        elif a[0] == 'setup' and len(a) >= 2:
            setup_cmd(a[1])
        elif a[0] == 'breakeven':
            breakeven()
        elif a[0] == 'cerrar':
            cerrar()
        elif len(a) >= 2:
            orden(a[0], a[1], float(a[2]) if len(a) > 2 else RIESGO_PCT)
        else:
            print('Uso: python seguro.py [estado | plan | plan oro buy btc sell | setup oro | oro buy [riesgo%] | breakeven | cerrar]')
    finally:
        mt5.shutdown()