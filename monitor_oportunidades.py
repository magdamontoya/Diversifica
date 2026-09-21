# -*- coding: utf-8 -*-
# ================================================================
# MONITOR DE OPORTUNIDADES — Diversifica
#
# Cada 3 minutos, para los 5 instrumentos:
#   - Perfil de volumen: POC, soportes y resistencias con fuerza
#   - Distancia del precio a cada nivel
#   - Flujo comprador/vendedor en 5 y 15 min
#   - Sesgo H1 y D1
#   - Squeeze M5/M15
#   - Noticias nuevas clasificadas por instrumento
#
# AVISA POR TELEGRAM solo cuando hay OPORTUNIDAD DE ENTRADA:
#   COMPRA -> precio en soporte fuerte + flujo comprador + sesgo no contrario
#   VENTA  -> precio en resistencia fuerte + flujo vendedor + sesgo no contrario
#   RUPTURA-> rompe nivel con flujo confirmando
#
# Uso:
#   python monitor_oportunidades.py          -> cada 3 min
#   python monitor_oportunidades.py 5        -> cada 5 min
#   python monitor_oportunidades.py test     -> una pasada, sin Telegram
# ================================================================

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import requests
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
    print('Falta claves.py'); raise SystemExit

try:
    import feedparser
    RSS_OK = True
except ImportError:
    RSS_OK = False

MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'
UK       = pytz.timezone('Europe/London')
ESTADO   = r'C:\diversifica\monitor_estado.json'
LOG      = r'C:\diversifica\log_monitor.txt'
CHAT_ID  = None

INSTRUMENTOS = {
    'XAUUSD':    {'nombre':'Oro',     'lotes':0.2, 'vp':100.0},
    'US30':      {'nombre':'Dow',     'lotes':2.0, 'vp':1.0},
    'NAS100':    {'nombre':'Nasdaq',  'lotes':2.0, 'vp':1.0},
    'SpotBrent': {'nombre':'Brent',   'lotes':2.0, 'vp':100.0},
    'BTCUSD':    {'nombre':'Bitcoin', 'lotes':0.4, 'vp':1.0},
}

CLAVES_NOTICIAS = {
    'XAUUSD':    ['gold','bullion','precious metal','fed rate','inflation','real yield','safe haven'],
    'US30':      ['dow jones','djia','wall street','fed','fomc','us stocks','blue chip'],
    'NAS100':    ['nasdaq','tech stocks','nvidia','semiconductor','ai stocks','megacap'],
    'SpotBrent': ['oil','crude','brent','opec','hormuz','iran','saudi','barrel','petroleum'],
    'BTCUSD':    ['bitcoin','btc','crypto','etf inflow','digital asset'],
}
PALABRAS_ALCISTA = ['rally','gains','surge','rise','cut','dovish','beats','strong demand','supply cut',
                    'attack','sanctions','inflow','record high','buying','bullish','higher']
PALABRAS_BAJISTA = ['selloff','falls','drop','plunge','hike','hawkish','misses','weak demand',
                    'oversupply','ceasefire','outflow','crash','selling','bearish','lower']

RSS = ['https://feeds.reuters.com/reuters/businessNews',
       'https://www.investing.com/rss/news_301.rss',
       'https://www.investing.com/rss/news_25.rss',
       'https://www.investing.com/rss/news_285.rss']


# ================================================================
# TELEGRAM
# ================================================================
def chat_id():
    global CHAT_ID
    if CHAT_ID: return CHAT_ID
    try:
        r = requests.get('https://api.telegram.org/bot'+TELEGRAM_TOKEN+'/getUpdates', timeout=10).json()
        if r.get('result'):
            CHAT_ID = r['result'][-1]['message']['chat']['id']
    except Exception:
        pass
    return CHAT_ID

def telegram(msg):
    c = chat_id()
    if not c: return False
    try:
        r = requests.post('https://api.telegram.org/bot'+TELEGRAM_TOKEN+'/sendMessage',
                          data={'chat_id':c,'text':msg,'parse_mode':'HTML'}, timeout=10)
        return r.status_code == 200
    except Exception:
        return False

def log(m):
    l = datetime.now(UK).strftime('%H:%M:%S') + '  ' + m
    print(l)
    try:
        with open(LOG,'a',encoding='utf-8') as f: f.write(l+'\n')
    except Exception: pass


