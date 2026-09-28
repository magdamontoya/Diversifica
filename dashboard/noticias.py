# -*- coding: utf-8 -*-
# ================================================================
# NOTICIAS.PY — noticias, agenda y tono, todo gratis y sin claves
#
#   Titulares:  fuentes RSS publicas (FXStreet, CNBC, MarketWatch, Yahoo,
#               OilPrice, CoinDesk, Cointelegraph, Reserva Federal...)
#   Agenda:     calendario economico semanal publico (formato Forex Factory)
#   Tono:       FinBERT en tu servidor si esta instalado; si no, un lexico simple
#   Archivo:    cada titular se guarda en informes/noticias.csv, asi el recap
#               semanal tiene la semana completa aunque el RSS solo guarde
#               las ultimas noticias.
# ================================================================

import os, re, html
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from concurrent.futures import ThreadPoolExecutor
import xml.etree.ElementTree as ET

import pandas as pd
import requests
import pytz

UK = pytz.timezone('Europe/London')
CARPETA = os.environ.get('DIVERSIFICA_INFORMES', 'C:/diversifica/informes')
ARCH_NOT = os.path.join(CARPETA, 'noticias.csv')
ARCH_CAL = os.path.join(CARPETA, 'agenda.csv')
CAB = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) DiversificaDashboard/1.0'}

# (nombre, url, instrumento por defecto o None)
FUENTES = [
    ('FXStreet',            'https://www.fxstreet.com/rss/news', None),
    ('CNBC Mercados',       'https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20910258', None),
    ('CNBC Economia',       'https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000664', None),
    ('MarketWatch',         'https://feeds.content.dowjones.io/public/rss/mw_marketpulse', None),
    ('Yahoo Finance',       'https://feeds.finance.yahoo.com/rss/2.0/headline?s=GC=F,NQ=F,YM=F,BZ=F,BTC-USD&region=US&lang=en-US', None),
    ('Investing Materias',  'https://www.investing.com/rss/news_11.rss', None),
    ('OilPrice',            'https://oilprice.com/rss/main', 'SpotBrent'),
    ('CoinDesk',            'https://www.coindesk.com/arc/outboundfeeds/rss/', 'BTCUSD,ETHUSD'),
    ('Cointelegraph',       'https://cointelegraph.com/rss', 'BTCUSD,ETHUSD'),
    ('Reserva Federal',     'https://www.federalreserve.gov/feeds/press_all.xml', 'MACRO'),
]
CALENDARIO_URL = 'https://nfs.faireconomy.media/ff_calendar_thisweek.json'

PALABRAS = {
    'XAUUSD':    ['gold', 'bullion', 'xau', 'precious metal', 'safe haven', 'safe-haven'],
    'NAS100':    ['nasdaq', 'tech stock', 'technology stock', 'nvidia', 'apple', 'microsoft', 'magnificent seven',
                  'megacap', 'semiconductor', 's&p 500', 'wall street', 'stock market'],
    'US30':      ['dow', 'blue-chip', 'blue chip', 'wall street', 's&p 500', 'stock market'],
    'SpotBrent': ['oil', 'crude', 'brent', 'opec', 'wti', 'hormuz', 'pipeline', 'refiner', 'barrel'],
    'BTCUSD':    ['bitcoin', 'btc', 'crypto', 'digital asset', 'spot etf', 'stablecoin', 'saylor'],
    'ETHUSD':    ['ethereum', ' ether ', ' eth ', 'vitalik', 'layer 2', 'layer-2', 'staking', 'smart contract',
                  'defi', 'crypto'],
    'MACRO':     ['federal reserve', 'fomc', ' fed ', 'fed\'s', 'warsh', 'interest rate', 'rate hike', 'rate cut', 'inflation',
                  'cpi', 'pce', 'payroll', 'jobless', 'unemployment', 'treasury', 'yield', 'dollar', 'ecb', 'bank of japan',
                  'boj', 'bank of england', 'gdp', 'tariff'],
}
NOMBRES = {'XAUUSD': 'Oro', 'NAS100': 'Nasdaq', 'US30': 'Dow', 'SpotBrent': 'Brent', 'BTCUSD': 'Bitcoin',
           'ETHUSD': 'Ethereum', 'MACRO': 'Macro / Fed'}

LEX_POS = ['rise', 'rises', 'rally', 'rallies', 'gain', 'gains', 'surge', 'jump', 'record high', 'beat', 'strong', 'higher',
           'bullish', 'soar', 'climb', 'rebound', 'upbeat', 'optimism', 'inflow']
LEX_NEG = ['fall', 'falls', 'drop', 'slump', 'plunge', 'loss', 'weak', 'lower', 'bearish', 'miss', 'fear', 'sell-off',
           'selloff', 'tumble', 'slide', 'decline', 'crash', 'worries', 'outflow', 'risk-off']


