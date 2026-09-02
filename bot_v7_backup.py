# ================================================================
# DIVERSIFICA — TRADING BOT v7 WINDOWS
# Sistema 1: Conservador intraday 09:30-16:00 ET (Lun-Vie)
# Sistema 3: Crypto fin de semana 24/7 (Sab-Dom)
# Timeframe: 1H · MT5 directo · VIX filtro
# ================================================================

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import requests
import pytz
import json
import os
import time
import warnings
from datetime import datetime, timedelta

warnings.filterwarnings('ignore')

# ── Rutas
DIR_BASE = os.path.dirname(os.path.abspath(__file__))
ESTADO_F = os.path.join(DIR_BASE, 'estado.json')
VIX_F    = os.path.join(DIR_BASE, 'vix_cache.json')
LOG_F    = os.path.join(DIR_BASE, 'log.txt')
MT5_PATH = "C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe"

# ── Zonas horarias
UK_TZ  = pytz.timezone('Europe/London')
ET_TZ  = pytz.timezone('America/New_York')
UTC_TZ = pytz.utc

# ── Parametros globales
CAPITAL      = 50_000
META_DIARIA  = 1_000
STOP_DIARIO  = 400
VIX_MAX      = 25.0
MAGIC_NUMBER = 20260608
TIMEFRAME    = mt5.TIMEFRAME_H1
BARRAS       = 250

# ── Sistema 1 — Conservador intraday
S1 = {
    'nombre':       'S1_Intraday',
    'instrumentos': ['EURUSD','GBPUSD','AUDUSD','USDCHF','USDCAD','GER40','US500'],
    'gan_obj':      700,
    'max_perdida':  280,
    'sl_mult':      2.0,
    'tp_mult':      5.0,
    'max_trades':   3,
    'spreads':  {'EURUSD':7.0,'GBPUSD':9.0,'AUDUSD':8.0,'USDCHF':8.0,'USDCAD':8.0,'GER40':1.5,'US500':0.5},
    'contratos':{'EURUSD':100000,'GBPUSD':100000,'AUDUSD':100000,'USDCHF':100000,'USDCAD':100000,'GER40':1,'US500':1},
}