# ================================================================
# ANALISIS TECNICO
# ================================================================
def perfil_volumen(sim, horas=96, paso_pct=0.25):
    r = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_H1, 0, horas)
    if r is None or len(r) < 20: return None
    d = pd.DataFrame(r)
    t = mt5.symbol_info_tick(sim)
    precio = t.bid
    paso = precio * paso_pct / 100
    lo, hi = float(d['low'].min()), float(d['high'].max())
    niv = np.arange(np.floor(lo/paso)*paso, np.ceil(hi/paso)*paso + paso, paso)
    perf = {round(n,4):0.0 for n in niv}
    for _, v in d.iterrows():
        l_, h_ = float(v['low']), float(v['high'])
        vol = float(v['tick_volume'])
        dentro = [n for n in perf if l_ <= n <= h_]
        if not dentro: continue
        pn = vol/len(dentro)
        for n in dentro: perf[n] += pn
    if not perf: return None
    maxv = max(perf.values())
    if maxv == 0: return None
    niveles = []
    for n, v in perf.items():
        niveles.append({'precio':n, 'fuerza':round(v/maxv*100), 'dist_pct':(n-precio)/precio*100})
    return {'precio':precio, 'niveles':niveles, 'poc':max(perf, key=perf.get)}


def flujo(sim, mins):
    r = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_M1, 0, mins+1)
    if r is None or len(r) < 3: return 0, 50.0
    d = pd.DataFrame(r).tail(mins)
    rg = (d['high']-d['low']).replace(0,1e-9)
    comp = ((d['close']-d['low'])/rg*d['tick_volume']).sum()
    vend = ((d['high']-d['close'])/rg*d['tick_volume']).sum()
    tot = comp+vend
    return int(comp-vend), round(comp/tot*100,1) if tot else 50.0


def sesgo(sim, tf, n=250):
    r = mt5.copy_rates_from_pos(sim, tf, 0, n)
    if r is None or len(r) < 60: return 'NEUTRO', 0
    d = pd.DataFrame(r); c = d['close']
    ma10 = c.rolling(10).mean().iloc[-1]; ma20 = c.rolling(20).mean().iloc[-1]
    dl = c.diff()
    g = dl.where(dl>0,0.0).rolling(14).mean(); p = (-dl.where(dl<0,0.0)).rolling(14).mean()
    rsi = (100-(100/(1+g/p.replace(0,1e-10)))).iloc[-1]
    e12 = c.ewm(span=12,adjust=False).mean(); e26 = c.ewm(span=26,adjust=False).mean()
    mac = (e12-e26).iloc[-1]; sig = (e12-e26).ewm(span=9,adjust=False).mean().iloc[-1]
    ll = d['low'].rolling(14).min().iloc[-1]; hh = d['high'].rolling(14).max().iloc[-1]
    st = (c.iloc[-1]-ll)/((hh-ll) if hh!=ll else 1e-9)*100
    ao = (c.rolling(5).mean()-c.rolling(34).mean()).iloc[-1]
    n_ = int(ma10>ma20)+int(rsi>30)+int(mac>sig)+int(st>50)+int(ao>0)
    return ('ALCISTA' if n_>=4 else ('BAJISTA' if n_<=1 else 'MIXTO')), n_


def squeeze(sim, tf):
    r = mt5.copy_rates_from_pos(sim, tf, 0, 100)
    if r is None or len(r) < 45: return None, None
    d = pd.DataFrame(r); c,h,l = d['close'],d['high'],d['low']; L=20
    basis = c.rolling(L).mean(); dev = 2.0*c.rolling(L).std(ddof=0)
    tr = pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    dk = tr.rolling(L).mean()
    hi_ = bool((basis-dev >= basis-dk*1.0).iloc[-1])
    mid = bool((basis-dev >= basis-dk*1.5).iloc[-1])
    low = bool((basis-dev >= basis-dk*2.0).iloc[-1])
    pt = 'NARANJA' if hi_ else ('ROJO' if mid else ('NEGRO' if low else 'VERDE'))
    hh = h.rolling(L).max(); ll = l.rolling(L).min()
    prom = ((hh+ll)/2 + c.rolling(L).mean())/2
    s = (c-prom).values; x = np.arange(L); mom = np.full(len(s), np.nan)
    for k in range(L-1, len(s)):
        y = s[k-L+1:k+1]
        if np.isnan(y).any(): continue
        b,a = np.polyfit(x,y,1); mom[k] = a+b*(L-1)
    m1, m2 = mom[-1], mom[-2]
    ba = ('AQUA' if m1>m2 else 'AZUL') if m1>0 else ('AMARILLA' if m1>m2 else 'ROJA')
    return pt, ba


