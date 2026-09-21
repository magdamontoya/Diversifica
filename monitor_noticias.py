# -*- coding: utf-8 -*-
# ================================================================
# MONITOR DE NOTICIAS — Diversifica
#
# Vigila noticias de NewsAPI + Finnhub + RSS, las clasifica por
# instrumento, puntua sentimiento y las cruza con el estado
# tecnico actual. Avisa por Telegram cuando coinciden.
#
# Uso:
#   python monitor_noticias.py           -> corre continuo cada 5 min
#   python monitor_noticias.py test      -> una pasada y sale
#   python monitor_noticias.py 10        -> continuo cada 10 min
# ================================================================

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import requests
import feedparser
import json
import os
import sys
import time
import hashlib
from datetime import datetime, timedelta
import pytz

try:
    from claves import NEWSAPI_KEY, FINNHUB_KEY, TELEGRAM_TOKEN
except ImportError:
    print('Falta claves.py con NEWSAPI_KEY, FINNHUB_KEY y TELEGRAM_TOKEN')
    raise SystemExit

MT5_PATH   = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'
UK         = pytz.timezone('Europe/London')
VISTAS     = r'C:\diversifica\noticias_vistas.json'
LOG        = r'C:\diversifica\log_noticias.txt'
CHAT_ID    = None   # se detecta solo la primera vez

# ---------------- INSTRUMENTOS Y PALABRAS CLAVE ----------------
INSTRUMENTOS = {
    'XAUUSD': {
        'nombre': 'Oro',
        'claves': ['gold', 'bullion', 'precious metal', 'xau',
                   'fed rate', 'inflation', 'real yield', 'dollar index',
                   'safe haven', 'central bank gold'],
        'alcista': ['rate cut', 'dovish', 'inflation rises', 'weak dollar',
                    'safe haven demand', 'geopolitical tension', 'recession'],
        'bajista': ['rate hike', 'hawkish', 'strong dollar', 'yields rise',
                    'risk on', 'strong jobs', 'gold falls'],
    },
    'US30': {
        'nombre': 'Dow Jones',
        'claves': ['dow jones', 'djia', 'blue chip', 'wall street',
                   'fed', 'fomc', 'earnings', 'us stocks', 's&p'],
        'alcista': ['rally', 'gains', 'rate cut', 'dovish', 'beats estimates',
                    'strong earnings', 'stimulus'],
        'bajista': ['selloff', 'falls', 'rate hike', 'hawkish', 'misses estimates',
                    'recession', 'tariff', 'correction'],
    },
    'NAS100': {
        'nombre': 'Nasdaq',
        'claves': ['nasdaq', 'tech stocks', 'nvidia', 'apple', 'microsoft',
                   'semiconductor', 'ai stocks', 'growth stocks', 'megacap'],
        'alcista': ['rally', 'beats', 'ai demand', 'rate cut', 'strong guidance',
                    'chip demand', 'record high'],
        'bajista': ['selloff', 'yields rise', 'rate hike', 'misses', 'weak guidance',
                    'export controls', 'bubble'],
    },
    'SpotBrent': {
        'nombre': 'Brent',
        'claves': ['oil', 'crude', 'brent', 'opec', 'petroleum', 'wti',
                   'hormuz', 'iran', 'saudi', 'refinery', 'barrel',
                   'inventories', 'production cut'],
        'alcista': ['supply cut', 'production cut', 'attack', 'sanctions',
                    'strait closed', 'inventories fall', 'demand rises',
                    'geopolitical', 'escalation'],
        'bajista': ['supply rises', 'production increase', 'ceasefire',
                    'inventories build', 'demand weak', 'oversupply', 'deal reached'],
    },
    'BTCUSD': {
        'nombre': 'Bitcoin',
        'claves': ['bitcoin', 'btc', 'crypto', 'ethereum', 'etf inflow',
                   'blockchain', 'digital asset', 'stablecoin', 'sec crypto'],
        'alcista': ['etf inflow', 'institutional buying', 'adoption', 'approval',
                    'accumulation', 'rate cut', 'reserve'],
        'bajista': ['etf outflow', 'liquidation', 'hack', 'ban', 'regulation',
                    'selloff', 'rate hike', 'crackdown'],
    },
}

