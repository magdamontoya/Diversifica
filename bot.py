# ================================================================
# DIVERSIFICA â€” TRADING BOT v15
# S1: XAUUSD + US30 + NAS100
# CAMBIO vs v14: GER40 -> US30 (backtest 8 anos: +53% P&L, menor DD)
# US30 usa logica de breakout como NAS100
# Lotes base: 0.25 + compounding 40%
# gan_obj $150 | max_perd $90 | meta $300 | stop $200
# ================================================================

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import pytz
import os
import warnings
from datetime import datetime

warnings.filterwarnings('ignore')

DIR_BASE = os.path.dirname(os.path.abspath(__file__))
LOG_F    = os.path.join(DIR_BASE, 'log.txt')
MT5_PATH = "C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe"

UK_TZ = pytz.timezone('Europe/London')
ET_TZ = pytz.timezone('America/New_York')

# ================================================================
# CONFIGURACION
# ================================================================
VIX_MAX       = 25.0
MAGIC_NUMBER  = 20260608
CAPITAL_BASE  = 8_000
LOTES_BASE    =   0.3
LOTES_MAX     = 5.0
GAN_OBJ_BASE  = 150
MAX_PERD_BASE = 90
META_DIARIA   =  999999
STOP_DIARIO   = 200
PCT_COMPOUND  =  0.0

# Pepperstone: indices valen 1.0/punto (Doo Prime 10.0) -> x10 para misma exposicion
LOTES_POR_SIM = {'XAUUSD': 1.0, 'US30': 10.0, 'NAS100': 10.0}
D1_SMA_RAPIDA = 5
D1_SMA_LENTA  = 10
# ================================================================

TIMEFRAME_H1 = mt5.TIMEFRAME_H1
TIMEFRAME_D1 = mt5.TIMEFRAME_D1
BARRAS_H1    = 250
BARRAS_D1    = 60

# instrumentos que usan logica de breakout (indices americanos)
BREAKOUT = ('NAS100', 'US30')

S1 = {
    'nombre':       'S1_Intraday',
    'instrumentos': ['XAUUSD', 'US30', 'NAS100'],      # <-- GER40 reemplazado
    'sl_mult':      2.0,
    'tp_mult':      3.0,
    'max_trades':   3,
    'spreads':      {'XAUUSD': 18.0, 'US30': 2.0, 'NAS100': 1.0},
    'valor_punto':  {'XAUUSD': 100.0, 'US30': 1.0, 'NAS100': 1.0},
    'filling':      {'XAUUSD': 1, 'US30': 1, 'NAS100': 1},
}


# ================================================================
# LOGGING
# ================================================================
def log(msg):
    ahora = datetime.now(UK_TZ).strftime('%Y-%m-%d %H:%M:%S UK')
    linea = f"[{ahora}] {msg}"
    print(linea)
    try:
        with open(LOG_F, 'a', encoding='utf-8') as f:
            f.write(linea + '\n')
    except:
        pass


# ================================================================
# COMPOUND
# ================================================================
def calcular_gan_obj(balance):
    factor   = max(1.0, 1.0 + PCT_COMPOUND * (balance / CAPITAL_BASE - 1.0))
    gan_obj  = round(GAN_OBJ_BASE * factor, 0)
    max_perd = round(MAX_PERD_BASE * factor, 0)
    return gan_obj, max_perd, factor


def calcular_lotes(balance, simbolo=None):
    factor = max(1.0, 1.0 + PCT_COMPOUND * (balance / CAPITAL_BASE - 1.0))
    mult   = LOTES_POR_SIM.get(simbolo, 1.0) if simbolo else 1.0
    lotes  = round(min(LOTES_BASE * factor * mult, LOTES_MAX * mult), 2)
    return lotes


# ================================================================
# VIX
# ================================================================
def obtener_vix():
    try:
        import yfinance as yf
        df = yf.download('^VIX', period='5d', interval='1d',
                         progress=False, auto_adjust=True)
        if not df.empty:
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            return float(df['Close'].iloc[-1])
    except Exception as e:
        log(f"  Error VIX: {e}")
    return 18.0