# ================================================================
# NOTICIAS
# ================================================================
def recoger_noticias():
    out = []
    try:
        r = requests.get('https://newsapi.org/v2/everything', params={
            'q':'oil OR gold OR nasdaq OR bitcoin OR "federal reserve" OR opec OR dow',
            'language':'en','sortBy':'publishedAt','pageSize':40,'apiKey':NEWSAPI_KEY}, timeout=12).json()
        for a in r.get('articles', []):
            out.append({'t':a.get('title','') or '', 'd':a.get('description','') or '',
                        'f':(a.get('source') or {}).get('name','NewsAPI'), 'u':a.get('url','')})
    except Exception: pass
    try:
        r = requests.get('https://finnhub.io/api/v1/news',
                         params={'category':'general','token':FINNHUB_KEY}, timeout=12).json()
        if isinstance(r, list):
            for a in r[:40]:
                out.append({'t':a.get('headline','') or '', 'd':a.get('summary','') or '',
                            'f':a.get('source','Finnhub'), 'u':a.get('url','')})
    except Exception: pass
    if RSS_OK:
        for url in RSS:
            try:
                f = feedparser.parse(url)
                for e in f.entries[:15]:
                    out.append({'t':e.get('title','') or '', 'd':e.get('summary','')[:250],
                                'f':f.feed.get('title','RSS')[:20], 'u':e.get('link','')})
            except Exception: continue
    return out


def clasificar(n):
    txt = (n['t'] + ' ' + n['d']).lower()
    res = []
    for sim, claves in CLAVES_NOTICIAS.items():
        rel = sum(1 for k in claves if k in txt)
        if rel == 0: continue
        pos = sum(1 for k in PALABRAS_ALCISTA if k in txt)
        neg = sum(1 for k in PALABRAS_BAJISTA if k in txt)
        s = 'ALCISTA' if pos>neg else ('BAJISTA' if neg>pos else 'NEUTRO')
        res.append((sim, s, rel*2 + abs(pos-neg)))
    return sorted(res, key=lambda x: -x[2])


