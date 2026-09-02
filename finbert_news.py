# ================================================================
# DIVERSIFICA â€” FINBERT NEWS ANALYZER v3
# Mejoras:
# - Ajuste geopolitico (inversion sesgo)
# - Confirmacion precio via MT5
# - Keywords estrictos por instrumento
# - Correlacion XBRUSD hereda XTIUSD
# - Correlacion XNGUSD hereda XTIUSD/XBRUSD
# - Override D1 umbral 0.55
# - Notificaciones Telegram
# ================================================================

import json
import os
import pytz
import requests
from datetime import datetime, timedelta
from transformers import pipeline
import yfinance as yf
import pandas as pd

DIR_BASE  = os.path.dirname(os.path.abspath(__file__))
CONTEXT_F = os.path.join(DIR_BASE, 'energy_context.json')
LOG_F     = os.path.join(DIR_BASE, 'log_finbert.txt')
UK_TZ     = pytz.timezone('Europe/London')
ET_TZ     = pytz.timezone('America/New_York')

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
# CARGAR FINBERT
# ================================================================
log("Cargando FinBERT...")
try:
    finbert = pipeline(
        'text-classification',
        model='ProsusAI/finbert',
        tokenizer='ProsusAI/finbert'
    )
    log("FinBERT OK")
except Exception as e:
    log(f"Error cargando FinBERT: {e}")
    exit(1)

# ================================================================
# TELEGRAM
# ================================================================
def enviar_telegram(msg):
    try:
        from claves import TELEGRAM_TOKEN as TOKEN
        CHAT_ID = '7794452936'
        requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage',
                      json={'chat_id': CHAT_ID, 'text': msg, 'parse_mode': 'HTML'},
                      timeout=10)
    except Exception as e:
        log(f"  Error Telegram: {e}")

# ================================================================
# CONFIGURACION NEWSAPI
# ================================================================
from claves import NEWSAPI_KEY

QUERIES = {
    'supply':  'crude oil OR brent oil OR OPEC OR oil supply OR iran oil OR saudi arabia oil',
    'macro': 'oil demand OR crude demand OR energy demand OR opec output OR petroleum supply',
    'market':  'WTI oil OR natural gas price OR energy market OR oil demand',
}

# KEYWORDS ESTRICTOS por instrumento
KEYWORDS_ESTRICTOS = {
    'SpotBrent': ['brent crude', 'brent oil', 'brent price', 'north sea', 'brent', 'crude oil', 'oil price'],
    'SpotCrude': ['wti crude', 'west texas', 'cushing', 'us crude', 'wti', 'crude oil'],
    'NatGas': ['natural gas price', 'henry hub', 'lng price', 'gas futures', 'natural gas'],
}

KEYWORDS_MACRO = ['oil demand', 'energy demand', 'crude demand', 
                  'opec production', 'oil output', 'petroleum demand',
                  'china oil', 'global oil demand', 'fuel demand']

KEYWORDS_SUPPLY = ['opec', 'production', 'inventory', 'eia', 'supply', 'pipeline',
                   'iran', 'iraq', 'saudi', 'russia', 'venezuela', 'hurricane']

# KEYWORDS GEOPOLITICOS â€” invierten el sesgo en petroleo
INVERT_KEYWORDS = [
    'attack', 'war', 'strike', 'explosion', 'shutdown', 'shuts',
    'refinery', 'pipeline disruption', 'houthi', 'missile',
    'conflict', 'military', 'sanctions', 'blockade', 'embargo',
    'tanker attack', 'strait', 'red sea', 'hormuz', 'bab al-mandab',
    'infrastructure damage', 'production halt', 'force majeure'
]


# ================================================================
# AJUSTE GEOPOLITICO
# ================================================================
def ajustar_por_geopolitica(titulo, sesgo_finbert, score):
    titulo_lower = titulo.lower()
    keywords_encontradas = [kw for kw in INVERT_KEYWORDS if kw in titulo_lower]
    if keywords_encontradas:
        log(f"    Geopolitica: {keywords_encontradas} â€” invirtiendo {sesgo_finbert}")
        if sesgo_finbert == 'BEARISH': return 'BULLISH', score
        if sesgo_finbert == 'BULLISH': return 'BEARISH', score
    return sesgo_finbert, score