# ================================================================
# HORARIO
# ================================================================
def es_fin_de_semana():
    return datetime.now(UK_TZ).weekday() >= 5

def es_horario_s1():
    ahora_et = datetime.now(ET_TZ)
    return 9 <= ahora_et.hour < 16 and not es_fin_de_semana()

def es_hora_cierre_s1():
    ahora_et = datetime.now(ET_TZ)
    return ahora_et.hour >= 16 and not es_fin_de_semana()

def es_antes_apertura_s1():
    ahora_et = datetime.now(ET_TZ)
    return ahora_et.hour < 9 and not es_fin_de_semana()


# ================================================================
# DATOS E INDICADORES
# ================================================================
def descargar_datos_h1(simbolo):
    mt5.symbol_select(simbolo, True)
    rates = mt5.copy_rates_from_pos(simbolo, TIMEFRAME_H1, 0, BARRAS_H1)
    if rates is None or len(rates) < 210:
        return None
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s', utc=True)
    df = df.set_index('time')
    df = df.rename(columns={'open':'Open','high':'High','low':'Low',
                             'close':'Close','tick_volume':'Volume'})
    c = df['Close']; h = df['High']; l = df['Low']
    df['SMA20']  = c.rolling(20).mean()
    df['SMA200'] = c.rolling(200).mean()
    delta = c.diff()
    gain  = delta.where(delta > 0, 0.0).rolling(14).mean()
    loss  = (-delta.where(delta < 0, 0.0)).rolling(14).mean()
    df['RSI'] = 100 - (100 / (1 + gain / loss.replace(0, 1e-10)))
    tr = pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    df['ATR'] = tr.rolling(14).mean()
    return df.dropna()


def obtener_tendencia_d1(simbolo):
    mt5.symbol_select(simbolo, True)
    rates = mt5.copy_rates_from_pos(simbolo, TIMEFRAME_D1, 0, BARRAS_D1)
    if rates is None or len(rates) < D1_SMA_LENTA + 5:
        return 'NEUTRO'
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s', utc=True)
    df = df.set_index('time')
    df = df.rename(columns={'close':'Close'})
    c = df['Close']
    df[f'SMA{D1_SMA_RAPIDA}_D1'] = c.rolling(D1_SMA_RAPIDA).mean()
    df[f'SMA{D1_SMA_LENTA}_D1']  = c.rolling(D1_SMA_LENTA).mean()
    df = df.dropna()
    if len(df) == 0: return 'NEUTRO'
    r     = df.iloc[-1]
    close = float(r['Close'])
    sma_r = float(r[f'SMA{D1_SMA_RAPIDA}_D1'])
    sma_l = float(r[f'SMA{D1_SMA_LENTA}_D1'])
    if close > sma_r and close > sma_l: return 'BUY'
    if close < sma_r and close < sma_l: return 'SELL'
    return 'NEUTRO'


# ================================================================
# SENALES
# ================================================================
def generar_senal_tendencia(df, simbolo, tendencia_d1):
    """Logica de tendencia â€” usada por XAUUSD."""
    if df is None or len(df) < 5: return 'NEUTRO'
    r       = df.iloc[-1]
    close   = float(r['Close'])
    sma20   = float(r['SMA20'])  if pd.notna(r['SMA20'])  else close
    sma200  = float(r['SMA200']) if pd.notna(r['SMA200']) else close
    rsi     = float(r['RSI'])    if pd.notna(r['RSI'])    else 50
    atr     = float(r['ATR'])    if pd.notna(r['ATR'])    else close * 0.005
    atr_pct = atr / close * 100
    if simbolo == 'XAUUSD':
        if atr_pct > 1.5 or atr_pct < 0.1: return 'NEUTRO'
    else:
        if atr_pct > 2.0: return 'NEUTRO'
    if tendencia_d1 == 'BUY':
        if close > sma20 and close > sma200 and 55 < rsi < 85: return 'BUY'
        return 'NEUTRO'
    else:
        if close < sma20 and close < sma200 and 25 < rsi < 45: return 'SELL'
        return 'NEUTRO'