# ================================================================
# EVALUAR OPORTUNIDAD
# ================================================================
def evaluar(sim, noticias_sim):
    cfg = INSTRUMENTOS[sim]
    if not mt5.symbol_select(sim, True): return None
    pv = perfil_volumen(sim)
    if pv is None: return None
    precio = pv['precio']

    f5, pct5   = flujo(sim, 5)
    f15, pct15 = flujo(sim, 15)
    s_h1, n_h1 = sesgo(sim, mt5.TIMEFRAME_H1)
    s_d1, n_d1 = sesgo(sim, mt5.TIMEFRAME_D1, 120)
    sq5, ba5   = squeeze(sim, mt5.TIMEFRAME_M5)
    sq15, ba15 = squeeze(sim, mt5.TIMEFRAME_M15)

    # niveles fuertes cerca
    cercanos = [n for n in pv['niveles'] if n['fuerza'] >= 70 and abs(n['dist_pct']) <= 0.35]
    soporte   = [n for n in cercanos if n['dist_pct'] < 0]
    resistencia = [n for n in cercanos if n['dist_pct'] > 0]

    señales = []

    # --- COMPRA: en soporte fuerte con flujo comprador ---
    if soporte and pct5 >= 55 and s_d1 != 'BAJISTA':
        n = max(soporte, key=lambda x: x['fuerza'])
        señales.append({'tipo':'COMPRA','nivel':n['precio'],'fuerza':n['fuerza'],
                        'motivo':'precio en soporte ' + str(n['fuerza']) + '% con flujo comprador ' + str(pct5) + '%'})

    # --- VENTA: en resistencia fuerte con flujo vendedor ---
    if resistencia and pct5 <= 45 and s_d1 != 'ALCISTA':
        n = max(resistencia, key=lambda x: x['fuerza'])
        señales.append({'tipo':'VENTA','nivel':n['precio'],'fuerza':n['fuerza'],
                        'motivo':'precio en resistencia ' + str(n['fuerza']) + '% con flujo vendedor ' + str(100-pct5) + '%'})

    # --- RUPTURA con flujo ---
    if pct5 >= 68 and pct15 >= 58 and s_h1 == 'ALCISTA':
        señales.append({'tipo':'COMPRA','nivel':precio,'fuerza':0,
                        'motivo':'flujo comprador fuerte (' + str(pct5) + '%) con H1 alcista'})
    if pct5 <= 32 and pct15 <= 42 and s_h1 == 'BAJISTA':
        señales.append({'tipo':'VENTA','nivel':precio,'fuerza':0,
                        'motivo':'flujo vendedor fuerte (' + str(100-pct5) + '%) con H1 bajista'})

    # --- SQUEEZE disparando ---
    if sq15 == 'VERDE' and ba15 in ('AQUA','AMARILLA') and s_h1 != 'BAJISTA' and pct5 >= 55:
        señales.append({'tipo':'COMPRA','nivel':precio,'fuerza':0,
                        'motivo':'squeeze M15 disparo alcista + flujo ' + str(pct5) + '%'})
    if sq15 == 'VERDE' and ba15 in ('ROJA','AZUL') and s_h1 != 'ALCISTA' and pct5 <= 45:
        señales.append({'tipo':'VENTA','nivel':precio,'fuerza':0,
                        'motivo':'squeeze M15 disparo bajista + flujo ' + str(100-pct5) + '%'})

    # --- NOTICIA + TECNICO ---
    for n in noticias_sim:
        if n['sesgo'] == 'ALCISTA' and s_d1 == 'ALCISTA' and pct5 >= 52:
            señales.append({'tipo':'COMPRA','nivel':precio,'fuerza':0,
                            'motivo':'noticia alcista + D1 alcista','noticia':n['titulo']})
            break
        if n['sesgo'] == 'BAJISTA' and s_d1 == 'BAJISTA' and pct5 <= 48:
            señales.append({'tipo':'VENTA','nivel':precio,'fuerza':0,
                            'motivo':'noticia bajista + D1 bajista','noticia':n['titulo']})
            break

    return {'sim':sim,'nombre':cfg['nombre'],'precio':precio,'poc':pv['poc'],
            'f5':f5,'pct5':pct5,'f15':f15,'pct15':pct15,
            's_h1':s_h1,'n_h1':n_h1,'s_d1':s_d1,'n_d1':n_d1,
            'sq5':sq5,'ba5':ba5,'sq15':sq15,'ba15':ba15,
            'soportes':sorted([n for n in pv['niveles'] if n['dist_pct']<0 and n['fuerza']>=50],
                              key=lambda x:-x['dist_pct'])[:3],
            'resistencias':sorted([n for n in pv['niveles'] if n['dist_pct']>0 and n['fuerza']>=50],
                                  key=lambda x:x['dist_pct'])[:3],
            'señales':señales}


# ================================================================
# ESTADO (evitar alertas repetidas)
# ================================================================
def cargar_estado():
    if os.path.exists(ESTADO):
        try:
            with open(ESTADO,'r') as f: return json.load(f)
        except Exception: return {}
    return {}

def guardar_estado(e):
    try:
        with open(ESTADO,'w') as f: json.dump(e,f)
    except Exception: pass