# ================================================================
# CONFIRMACION CON PRECIO VIA MT5
# ================================================================
def confirmar_con_precio(sesgo_finbert, sim):
    try:
        import MetaTrader5 as mt5
        MT5_PATH = "C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe"
        mt5.initialize(MT5_PATH)
        mt5.symbol_select(sim, True)
        rates = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_D1, 0, 3)
        mt5.shutdown()

        if rates is None or len(rates) < 2:
            return sesgo_finbert, 1.0

        cambio = (float(rates[-1]['close']) - float(rates[-2]['close'])) / float(rates[-2]['close'])
        log(f"    Precio {sim} cambio ayer: {cambio*100:.2f}% (MT5)")

        if cambio > 0.01 and sesgo_finbert == 'BEARISH':
            log(f"    Conflicto: precio sube pero FinBERT BEARISH â†’ NEUTRAL")
            return 'NEUTRAL', 0.5
        if cambio < -0.01 and sesgo_finbert == 'BULLISH':
            log(f"    Conflicto: precio baja pero FinBERT BULLISH â†’ NEUTRAL")
            return 'NEUTRAL', 0.5
        if cambio > 0.01 and sesgo_finbert == 'BULLISH':
            log(f"    Confirmacion: precio sube + FinBERT BULLISH")
            return sesgo_finbert, 1.2
        if cambio < -0.01 and sesgo_finbert == 'BEARISH':
            log(f"    Confirmacion: precio baja + FinBERT BEARISH")
            return sesgo_finbert, 1.2

    except Exception as e:
        log(f"    Error confirmacion precio {sim}: {e}")

    return sesgo_finbert, 1.0


# ================================================================
# DESCARGAR NOTICIAS â€” NewsAPI
# ================================================================
def descargar_noticias():
    noticias = []
    for categoria, query in QUERIES.items():
        try:
            url = 'https://newsapi.org/v2/everything'
            params = {
                'q': query,
                'language': 'en',
                'sortBy': 'publishedAt',
                'pageSize': 10,
                'apiKey': NEWSAPI_KEY,
            }
            r = requests.get(url, params=params, timeout=10)
            data = r.json()
            if data.get('status') == 'ok':
                for a in data['articles']:
                    if not a.get('title'): continue
                    noticias.append({
                        'titulo': a['title'],
                        'texto': f"{a['title']}. {a.get('description') or ''}",
                        'categoria': categoria,
                        'url': a.get('url', '')
                    })
            else:
                log(f"  NewsAPI error {categoria}: {data.get('message','')}")
        except Exception as e:
            log(f"  NewsAPI error {categoria}: {e}")
    log(f"  {len(noticias)} noticias descargadas")
    return noticias


# ================================================================
# FILTRAR NOTICIAS
# ================================================================
def filtrar_por_instrumento(noticias, sim):
    keywords = KEYWORDS_ESTRICTOS.get(sim, [])
    return [n for n in noticias if any(kw in n['texto'].lower() for kw in keywords)]

def filtrar_macro(noticias):
    return [n for n in noticias if any(kw in n['texto'].lower() for kw in KEYWORDS_MACRO)]

def filtrar_supply(noticias):
    return [n for n in noticias if any(kw in n['texto'].lower() for kw in KEYWORDS_SUPPLY)]


# ================================================================
# ANALIZAR CON FINBERT
# ================================================================
def analizar_sentimiento(noticias, aplicar_geopolitica=False):
    if not noticias:
        return 'NEUTRAL', 0.5, []

    resultados = []
    for n in noticias[:15]:
        try:
            res = finbert(n['texto'][:512])[0]
            label = res['label'].upper()
            score = float(res['score'])

            if label == 'NEGATIVE': sesgo = 'BEARISH'
            elif label == 'POSITIVE': sesgo = 'BULLISH'
            else: sesgo = 'NEUTRAL'

            if aplicar_geopolitica:
                sesgo, score = ajustar_por_geopolitica(n['titulo'], sesgo, score)

            resultados.append({
                'titulo':    n['titulo'][:80],
                'sesgo':     sesgo,
                'score':     round(score, 3),
                'categoria': n['categoria']
            })
        except Exception as e:
            log(f"  Error FinBERT: {e}")

    if not resultados:
        return 'NEUTRAL', 0.5, []

    total   = len(resultados)
    bearish = sum(r['score'] for r in resultados if r['sesgo'] == 'BEARISH')
    bullish = sum(r['score'] for r in resultados if r['sesgo'] == 'BULLISH')
    neutral = sum(r['score'] for r in resultados if r['sesgo'] == 'NEUTRAL')

    sb = bearish/total; su = bullish/total; sn = neutral/total

    if sb > su and sb > sn: return 'BEARISH', round(sb, 3), resultados
    if su > sb and su > sn: return 'BULLISH', round(su, 3), resultados
    return 'NEUTRAL', round(sn, 3), resultados