def generar_senal_breakout(df, tendencia_d1):
    """Logica de ruptura del rango de 3 velas â€” NAS100 y US30."""
    if df is None or len(df) < 10: return 'NEUTRO'
    r     = df.iloc[-1]
    close = float(r['Close'])
    atr   = float(r['ATR']) if pd.notna(r['ATR']) else close * 0.005
    if atr / close * 100 > 2.0: return 'NEUTRO'
    rango_high = float(df.iloc[-4:-1]['High'].max())
    rango_low  = float(df.iloc[-4:-1]['Low'].min())
    if tendencia_d1 == 'BUY':
        if close > rango_high: return 'BUY'
        return 'NEUTRO'
    else:
        if close < rango_low: return 'SELL'
        return 'NEUTRO'


# ================================================================
# ORDENES
# ================================================================
def ejecutar_orden(simbolo, direccion, lotes, sl, tp):
    mt5.symbol_select(simbolo, True)
    tick    = mt5.symbol_info_tick(simbolo)
    if tick is None: return False
    info    = mt5.symbol_info(simbolo)
    digits  = info.digits if info else 5
    filling = S1['filling'].get(simbolo, 1)
    if direccion == 'BUY':
        precio     = tick.ask
        order_type = mt5.ORDER_TYPE_BUY
        new_sl     = round(precio - abs(precio - sl), digits)
        new_tp     = round(precio + abs(tp - precio), digits)
    else:
        precio     = tick.bid
        order_type = mt5.ORDER_TYPE_SELL
        new_sl     = round(precio + abs(sl - precio), digits)
        new_tp     = round(precio - abs(precio - tp), digits)
    request = {
        'action':       mt5.TRADE_ACTION_DEAL,
        'symbol':       simbolo,
        'volume':       float(lotes),
        'type':         order_type,
        'price':        precio,
        'sl':           new_sl,
        'tp':           new_tp,
        'deviation':    20,
        'magic':        MAGIC_NUMBER,
        'comment':      'DiversificaBot v15',
        'type_time':    mt5.ORDER_TIME_GTC,
        'type_filling': filling,
    }
    result = mt5.order_send(request)
    if result is None:
        log(f"    Error: {mt5.last_error()}")
        return False
    if result.retcode == mt5.TRADE_RETCODE_DONE:
        log(f"    OK {simbolo} {direccion} {lotes} lotes @ {precio:.5f} SL:{new_sl} TP:{new_tp}")
        return True
    else:
        log(f"    Error {result.retcode}: {result.comment}")
        return False


def cerrar_posiciones():
    posiciones = mt5.positions_get()
    if not posiciones:
        log("    Sin posiciones abiertas")
        return
    cerradas = 0
    for pos in posiciones:
        if pos.symbol not in S1['instrumentos']: continue
        if pos.magic != MAGIC_NUMBER: continue
        tick    = mt5.symbol_info_tick(pos.symbol)
        if tick is None: continue
        precio  = tick.bid if pos.type == mt5.POSITION_TYPE_BUY else tick.ask
        ot      = mt5.ORDER_TYPE_SELL if pos.type == mt5.POSITION_TYPE_BUY else mt5.ORDER_TYPE_BUY
        filling = S1['filling'].get(pos.symbol, 1)
        req = {
            'action':       mt5.TRADE_ACTION_DEAL,
            'symbol':       pos.symbol,
            'volume':       pos.volume,
            'type':         ot,
            'position':     pos.ticket,
            'price':        precio,
            'deviation':    20,
            'magic':        MAGIC_NUMBER,
            'comment':      'Cierre sesion v15',
            'type_time':    mt5.ORDER_TIME_GTC,
            'type_filling': filling,
        }
        result = mt5.order_send(req)
        if result and result.retcode == mt5.TRADE_RETCODE_DONE:
            log(f"    Cerrado: {pos.symbol} P&L:{pos.profit:.2f}")
            cerradas += 1
        else:
            log(f"    Error cerrando {pos.symbol}: {result.retcode if result else 'None'}")
    log(f"    Total cerradas: {cerradas}")