# ================================================================
# LECTURA DE FUENTES
# ================================================================
def _limpiar(t):
    t = html.unescape(re.sub(r'<[^>]+>', ' ', t or ''))
    return re.sub(r'\s+', ' ', t).strip()


def _fecha(t):
    if not t: return None
    try:
        d = parsedate_to_datetime(t)
    except Exception:
        try:
            d = pd.to_datetime(t, utc=True).to_pydatetime()
        except Exception:
            return None
    if d.tzinfo is None: d = pytz.UTC.localize(d)
    return d.astimezone(UK).replace(tzinfo=None)


def _leer_fuente(fuente):
    nombre, url, defecto = fuente
    try:
        r = requests.get(url, headers=CAB, timeout=12)
        if r.status_code != 200:
            return nombre, [], 'error ' + str(r.status_code)
        raiz = ET.fromstring(r.content)
    except Exception as e:
        return nombre, [], 'error: ' + type(e).__name__
    items = []
    ns_atom = '{http://www.w3.org/2005/Atom}'
    for it in raiz.iter('item'):
        items.append(dict(titulo=_limpiar(it.findtext('title')), enlace=(it.findtext('link') or '').strip(),
                          resumen=_limpiar(it.findtext('description'))[:400], fecha=_fecha(it.findtext('pubDate'))))
    for it in raiz.iter(ns_atom + 'entry'):
        l = it.find(ns_atom + 'link')
        items.append(dict(titulo=_limpiar(it.findtext(ns_atom + 'title')), enlace=l.get('href') if l is not None else '',
                          resumen=_limpiar(it.findtext(ns_atom + 'summary'))[:400],
                          fecha=_fecha(it.findtext(ns_atom + 'published') or it.findtext(ns_atom + 'updated'))))
    for x in items:
        x['fuente'] = nombre; x['defecto'] = defecto
    return nombre, [x for x in items if x['titulo'] and x['enlace']], 'ok (' + str(len(items)) + ')'


def instrumentos_de(texto, defecto=None):
    t = ' ' + (texto or '').lower() + ' '
    s = [k for k, pals in PALABRAS.items() if any(p in t for p in pals)]
    for d in (defecto.split(',') if isinstance(defecto, str) else []):
        d = d.strip()
        if d and d not in s: s.append(d)
    return s


# ================================================================
# TONO
# ================================================================
_FINBERT = {'modelo': None, 'intentado': False}


def _finbert():
    if not _FINBERT['intentado']:
        _FINBERT['intentado'] = True
        try:
            from transformers import pipeline
            _FINBERT['modelo'] = pipeline('text-classification', model='ProsusAI/finbert', truncation=True)
        except Exception:
            _FINBERT['modelo'] = None
    return _FINBERT['modelo']


def motor_tono():
    return 'FinBERT' if _finbert() is not None else 'lexico simple'


def tono(titulos):
    """positivo / negativo / neutro para cada titular."""
    m = _finbert()
    if m is not None and titulos:
        try:
            res = m(list(titulos), batch_size=16)
            return [{'positive': 'positivo', 'negative': 'negativo'}.get(r['label'], 'neutro') for r in res]
        except Exception:
            pass
    out = []
    for t in titulos:
        t = (t or '').lower()
        p = sum(w in t for w in LEX_POS); n = sum(w in t for w in LEX_NEG)
        out.append('positivo' if p > n else ('negativo' if n > p else 'neutro'))
    return out


# ================================================================
# ACTUALIZAR Y CONSULTAR
# ================================================================
def actualizar():
    """Lee todas las fuentes, anade los titulares nuevos al archivo local y devuelve el estado de cada fuente."""
    os.makedirs(CARPETA, exist_ok=True)
    with ThreadPoolExecutor(max_workers=8) as ex:
        resultados = list(ex.map(_leer_fuente, FUENTES))
    estado = pd.DataFrame([dict(fuente=n, estado=e) for n, _, e in resultados])
    nuevos = pd.DataFrame([x for _, items, _ in resultados for x in items])
    previo = pd.read_csv(ARCH_NOT, parse_dates=['fecha']) if os.path.exists(ARCH_NOT) else pd.DataFrame()
    if len(nuevos):
        if len(previo):
            nuevos = nuevos[~nuevos['enlace'].isin(previo['enlace'])]
        nuevos = nuevos.drop_duplicates('enlace')
        nuevos['_t'] = nuevos['titulo'].str.lower().str.strip()
        vistos = set(previo['titulo'].str.lower().str.strip()) if len(previo) else set()
        nuevos = nuevos[~nuevos['_t'].isin(vistos)].drop_duplicates('_t').drop(columns=['_t'])
    if len(nuevos):
        nuevos['fecha'] = nuevos['fecha'].fillna(datetime.now(UK).replace(tzinfo=None))
        nuevos['defecto'] = nuevos['defecto'].fillna('')
        nuevos['instrumentos'] = [','.join(instrumentos_de(t + ' ' + r, d)) for t, r, d in
                                  zip(nuevos['titulo'], nuevos['resumen'], nuevos['defecto'])]
        nuevos['tono'] = tono(nuevos['titulo'].tolist())
        todo = pd.concat([previo, nuevos.drop(columns=['defecto'])], ignore_index=True)
    else:
        todo = previo
    if len(todo):
        todo['fecha'] = pd.to_datetime(todo['fecha'])
        limite = datetime.now(UK).replace(tzinfo=None) - timedelta(days=35)
        todo = todo[todo['fecha'] >= limite].sort_values('fecha')
        todo.to_csv(ARCH_NOT, index=False)
    return estado