# ================================================================
# DXY
# ================================================================
def get_dxy_sesgo():
    try:
        dxy = yf.download('DX-Y.NYB', period='5d', interval='1d',
                          progress=False, auto_adjust=True)
        if isinstance(dxy.columns, pd.MultiIndex):
            dxy.columns = dxy.columns.get_level_values(0)
        if len(dxy) >= 2:
            cambio = (float(dxy['Close'].iloc[-1]) - float(dxy['Close'].iloc[-2])) / float(dxy['Close'].iloc[-2])
            if cambio > 0.003:    return 'BEARISH', 0.75
            elif cambio < -0.003: return 'BULLISH', 0.75
    except:
        pass
    return 'NEUTRAL', 0.5


# ================================================================
# EIA
# ================================================================
def get_eia_sesgo(noticias):
    ahora_et = datetime.now(ET_TZ)
    if ahora_et.weekday() != 2:
        return 'NEUTRAL', 0.5
    eia_noticias = [n for n in noticias
                    if any(kw in n['texto'].lower()
                           for kw in ['inventory', 'inventories', 'eia', 'crude stocks'])]
    if not eia_noticias:
        return 'NEUTRAL', 0.5
    sesgo, score, _ = analizar_sentimiento(eia_noticias)
    return sesgo, score