# ================================================================
# P&L REAL
# ================================================================
def obtener_pnl_real():
    hoy    = datetime.now(UK_TZ).date()
    inicio = datetime(hoy.year, hoy.month, hoy.day, tzinfo=UK_TZ)
    fin    = datetime.now(UK_TZ)
    deals  = mt5.history_deals_get(inicio, fin)
    if deals is None: return 0.0, 0, 0
    trades_cerrados = [d for d in deals if d.entry == mt5.DEAL_ENTRY_OUT]
    pnl      = sum(d.profit for d in trades_cerrados)
    trades   = len(trades_cerrados)
    perdidas = len([d for d in trades_cerrados if d.profit < 0])
    return round(pnl, 2), trades, perdidas


# ================================================================
# ANALISIS PRINCIPAL
# ================================================================
def analizar_y_operar(balance, gan_obj, max_perd, pnl_total):
    log(f"\n  Sistema: S1_Intraday")

    posiciones        = mt5.positions_get()
    simbolos_abiertos = set()
    trades_abiertos   = 0
    if posiciones:
        for pos in posiciones:
            if pos.symbol in S1['instrumentos']:
                simbolos_abiertos.add(pos.symbol)
                trades_abiertos += 1
                log(f"    Abierta: {pos.symbol} {'BUY' if pos.type==0 else 'SELL'} P&L:{pos.profit:.2f}")

    trades_disp = S1['max_trades'] - trades_abiertos
    log(f"  Posiciones:{trades_abiertos}/3 | Disponibles:{trades_disp}")
    if trades_disp <= 0:
        log("  Maximo de posiciones alcanzado")
        return

    factor_log = round(max(1.0, 1.0 + PCT_COMPOUND*(balance/CAPITAL_BASE-1.0)), 2)
    log(f"  Factor de lotaje: {factor_log}x (base:{LOTES_BASE})")

    senales = []
    for simbolo in S1['instrumentos']:
        if simbolo in simbolos_abiertos: continue
        lotes = calcular_lotes(balance, simbolo)
        df = descargar_datos_h1(simbolo)
        if df is None:
            log(f"    {simbolo}: sin datos H1")
            continue
        tendencia_d1 = obtener_tendencia_d1(simbolo)

        if simbolo in BREAKOUT:
            direccion = generar_senal_breakout(df, tendencia_d1)
        else:
            direccion = generar_senal_tendencia(df, simbolo, tendencia_d1)

        r       = df.iloc[-1]
        close   = float(r['Close'])
        atr     = float(r['ATR']) if pd.notna(r['ATR']) else close * 0.005
        atr_pct = atr / close * 100

        if simbolo in BREAKOUT:
            rango_high = float(df.iloc[-4:-1]['High'].max()) if len(df) >= 4 else close
            rango_low  = float(df.iloc[-4:-1]['Low'].min()) if len(df) >= 4 else close
            log(f"    {simbolo}: {close:.2f} | Rango3h:[{rango_low:.2f}-{rango_high:.2f}] | ATR:{atr_pct:.3f}% | D1:{tendencia_d1} | Senal:{direccion}")
        else:
            sma20  = float(r['SMA20'])  if pd.notna(r['SMA20'])  else close
            sma200 = float(r['SMA200']) if pd.notna(r['SMA200']) else close
            rsi    = float(r['RSI'])    if pd.notna(r['RSI'])    else 50
            log(f"    {simbolo}: {close:.5f} | SMA20:{sma20:.5f} SMA200:{sma200:.5f} | RSI:{rsi:.1f} | ATR:{atr_pct:.3f}% | D1:{tendencia_d1} | Senal:{direccion}")

        if direccion == 'NEUTRO': continue

        sl_dist = atr * S1['sl_mult']
        tp_dist = atr * S1['tp_mult']
        sl      = close - sl_dist if direccion == 'BUY' else close + sl_dist
        tp      = close + tp_dist if direccion == 'BUY' else close - tp_dist
        vp      = S1['valor_punto'].get(simbolo, 1.0)
        gan_est = round(tp_dist * vp * lotes, 2)
        per_est = round(sl_dist * vp * lotes, 2)
        spread  = S1['spreads'].get(simbolo, 0) * lotes

        if gan_est <= spread:
            log(f"    {simbolo}: gan_est ${gan_est:.0f} <= spread â€” skip")
            continue

        log(f"    {simbolo} {direccion} | Lotes:{lotes} | Gan:${gan_est:.0f} | Per:${per_est:.0f}")
        senales.append({'simbolo': simbolo, 'direccion': direccion,
                        'close': close, 'sl': sl, 'tp': tp, 'lotes': lotes})

    if not senales:
        log("  Sin senales activas")
        return

    ejecutadas = 0
    for s in senales[:trades_disp]:
        if ejecutar_orden(s['simbolo'], s['direccion'], s['lotes'], s['sl'], s['tp']):
            ejecutadas += 1
    log(f"  {ejecutadas} orden(es) ejecutada(s)")