RSS = [
    'https://feeds.reuters.com/reuters/businessNews',
    'https://feeds.reuters.com/news/wealth',
    'https://www.investing.com/rss/news_301.rss',   # commodities
    'https://www.investing.com/rss/news_25.rss',    # economia
    'https://www.investing.com/rss/news_285.rss',   # cripto
]


# ================================================================
# TELEGRAM
# ================================================================
def obtener_chat_id():
    global CHAT_ID
    if CHAT_ID: return CHAT_ID
    try:
        r = requests.get('https://api.telegram.org/bot' + TELEGRAM_TOKEN + '/getUpdates',
                         timeout=10).json()
        if r.get('result'):
            CHAT_ID = r['result'][-1]['message']['chat']['id']
            return CHAT_ID
    except Exception:
        pass
    return None


def telegram(texto):
    cid = obtener_chat_id()
    if not cid:
        print('  [Telegram] sin chat_id — envia /start al bot primero')
        return False
    try:
        r = requests.post('https://api.telegram.org/bot' + TELEGRAM_TOKEN + '/sendMessage',
                          data={'chat_id': cid, 'text': texto, 'parse_mode': 'HTML'},
                          timeout=10)
        return r.status_code == 200
    except Exception as e:
        print('  [Telegram] error: ' + str(e))
        return False


# ================================================================
# NOTICIAS
# ================================================================
def de_newsapi():
    out = []
    try:
        r = requests.get('https://newsapi.org/v2/everything', params={
            'q': 'oil OR gold OR nasdaq OR bitcoin OR "federal reserve" OR opec',
            'language': 'en', 'sortBy': 'publishedAt', 'pageSize': 50,
            'apiKey': NEWSAPI_KEY,
        }, timeout=15).json()
        for a in r.get('articles', []):
            out.append({
                'titulo': a.get('title', ''),
                'resumen': a.get('description', '') or '',
                'fuente': (a.get('source') or {}).get('name', 'NewsAPI'),
                'url': a.get('url', ''),
                'hora': a.get('publishedAt', ''),
            })
    except Exception as e:
        print('  NewsAPI: ' + str(e)[:60])
    return out


def de_finnhub():
    out = []
    try:
        r = requests.get('https://finnhub.io/api/v1/news',
                         params={'category': 'general', 'token': FINNHUB_KEY},
                         timeout=15).json()
        for a in r[:50] if isinstance(r, list) else []:
            out.append({
                'titulo': a.get('headline', ''),
                'resumen': a.get('summary', '') or '',
                'fuente': a.get('source', 'Finnhub'),
                'url': a.get('url', ''),
                'hora': datetime.fromtimestamp(a.get('datetime', 0)).isoformat(),
            })
    except Exception as e:
        print('  Finnhub: ' + str(e)[:60])
    return out


def de_rss():
    out = []
    for url in RSS:
        try:
            f = feedparser.parse(url)
            for e in f.entries[:20]:
                out.append({
                    'titulo': e.get('title', ''),
                    'resumen': e.get('summary', '')[:300],
                    'fuente': f.feed.get('title', 'RSS')[:25],
                    'url': e.get('link', ''),
                    'hora': e.get('published', ''),
                })
        except Exception:
            continue
    return out


# ================================================================
# CLASIFICACION
# ================================================================
def clasificar(noticia):
    """Devuelve lista de (instrumento, sesgo, score)."""
    texto = (noticia['titulo'] + ' ' + noticia['resumen']).lower()
    hits = []
    for sim, cfg in INSTRUMENTOS.items():
        rel = sum(1 for k in cfg['claves'] if k in texto)
        if rel == 0: continue
        pos = sum(1 for k in cfg['alcista'] if k in texto)
        neg = sum(1 for k in cfg['bajista'] if k in texto)
        if pos > neg:   sesgo = 'ALCISTA'
        elif neg > pos: sesgo = 'BAJISTA'
        else:           sesgo = 'NEUTRO'
        hits.append((sim, sesgo, rel + pos + neg))
    return sorted(hits, key=lambda x: -x[2])