# ================================================================
# PASADA
# ================================================================
def pasada(estado, avisar=True):
    if not mt5.initialize(MT5_PATH):
        log('MT5 no conecta'); return estado

    noticias = recoger_noticias()
    por_sim = {s: [] for s in INSTRUMENTOS}
    nuevas = 0
    for n in noticias:
        if not n['t']: continue
        h = hashlib.md5(n['t'].encode('utf-8','ignore')).hexdigest()[:10]
        if h in estado.get('noticias', {}): continue
        estado.setdefault('noticias', {})[h] = time.time()
        nuevas += 1
        cl = clasificar(n)
        if cl and cl[0][2] >= 3:
            sim, s, sc = cl[0]
            por_sim[sim].append({'titulo':n['t'][:120],'sesgo':s,'fuente':n['f'],'url':n['u']})

    ahora = datetime.now(UK).strftime('%H:%M')
    print('')
    print('=' * 78)
    print('MONITOR — ' + ahora + '   |  ' + str(nuevas) + ' noticias nuevas')
    print('=' * 78)

    alertas = []
    for sim in INSTRUMENTOS:
        r = evaluar(sim, por_sim.get(sim, []))
        if r is None:
            print(sim.ljust(11) + 'sin datos'); continue

        marca = '  >>> ' + ' | '.join(s['tipo'] for s in r['señales']) if r['señales'] else ''
        print('')
        print(r['nombre'].upper().ljust(9) + str(round(r['precio'], 3)).rjust(11) +
              '   D1 ' + r['s_d1'].ljust(8) + ' H1 ' + r['s_h1'].ljust(8) +
              ' flujo ' + str(r['pct5']) + '%/' + str(r['pct15']) + '%' + marca)
        if r['resistencias']:
            print('   R: ' + '  '.join(str(round(n['precio'],3)) + '(' + str(n['fuerza']) + '%)' for n in r['resistencias']))
        if r['soportes']:
            print('   S: ' + '  '.join(str(round(n['precio'],3)) + '(' + str(n['fuerza']) + '%)' for n in r['soportes']))
        print('   Squeeze M5 ' + str(r['sq5']) + '/' + str(r['ba5']) + '  M15 ' + str(r['sq15']) + '/' + str(r['ba15']))

        for s in r['señales']:
            print('   [' + s['tipo'] + '] ' + s['motivo'])
            clave = sim + '_' + s['tipo'] + '_' + str(round(s['nivel'], 2))
            ult = estado.get('alertas', {}).get(clave, 0)
            if time.time() - ult > 1800:      # no repetir la misma en 30 min
                estado.setdefault('alertas', {})[clave] = time.time()
                alertas.append((r, s))

    mt5.shutdown()

    if avisar and alertas:
        for r, s in alertas[:4]:
            emo = '🟢' if s['tipo'] == 'COMPRA' else '🔴'
            msg = (emo + ' <b>' + s['tipo'] + ' — ' + r['nombre'] + '</b>\n' +
                   'Precio: ' + str(round(r['precio'], 3)) + '\n\n' +
                   s['motivo'] + '\n\n' +
                   'D1: ' + r['s_d1'] + ' | H1: ' + r['s_h1'] + '\n' +
                   'Flujo: ' + str(r['pct5']) + '% (5m) / ' + str(r['pct15']) + '% (15m)\n')
            if r['resistencias']:
                msg += 'R: ' + ' '.join(str(round(n['precio'],3)) for n in r['resistencias'][:2]) + '\n'
            if r['soportes']:
                msg += 'S: ' + ' '.join(str(round(n['precio'],3)) for n in r['soportes'][:2]) + '\n'
            if 'noticia' in s:
                msg += '\n<i>' + s['noticia'][:150] + '</i>'
            telegram(msg)
            time.sleep(1)
        log('Enviadas ' + str(len(alertas)) + ' alertas')

    # limpiar noticias viejas
    corte = time.time() - 12*3600
    estado['noticias'] = {k:v for k,v in estado.get('noticias',{}).items() if v > corte}
    guardar_estado(estado)
    return estado


# ================================================================
# MAIN
# ================================================================
if __name__ == '__main__':
    arg = sys.argv[1].lower() if len(sys.argv) > 1 else ''
    print('=' * 78)
    print('MONITOR DE OPORTUNIDADES — Diversifica')
    print('Instrumentos: ' + ', '.join(v['nombre'] for v in INSTRUMENTOS.values()))
    print('=' * 78)

    c = chat_id()
    print('Telegram: ' + ('conectado (' + str(c) + ')' if c else 'SIN chat_id — envia /start al bot'))
    if not RSS_OK: print('AVISO: falta feedparser (pip install feedparser) — sin RSS')

    estado = cargar_estado()

    if arg == 'test':
        pasada(estado, avisar=False)
        print('')
        print('Prueba completada — sin envios')
        raise SystemExit

    mins = int(arg) if arg.isdigit() else 3
    print('Monitoreando cada ' + str(mins) + ' minutos. Ctrl+C para parar.')
    if c:
        telegram('<b>Monitor de oportunidades activo</b>\nOro, Dow, Nasdaq, Brent, Bitcoin\nCada ' + str(mins) + ' min')

    try:
        while True:
            estado = pasada(estado)
            time.sleep(mins * 60)
    except KeyboardInterrupt:
        print('')
        log('Monitor detenido')