# ================================================================
# MAIN
# ================================================================
def main():
    log("=" * 60)
    log("DIVERSIFICA BOT v15 â€” S1: XAUUSD + US30 + NAS100")
    log(f"Lotes base:{LOTES_BASE} | Compound:{int(PCT_COMPOUND*100)}% | meta:${META_DIARIA} | stop:${STOP_DIARIO}")
    log("=" * 60)

    if not mt5.initialize(MT5_PATH):
        log(f"MT5 error: {mt5.last_error()}")
        return

    info = mt5.account_info()
    if info is None:
        log("No se pudo obtener info de cuenta")
        mt5.shutdown()
        return

    modo = 'Demo' if info.trade_mode == 0 else 'REAL'
    log(f"Cuenta:{info.login} | Balance:${info.balance:,.2f} | {modo}")

    ahora_et = datetime.now(ET_TZ)
    ahora_uk = datetime.now(UK_TZ)
    log(f"ET:{ahora_et.strftime('%H:%M')} | UK:{ahora_uk.strftime('%H:%M')}")

    if es_hora_cierre_s1():
        log("16:00 ET â€” cerrando posiciones")
        cerrar_posiciones()
        mt5.shutdown()
        return

    if es_antes_apertura_s1():
        posiciones = mt5.positions_get()
        if posiciones:
            pos_abiertas = [p for p in posiciones if p.symbol in S1['instrumentos']]
            if pos_abiertas:
                log(f"  Overnight â€” cerrando {len(pos_abiertas)} posiciones")
                cerrar_posiciones()
        mt5.shutdown()
        return

    if es_fin_de_semana() or not es_horario_s1():
        log("Fuera de horario â€” S1: Lun-Vie 09:00-16:00 ET")
        mt5.shutdown()
        return

    balance = info.balance
    gan_obj, max_perd, factor = calcular_gan_obj(balance)
    log(f"Balance:${balance:,.2f} | Factor:{factor:.2f}x | gan_obj:${gan_obj:.0f} | max_perd:${max_perd:.0f}")
    log(f"Meta:${META_DIARIA} | Stop:${STOP_DIARIO}")

    pnl_real, trades_reales, perdidas_hoy = obtener_pnl_real()
    posiciones_check = mt5.positions_get()
    pnl_flotante = 0.0
    if posiciones_check:
        pnl_flotante = sum(p.profit for p in posiciones_check if p.symbol in S1['instrumentos'])
    pnl_total = pnl_real + pnl_flotante
    log(f"P&L cerrado:${pnl_real:.2f} | Flotante:${pnl_flotante:.2f} | Total:${pnl_total:.2f}")

    if pnl_total >= META_DIARIA:
        log("Meta diaria alcanzada â€” sin mas trades")
        mt5.shutdown()
        return
    if pnl_real <= -STOP_DIARIO:
        log("Stop diario alcanzado â€” sin mas trades")
        mt5.shutdown()
        return

    vix = obtener_vix()
    log(f"VIX:{vix:.1f} (max:{VIX_MAX})")
    if vix > VIX_MAX:
        log("VIX alto â€” no operar")
        mt5.shutdown()
        return

    try:
        analizar_y_operar(balance, gan_obj, max_perd, pnl_total)
    except Exception as e:
        log(f"Error: {e}")
        import traceback
        log(traceback.format_exc())

    mt5.shutdown()
    log("Ciclo completado\n")


if __name__ == '__main__':
    main()