# ── Sistema 3 — Crypto fin de semana
S3 = {
    'nombre':       'S3_Crypto',
    'instrumentos': ['BTCUST','ETHUST'],
    'gan_obj':      300,
    'max_perdida':  120,
    'sl_mult':      2.5,
    'tp_mult':      5.0,
    'max_trades':   2,
    'spreads':  {'BTCUST':15.0,'ETHUST':1.5},
    'contratos':{'BTCUST':1,'ETHUST':1},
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
# ESTADO DIARIO
# ================================================================

def leer_estado():
    hoy = datetime.now(UK_TZ).strftime('%Y-%m-%d')
    if os.path.exists(ESTADO_F):
        try:
            with open(ESTADO_F, 'r') as f:
                e = json.load(f)
            if e.get('fecha') == hoy:
                return e
        except:
            pass
    e = {'fecha': hoy, 'trades_hoy': 0, 'ganancia_acum': 0.0, 'perdida_acum': 0.0}
    guardar_estado(e)
    return e


def guardar_estado(e):
    try:
        with open(ESTADO_F, 'w') as f:
            json.dump(e, f, indent=2)
    except:
        pass


# ================================================================
# VIX
# ================================================================

def obtener_vix():
    hoy = datetime.now(UK_TZ).strftime('%Y-%m-%d')
    if os.path.exists(VIX_F):
        try:
            with open(VIX_F, 'r') as f:
                cache = json.load(f)
            if cache.get('fecha') == hoy:
                return cache.get('vix', 18.0)
        except:
            pass
    try:
        import yfinance as yf
        df = yf.download('^VIX', period='5d', interval='1d', progress=False, auto_adjust=True)
        if not df.empty:
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            vix_val = float(df['Close'].iloc[-1])
            with open(VIX_F, 'w') as f:
                json.dump({'fecha': hoy, 'vix': round(vix_val, 2)}, f)
            return vix_val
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
    h, m = ahora_et.hour, ahora_et.minute
    inicio = (h == 9 and m >= 30) or (h >= 10)
    fin    = h < 16
    return inicio and fin and not es_fin_de_semana()


def es_hora_cierre_s1():
    ahora_et = datetime.now(ET_TZ)
    return ahora_et.hour >= 16 and not es_fin_de_semana()


def sistema_activo():
    if es_fin_de_semana():
        return S3
    elif es_horario_s1():
        return S1
    else:
        return None


# ================================================================
# DATOS E INDICADORES
# ================================================================

def descargar_datos(simbolo):
    mt5.symbol_select(simbolo, True)
    rates = mt5.copy_rates_from_pos(simbolo, TIMEFRAME, 0, BARRAS)
    if rates is None or len(rates) < 210:
        return None

    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s', utc=True)
    df = df.set_index('time')
    df = df.rename(columns={'open':'Open','high':'High','low':'Low','close':'Close','tick_volume':'Volume'})

    c   = df['Close']
    h   = df['High']
    l   = df['Low']
    vol = df['Volume'].fillna(1.0).replace(0, 1.0)

    df['SMA20']  = c.rolling(20).mean()
    df['SMA50']  = c.rolling(50).mean()
    df['SMA200'] = c.rolling(200).mean()

    delta = c.diff()
    gain  = delta.where(delta > 0, 0.0).rolling(14).mean()
    loss  = (-delta.where(delta < 0, 0.0)).rolling(14).mean()
    df['RSI'] = 100 - (100 / (1 + gain / loss.replace(0, 1e-10)))

    tr = pd.concat([h-l, (h-c.shift()).abs(), (l-c.shift()).abs()], axis=1).max(axis=1)
    df['ATR'] = tr.rolling(14).mean()

    return df.dropna()


# ================================================================
# SEÑAL
# ================================================================

def generar_senal(df, simbolo):
    if df is None or len(df) < 5:
        return 'NEUTRO'

    r      = df.iloc[-1]
    close  = float(r['Close'])
    sma20  = float(r['SMA20'])  if pd.notna(r['SMA20'])  else close
    sma50  = float(r['SMA50'])  if pd.notna(r['SMA50'])  else close
    sma200 = float(r['SMA200']) if pd.notna(r['SMA200']) else close
    rsi    = float(r['RSI'])    if pd.notna(r['RSI'])    else 50
    atr    = float(r['ATR'])    if pd.notna(r['ATR'])    else close * 0.005
    atr_pct = atr / close * 100

    atr_max = 4.0 if simbolo in ['BTCUST','ETHUST'] else 2.0
    if atr_pct > atr_max:
        return 'NEUTRO'

    if close > sma200 and close > sma50 and close > sma20 and 45 < rsi < 65:
        return 'BUY'
    if close < sma200 and close < sma50 and close < sma20 and 35 < rsi < 55:
        return 'SELL'
    return 'NEUTRO'


# ================================================================
# ORDENES
# ================================================================

def calcular_lotes(sl_dist, tp_dist, contrato, gan_obj, max_perdida):
    gpl = tp_dist * contrato
    ppl = sl_dist * contrato
    if gpl <= 0 or ppl <= 0:
        return 0.01
    lotes = min(gan_obj / gpl, max_perdida / ppl)
    return max(0.01, min(round(lotes, 2), 100.0))


def ejecutar_orden(simbolo, direccion, lotes, sl, tp):
    mt5.symbol_select(simbolo, True)
    tick = mt5.symbol_info_tick(simbolo)
    if tick is None:
        log(f"    Error: sin tick para {simbolo}")
        return False

    info   = mt5.symbol_info(simbolo)
    digits = info.digits if info else 5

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
        'comment':      'DiversificaBot v7',
        'type_time':    mt5.ORDER_TIME_GTC,
        'type_filling': mt5.ORDER_FILLING_RETURN,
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


def cerrar_posiciones_sistema(sistema):
    posiciones = mt5.positions_get()
    if not posiciones:
        return
    instr = sistema['instrumentos']
    for pos in posiciones:
        if pos.magic == MAGIC_NUMBER and pos.symbol in instr:
            tick = mt5.symbol_info_tick(pos.symbol)
            if tick is None:
                continue
            if pos.type == mt5.POSITION_TYPE_BUY:
                precio = tick.bid; ot = mt5.ORDER_TYPE_SELL
            else:
                precio = tick.ask; ot = mt5.ORDER_TYPE_BUY

            req = {
                'action':       mt5.TRADE_ACTION_DEAL,
                'symbol':       pos.symbol,
                'volume':       pos.volume,
                'type':         ot,
                'position':     pos.ticket,
                'price':        precio,
                'deviation':    20,
                'magic':        MAGIC_NUMBER,
                'comment':      'Cierre sesion v7',
                'type_time':    mt5.ORDER_TIME_GTC,
                'type_filling': mt5.ORDER_FILLING_RETURN,
            }
            result = mt5.order_send(req)
            if result and result.retcode == mt5.TRADE_RETCODE_DONE:
                log(f"    Cerrado: {pos.symbol} P&L:{pos.profit:.2f}")


# ================================================================
# P&L REAL
# ================================================================

def obtener_pnl_real():
    hoy    = datetime.now(UK_TZ).date()
    inicio = datetime(hoy.year, hoy.month, hoy.day, tzinfo=UK_TZ)
    fin    = datetime.now(UK_TZ)
    deals  = mt5.history_deals_get(inicio, fin)
    if deals is None:
        return 0.0, 0
    pnl    = sum(d.profit for d in deals if d.profit != 0)
    trades = len([d for d in deals if d.profit != 0 and d.entry == mt5.DEAL_ENTRY_OUT])
    return round(pnl, 2), trades


# ================================================================
# ANALISIS PRINCIPAL
# ================================================================

def analizar_y_operar(sistema):
    nombre = sistema['nombre']
    log(f"\n  Sistema: {nombre}")

    pnl_real, trades_reales = obtener_pnl_real()
    log(f"  P&L real hoy: ${pnl_real:.2f} | Trades cerrados: {trades_reales}")

    if pnl_real >= META_DIARIA:
        log(f"  Meta diaria alcanzada — sin mas trades hoy")
        return
    if pnl_real <= -STOP_DIARIO:
        log(f"  Stop diario alcanzado — sin mas trades hoy")
        return

    # Filtro VIX para S1
    if nombre == 'S1_Intraday':
        vix = obtener_vix()
        log(f"  VIX: {vix:.1f} (max permitido: {VIX_MAX})")
        if vix > VIX_MAX:
            log(f"  VIX alto — no operar hoy")
            return

    # Posiciones abiertas
    posiciones = mt5.positions_get()
    simbolos_abiertos = set()
    trades_abiertos   = 0
    if posiciones:
        for pos in posiciones:
            if pos.magic == MAGIC_NUMBER and pos.symbol in sistema['instrumentos']:
                simbolos_abiertos.add(pos.symbol)
                trades_abiertos += 1

    trades_disp = sistema['max_trades'] - trades_abiertos
    log(f"  Posiciones: {trades_abiertos}/{sistema['max_trades']} | Disponibles: {trades_disp}")

    if trades_disp <= 0:
        log(f"  Maximo de posiciones alcanzado")
        return

    # Buscar señales
    señales = []
    for simbolo in sistema['instrumentos']:
        if simbolo in simbolos_abiertos:
            continue

        df = descargar_datos(simbolo)
        if df is None:
            log(f"    {simbolo}: sin datos suficientes")
            continue

        direccion = generar_senal(df, simbolo)
        if direccion == 'NEUTRO':
            continue

        r      = df.iloc[-1]
        close  = float(r['Close'])
        atr    = float(r['ATR'])    if pd.notna(r['ATR'])    else close * 0.005
        sma200 = float(r['SMA200']) if pd.notna(r['SMA200']) else close
        rsi    = float(r['RSI'])    if pd.notna(r['RSI'])    else 50

        sl_dist = atr * sistema['sl_mult']
        tp_dist = atr * sistema['tp_mult']
        sl = close - sl_dist if direccion == 'BUY' else close + sl_dist
        tp = close + tp_dist if direccion == 'BUY' else close - tp_dist

        contrato = sistema['contratos'].get(simbolo, 1)
        lotes    = calcular_lotes(sl_dist, tp_dist, contrato,
                                  sistema['gan_obj'], sistema['max_perdida'])
        gan_est  = round(tp_dist * contrato * lotes, 2)
        per_est  = round(sl_dist * contrato * lotes, 2)
        spread   = sistema['spreads'].get(simbolo, 0) * lotes

        if gan_est <= spread:
            continue

        log(f"    {simbolo} {direccion} | RSI:{rsi:.1f} | "
            f"Precio:{close:.4f} SMA200:{sma200:.4f} | "
            f"Gan:${gan_est:.0f} Per:${per_est:.0f}")

        señales.append({
            'simbolo':   simbolo,
            'direccion': direccion,
            'close':     close,
            'sl':        sl,
            'tp':        tp,
            'lotes':     lotes,
        })

    if not señales:
        log("  Sin señales activas")
        return

    ejecutadas = 0
    for s in señales[:trades_disp]:
        if ejecutar_orden(s['simbolo'], s['direccion'], s['lotes'], s['sl'], s['tp']):
            ejecutadas += 1

    log(f"  {ejecutadas} orden(es) ejecutada(s)")


# ================================================================
# MAIN
# ================================================================

def main():
    log("=" * 60)
    log("DIVERSIFICA BOT v7 — S1 Intraday + S3 Crypto Weekend")
    log("=" * 60)

    if not mt5.initialize(MT5_PATH):
        log(f"MT5 no pudo inicializarse: {mt5.last_error()}")
        return

    info = mt5.account_info()
    if info is None:
        log("No se pudo obtener info de la cuenta")
        mt5.shutdown()
        return

    log(f"MT5 conectado | Cuenta:{info.login} | Balance:${info.balance:,.2f} | {'Demo' if info.trade_mode==0 else 'Real'}")

    ahora_et = datetime.now(ET_TZ)
    ahora_uk = datetime.now(UK_TZ)
    log(f"Hora ET:{ahora_et.strftime('%H:%M')} | Hora UK:{ahora_uk.strftime('%H:%M')} | {'FIN DE SEMANA' if es_fin_de_semana() else 'DIA HABIL'}")

    sistema = sistema_activo()

    if sistema is None:
        log("Fuera de horario — S1:Lun-Vie 09:30-16:00 ET | S3:Sab-Dom 24/7")
        if es_hora_cierre_s1():
            log("Cerrando posiciones S1 — fin de sesion")
            cerrar_posiciones_sistema(S1)
        mt5.shutdown()
        return

    try:
        analizar_y_operar(sistema)
    except Exception as e:
        log(f"Error: {e}")

    mt5.shutdown()
    log("Ciclo completado")


if __name__ == '__main__':
    main()