# ================================================================
# GENERAR CONTEXTO FINAL
# ================================================================
def generar_contexto():
    log("=" * 50)
    log("FINBERT NEWS ANALYZER v3")
    log("=" * 50)

    ahora = datetime.now(ET_TZ)
    log(f"Hora ET: {ahora.strftime('%H:%M')} | {ahora.strftime('%Y-%m-%d')}")

    noticias = descargar_noticias()

    dxy_sesgo, dxy_score = get_dxy_sesgo()
    log(f"DXY: {dxy_sesgo} ({dxy_score:.2f})")

    eia_sesgo, eia_score = get_eia_sesgo(noticias)
    log(f"EIA: {eia_sesgo} ({eia_score:.2f})")

    contexto = {
        'fecha': ahora.strftime('%Y-%m-%d'),
        'hora':  ahora.strftime('%H:%M'),
        'dxy':   {'sesgo': dxy_sesgo, 'score': dxy_score},
        'eia':   {'sesgo': eia_sesgo, 'score': eia_score},
    }

    def sesgo_a_num(s):
        if s == 'BEARISH': return -1
        if s == 'BULLISH': return  1
        return 0

    for sim in ['SpotBrent', 'SpotCrude', 'NatGas']:
        log(f"\n  Analizando {sim}...")

        noticias_sim    = filtrar_por_instrumento(noticias, sim)
        noticias_macro  = filtrar_macro(noticias)
        noticias_supply = filtrar_supply(noticias)

        log(f"  Noticias: {len(noticias_sim)} instrumento | "
            f"{len(noticias_macro)} macro | {len(noticias_supply)} supply")

        sesgo_sim,    score_sim,    res_sim    = analizar_sentimiento(noticias_sim,    aplicar_geopolitica=True)
        sesgo_macro,  score_macro,  res_macro  = analizar_sentimiento(noticias_macro,  aplicar_geopolitica=False)
        sesgo_supply, score_supply, res_supply = analizar_sentimiento(noticias_supply, aplicar_geopolitica=True)

        score_cruce = (
            sesgo_a_num(sesgo_sim)    * score_sim    * 0.40 +
            sesgo_a_num(sesgo_macro)  * score_macro  * 0.35 +
            sesgo_a_num(sesgo_supply) * score_supply * 0.25 +
            sesgo_a_num(dxy_sesgo)    * dxy_score    * 0.10
        )

        if score_cruce < -0.15:
            sesgo_final = 'BEARISH'
            confianza   = min(abs(score_cruce), 1.0)
        elif score_cruce > 0.15:
            sesgo_final = 'BULLISH'
            confianza   = min(abs(score_cruce), 1.0)
        else:
            sesgo_final = 'NEUTRAL'
            confianza   = 0.5

        # Confirmacion con precio MT5
        sesgo_final, factor_precio = confirmar_con_precio(sesgo_final, sim)
        confianza = min(confianza * factor_precio, 1.0)

        # CORRELACION â€” XBRUSD hereda sesgo XTIUSD
        if sim == 'SpotBrent' and sesgo_final == 'NEUTRAL':
            ctx_xti = contexto.get('SpotCrude', {})
            if ctx_xti.get('sesgo_final','NEUTRAL') != 'NEUTRAL':
                sesgo_final = ctx_xti['sesgo_final']
                confianza   = round(ctx_xti['confianza'] * 0.85, 3)
                log(f"    XBRUSD hereda XTIUSD: {sesgo_final} ({confianza:.2f})")

        # CORRELACION â€” XNGUSD hereda XTIUSD o XBRUSD
        if sim == 'NatGas' and sesgo_final == 'NEUTRAL':
            ctx_xti = contexto.get('SpotCrude', {})
            ctx_xbr = contexto.get('SpotBrent', {})
            if ctx_xti.get('sesgo_final','NEUTRAL') != 'NEUTRAL':
                sesgo_final = ctx_xti['sesgo_final']
                confianza   = round(ctx_xti['confianza'] * 0.75, 3)
                log(f"    XNGUSD hereda XTIUSD: {sesgo_final} ({confianza:.2f})")
            elif ctx_xbr.get('sesgo_final','NEUTRAL') != 'NEUTRAL':
                sesgo_final = ctx_xbr['sesgo_final']
                confianza   = round(ctx_xbr['confianza'] * 0.75, 3)
                log(f"    XNGUSD hereda XBRUSD: {sesgo_final} ({confianza:.2f})")

        operar = confianza >= 0.30 and sesgo_final != 'NEUTRAL'

        log(f"  {sim}: {sesgo_final} ({confianza:.2f}) | Operar: {operar}")

        top_noticias = [(r['titulo'], r['sesgo'], r['score'])
                        for r in (res_sim + res_supply)[:3]]
        for titulo, s, sc in top_noticias:
            e = 'BEARISH' if s == 'BEARISH' else 'BULLISH' if s == 'BULLISH' else 'NEUTRAL'
            log(f"    [{sc:.2f}] {e} â€” {titulo}")

        contexto[sim] = {
            'sesgo_final':    sesgo_final,
            'confianza':      round(confianza, 3),
            'operar':         operar,
            'sesgo_noticias': sesgo_sim,
            'sesgo_macro':    sesgo_macro,
            'sesgo_supply':   sesgo_supply,
            'score_cruce':    round(score_cruce, 3),
            'n_noticias':     len(noticias_sim),
            'top_titulares':  [t[0] for t in top_noticias],
        }

    with open(CONTEXT_F, 'w', encoding='utf-8') as f:
        json.dump(contexto, f, indent=2, ensure_ascii=False)

    log(f"\nContexto guardado en {CONTEXT_F}")
    log("=" * 50)

    # Enviar resumen a Telegram
    msg = f"FINBERT NEWS v3 â€” {ahora.strftime('%d %b %H:%M ET')}\n\n"
    for sim in ['SpotBrent', 'SpotCrude', 'NatGas']:
        c = contexto.get(sim, {})
        sesgo    = c.get('sesgo_final', 'NEUTRAL')
        conf     = c.get('confianza', 0.5)
        operar   = c.get('operar', False)
        emoji    = 'SI' if operar else 'NO'
        tend     = 'BULLISH' if sesgo=='BULLISH' else 'BEARISH' if sesgo=='BEARISH' else 'NEUTRAL'
        msg += f"{sim}: {tend} ({conf:.2f}) | Operar: {emoji}\n"
    msg += f"\nDXY: {contexto['dxy']['sesgo']} | EIA: {contexto['eia']['sesgo']}"
    enviar_telegram(msg)

    return contexto


if __name__ == '__main__':
    generar_contexto()