# ================================================================
# TECNICO
# ================================================================
def estado_tecnico(sim):
    if not mt5.symbol_select(sim, True): return None
    out = {}
    for nm, tf, n in [('D1', mt5.TIMEFRAME_D1, 60), ('H1', mt5.TIMEFRAME_H1, 250)]:
        r = mt5.copy_rates_from_pos(sim, tf, 0, n)
        if r is None or len(r) < 30: return None
        d = pd.DataFrame(r); c = d['close']
        if nm == 'D1':
            s5 = c.rolling(5).mean().iloc[-1]; s10 = c.rolling(10).mean().iloc[-1]
            p = float(c.iloc[-1])
            out['D1'] = 'ALCISTA' if (p > s5 and p > s10) else ('BAJISTA' if (p < s5 and p < s10) else 'NEUTRO')
        else:
            ma10 = c.rolling(10).mean().iloc[-1]; ma20 = c.rolling(20).mean().iloc[-1]
            dl = c.diff()
            g = dl.where(dl > 0, 0.0).rolling(14).mean()
            pp = (-dl.where(dl < 0, 0.0)).rolling(14).mean()
            rsi = (100 - (100 / (1 + g / pp.replace(0, 1e-10)))).iloc[-1]
            e12 = c.ewm(span=12, adjust=False).mean(); e26 = c.ewm(span=26, adjust=False).mean()
            mac = (e12 - e26).iloc[-1]; sig = (e12 - e26).ewm(span=9, adjust=False).mean().iloc[-1]
            ll = d['low'].rolling(14).min().iloc[-1]; hh = d['high'].rolling(14).max().iloc[-1]
            st = (c.iloc[-1] - ll) / ((hh - ll) if hh != ll else 1e-9) * 100
            ao = (c.rolling(5).mean() - c.rolling(34).mean()).iloc[-1]
            n_ = int(ma10 > ma20) + int(rsi > 30) + int(mac > sig) + int(st > 50) + int(ao > 0)
            out['H1'] = 'ALCISTA' if n_ >= 4 else ('BAJISTA' if n_ <= 1 else 'MIXTO')
            out['H1_n'] = n_
            out['RSI'] = round(float(rsi), 1)
    t = mt5.symbol_info_tick(sim)
    out['precio'] = t.bid if t else 0
    return out


# ================================================================
# MEMORIA DE NOTICIAS VISTAS
# ================================================================
def cargar_vistas():
    if os.path.exists(VISTAS):
        try:
            with open(VISTAS, 'r') as f:
                d = json.load(f)
            corte = (datetime.now() - timedelta(hours=12)).timestamp()
            return {k: v for k, v in d.items() if v > corte}
        except Exception:
            return {}
    return {}


def guardar_vistas(d):
    try:
        with open(VISTAS, 'w') as f:
            json.dump(d, f)
    except Exception:
        pass


def hash_noticia(n):
    return hashlib.md5(n['titulo'].encode('utf-8', 'ignore')).hexdigest()[:12]


def log(msg):
    linea = datetime.now(UK).strftime('%d/%m %H:%M:%S') + '  ' + msg
    print(linea)
    try:
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(linea + '\n')
    except Exception:
        pass