COLS = ['fecha', 'fuente', 'titulo', 'enlace', 'resumen', 'instrumentos', 'tono']


def titulares(horas=24, instrumento=None, limite=None):
    if not os.path.exists(ARCH_NOT): return pd.DataFrame(columns=COLS)
    try:
        d = pd.read_csv(ARCH_NOT, parse_dates=['fecha'])
    except Exception:
        return pd.DataFrame(columns=COLS)
    if 'fecha' not in d.columns or len(d) == 0: return pd.DataFrame(columns=COLS)
    d['instrumentos'] = d['instrumentos'].fillna('')
    d = d[d['fecha'] >= datetime.now(UK).replace(tzinfo=None) - timedelta(hours=horas)]
    if instrumento and len(d):
        d = d[(',' + d['instrumentos'].astype(str) + ',').str.contains(',' + instrumento + ',', regex=False)]
    d = d.sort_values('fecha', ascending=False)
    return d.head(limite) if limite else d


def resumen_tono(horas=24):
    d = titulares(horas)
    filas = []
    for k, nombre in NOMBRES.items():
        x = d[(',' + d['instrumentos'].astype(str) + ',').str.contains(',' + k + ',', regex=False)] if len(d) else d
        pos = int((x['tono'] == 'positivo').sum()) if len(x) else 0
        neg = int((x['tono'] == 'negativo').sum()) if len(x) else 0
        filas.append(dict(instrumento=nombre, titulares=len(x), positivos=pos, negativos=neg,
                          neutros=len(x) - pos - neg, balance=pos - neg))
    return pd.DataFrame(filas)


# ================================================================
# AGENDA ECONOMICA
# ================================================================
def actualizar_agenda():
    os.makedirs(CARPETA, exist_ok=True)
    try:
        r = requests.get(CALENDARIO_URL, headers=CAB, timeout=15)
        datos = r.json() if r.status_code == 200 else []
    except Exception:
        datos = []
    nuevos = pd.DataFrame([dict(fecha=_fecha(x.get('date')), pais=x.get('country'), evento=x.get('title'),
                                impacto=x.get('impact'), prevision=x.get('forecast'), anterior=x.get('previous'))
                           for x in datos])
    previo = pd.read_csv(ARCH_CAL, parse_dates=['fecha']) if os.path.exists(ARCH_CAL) else pd.DataFrame()
    todo = pd.concat([previo, nuevos], ignore_index=True) if len(nuevos) else previo
    if len(todo):
        todo['fecha'] = pd.to_datetime(todo['fecha'])
        todo = todo.drop_duplicates(['fecha', 'pais', 'evento'], keep='last').sort_values('fecha')
        todo.to_csv(ARCH_CAL, index=False)
    return len(datos) > 0


COLS_AG = ['hora_uk', 'pais', 'evento', 'impacto', 'prevision', 'anterior', 'fecha']


def agenda(desde, hasta, impacto=('High', 'Medium'), paises=('USD', 'EUR', 'GBP', 'JPY', 'CNY')):
    if not os.path.exists(ARCH_CAL): return pd.DataFrame(columns=COLS_AG)
    try:
        d = pd.read_csv(ARCH_CAL, parse_dates=['fecha'])
    except Exception:
        return pd.DataFrame(columns=COLS_AG)
    if 'fecha' not in d.columns or len(d) == 0: return pd.DataFrame(columns=COLS_AG)
    d = d[(d['fecha'] >= desde) & (d['fecha'] < hasta)]
    if impacto: d = d[d['impacto'].isin(impacto)]
    if paises: d = d[d['pais'].isin(paises)]
    d = d.copy()
    d['impacto'] = d['impacto'].map({'High': 'ALTO', 'Medium': 'medio', 'Low': 'bajo'}).fillna(d['impacto'])
    d['hora_uk'] = d['fecha'].dt.strftime('%a %d %H:%M')
    return d[['hora_uk', 'pais', 'evento', 'impacto', 'prevision', 'anterior', 'fecha']].sort_values('fecha')


def proximos_eventos(horas=24):
    ahora = datetime.now(UK).replace(tzinfo=None)
    return agenda(ahora - timedelta(minutes=15), ahora + timedelta(hours=horas), impacto=('High',))