# ================================================================
# PASADA PRINCIPAL
# ================================================================
def pasada(vistas, avisar=True):
    noticias = de_newsapi() + de_finnhub() + de_rss()
    log('Recogidas ' + str(len(noticias)) + ' noticias')

    if not mt5.initialize(MT5_PATH):
        log('MT5 no conecta')
        return vistas

    tecnico = {}
    for sim in INSTRUMENTOS:
        tecnico[sim] = estado_tecnico(sim)

    alertas = []
    contexto = []
    nuevas = 0

    for n in noticias:
        h = hash_noticia(n)
        if h in vistas: continue
        if not n['titulo']: continue
        vistas[h] = datetime.now().timestamp()
        nuevas += 1

        for sim, sesgo, score in clasificar(n):
            if score < 2: continue
            t = tecnico.get(sim)
            if not t: continue

            coincide = (sesgo == 'ALCISTA' and t['D1'] == 'ALCISTA') or \
                       (sesgo == 'BAJISTA' and t['D1'] == 'BAJISTA')

            item = {
                'sim': sim, 'nombre': INSTRUMENTOS[sim]['nombre'],
                'sesgo': sesgo, 'score': score,
                'titulo': n['titulo'][:150], 'fuente': n['fuente'],
                'url': n['url'],
                'D1': t['D1'], 'H1': t['H1'], 'RSI': t['RSI'],
                'precio': t['precio'],
            }
            if coincide and sesgo != 'NEUTRO':
                alertas.append(item)
            else:
                contexto.append(item)
            break

    mt5.shutdown()
    log('Nuevas: ' + str(nuevas) + ' | Alertas: ' + str(len(alertas)) + ' | Contexto: ' + str(len(contexto)))

    # ---- consola ----
    if alertas:
        print('')
        print('=' * 70)
        print('ALERTAS — noticia y tecnico coinciden')
        print('=' * 70)
        for a in alertas:
            print('')
            print('  ' + a['nombre'] + '  ' + a['sesgo'] + '   precio ' + str(round(a['precio'], 3)))
            print('  ' + a['titulo'])
            print('  ' + a['fuente'] + ' | D1 ' + a['D1'] + ' | H1 ' + a['H1'] + ' | RSI ' + str(a['RSI']))

    if contexto:
        print('')
        print('CONTEXTO (sin coincidencia)')
        print('-' * 70)
        for c in contexto[:8]:
            print('  [' + c['nombre'] + ' ' + c['sesgo'] + ' vs D1 ' + c['D1'] + ']  ' + c['titulo'][:80])

    # ---- telegram ----
    if avisar and alertas:
        for a in alertas[:5]:
            msg = ('<b>' + a['nombre'] + ' — ' + a['sesgo'] + '</b>\n' +
                   'Precio: ' + str(round(a['precio'], 3)) + '\n\n' +
                   a['titulo'] + '\n' +
                   '<i>' + a['fuente'] + '</i>\n\n' +
                   'D1: ' + a['D1'] + ' | H1: ' + a['H1'] + ' (' + str(a['RSI']) + ')\n' +
                   '>>> Noticia y tendencia coinciden')
            if a['url']: msg += '\n\n' + a['url']
            telegram(msg)
            time.sleep(1)

    guardar_vistas(vistas)
    return vistas


# ================================================================
# MAIN
# ================================================================
if __name__ == '__main__':
    arg = sys.argv[1].lower() if len(sys.argv) > 1 else ''

    print('=' * 70)
    print('MONITOR DE NOTICIAS — Diversifica')
    print('Instrumentos: ' + ', '.join(INSTRUMENTOS.keys()))
    print('=' * 70)

    cid = obtener_chat_id()
    if cid:
        print('Telegram conectado (chat ' + str(cid) + ')')
    else:
        print('AVISO: sin chat_id. Abre tu bot en Telegram y envia /start')

    vistas = cargar_vistas()
    print('Noticias en memoria: ' + str(len(vistas)))
    print('')

    if arg == 'test':
        pasada(vistas, avisar=False)
        print('')
        print('Prueba completada — sin envios a Telegram')
        raise SystemExit

    minutos = int(arg) if arg.isdigit() else 5
    print('Monitoreando cada ' + str(minutos) + ' minutos. Ctrl+C para parar.')
    print('')

    if cid:
        telegram('<b>Monitor de noticias activo</b>\n' +
                 'Vigilando: Oro, Dow, Nasdaq, Brent, Bitcoin\n' +
                 'Intervalo: ' + str(minutos) + ' min')

    try:
        while True:
            print('')
            print('-' * 70)
            vistas = pasada(vistas)
            time.sleep(minutos * 60)
    except KeyboardInterrupt:
        print('')
        log('Monitor detenido')