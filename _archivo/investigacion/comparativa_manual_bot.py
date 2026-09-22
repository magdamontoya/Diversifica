# -*- coding: utf-8 -*-
# ================================================================
# COMPARATIVA — TRADING MANUAL vs BOT v15
# Periodo: 4 agosto 2026 hasta hoy
#
# Simula el bot sobre datos reales del mismo periodo
# y lo compara contra tu operativa real en metricas de
# rendimiento, riesgo, eficiencia y volatilidad
# ================================================================

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from collections import defaultdict
import pytz

UK_TZ = pytz.timezone('Europe/London')
ET_TZ = pytz.timezone('America/New_York')
MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'

DESDE = datetime(2026, 8, 4, tzinfo=UK_TZ)
HASTA = datetime.now(UK_TZ)
DIAS_ANIO = 252

# ---- parametros bot v15 ----
CAPITAL_BASE  = 8_000
LOTES_BASE    = 0.25
LOTES_MAX     = 5.0
PCT_COMPOUND  = 0.40
META_DIARIA   = 300
STOP_DIARIO   = 200
VIX_MAX       = 25.0
MAX_TRADES    = 3
SL_MULT       = 2.0
TP_MULT       = 3.0
D1_R, D1_L    = 5, 10

INSTRUMENTOS = ['XAUUSD', 'US30', 'NAS100']
BREAKOUT     = {'NAS100', 'US30'}
VALOR_PUNTO  = {'XAUUSD':100.0, 'US30':10.0, 'NAS100':10.0}
SPREADS      = {'XAUUSD':7.0,   'US30':7.0,  'NAS100':7.0}

mt5.initialize(MT5_PATH)

# ================================================================
# 1. TU OPERATIVA REAL
# ================================================================
deals = mt5.history_deals_get(DESDE, HASTA + timedelta(hours=3))
filas = []
depositos = 0.0
for d in deals:
    if d.type == 2:
        depositos += d.profit; continue
    if d.entry == 0: continue
    dt = datetime.fromtimestamp(d.time, tz=pytz.UTC).astimezone(UK_TZ)
    filas.append({'fecha':dt, 'dia':dt.date(), 'simbolo':d.symbol,
                  'volumen':d.volume,
                  'neto':d.profit + d.commission + d.swap,
                  'comision':d.commission, 'swap':d.swap})
manual = pd.DataFrame(filas).sort_values('fecha').reset_index(drop=True)

info = mt5.account_info()
cap_final_manual = info.balance
cap_inicial = cap_final_manual - manual['neto'].sum() - depositos

# ================================================================
# 2. SIMULACION DEL BOT
# ================================================================
def indicadores_h1(sim):
    mt5.symbol_select(sim, True)
    r = mt5.copy_rates_range(sim, mt5.TIMEFRAME_H1,
                             DESDE - timedelta(days=40), HASTA)
    if r is None or len(r) < 220: return None
    d = pd.DataFrame(r)
    d['time'] = pd.to_datetime(d['time'], unit='s', utc=True)
    d = d.set_index('time')
    c, h, l = d['close'], d['high'], d['low']
    d['SMA20'] = c.rolling(20).mean()
    d['SMA200'] = c.rolling(200).mean()
    dl = c.diff()
    g = dl.where(dl>0,0.0).rolling(14).mean()
    p = (-dl.where(dl<0,0.0)).rolling(14).mean()
    d['RSI'] = 100 - (100/(1 + g/p.replace(0,1e-10)))
    tr = pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    d['ATR'] = tr.rolling(14).mean()
    d['R_HIGH'] = h.shift(1).rolling(3).max()
    d['R_LOW']  = l.shift(1).rolling(3).min()
    return d.dropna()

def tendencia_d1(sim):
    r = mt5.copy_rates_range(sim, mt5.TIMEFRAME_D1,
                             DESDE - timedelta(days=90), HASTA)
    if r is None: return None
    d = pd.DataFrame(r)
    d['time'] = pd.to_datetime(d['time'], unit='s', utc=True)
    d = d.set_index('time')
    c = d['close']
    d['R'] = c.rolling(D1_R).mean(); d['L'] = c.rolling(D1_L).mean()
    d = d.dropna()
    def cl(row):
        if row['close'] > row['R'] and row['close'] > row['L']: return 'BUY'
        if row['close'] < row['R'] and row['close'] < row['L']: return 'SELL'
        return 'NEUTRO'
    return d.apply(cl, axis=1)

def barras_m15(sim):
    r = mt5.copy_rates_range(sim, mt5.TIMEFRAME_M15, DESDE, HASTA)
    if r is None or len(r) == 0: return None
    d = pd.DataFrame(r)
    d['time'] = pd.to_datetime(d['time'], unit='s', utc=True)
    return d.set_index('time')

H1, D1, M15 = {}, {}, {}
for s in INSTRUMENTOS:
    H1[s] = indicadores_h1(s); D1[s] = tendencia_d1(s); M15[s] = barras_m15(s)

disp = [s for s in INSTRUMENTOS if H1[s] is not None and M15[s] is not None]

def senal(sim, r, tend):
    close = float(r['close']); atr = float(r['ATR']); ap = atr/close*100
    if sim in BREAKOUT:
        if ap > 2.0: return 'NEUTRO'
        if tend=='BUY':  return 'BUY'  if close > float(r['R_HIGH']) else 'NEUTRO'
        if tend=='SELL': return 'SELL' if close < float(r['R_LOW'])  else 'NEUTRO'
        return 'NEUTRO'
    if sim == 'XAUUSD' and (ap > 1.5 or ap < 0.1): return 'NEUTRO'
    s20, s200, rsi = float(r['SMA20']), float(r['SMA200']), float(r['RSI'])
    if tend=='BUY':
        return 'BUY' if (close>s20 and close>s200 and 55<rsi<85) else 'NEUTRO'
    if tend=='SELL':
        return 'SELL' if (close<s20 and close<s200 and 25<rsi<45) else 'NEUTRO'
    return 'NEUTRO'

def calc_lotes(cap):
    f = max(1.0, 1.0 + PCT_COMPOUND*(cap/CAPITAL_BASE-1.0))
    return round(min(LOTES_BASE*f, LOTES_MAX), 2)

todas = sorted(set(t for s in disp for t in M15[s].index))
trades_bot=[]; abiertos=[]; pnl_dia_bot=defaultdict(float)
capital_bot = cap_inicial

for ts in todas:
    dia = ts.astimezone(UK_TZ).date(); et = ts.astimezone(ET_TZ)
    quedan=[]
    for t in abiertos:
        df = M15[t['sim']]
        if ts not in df.index: quedan.append(t); continue
        b = df.loc[ts]; hi, lo = float(b['high']), float(b['low'])
        fin=False
        if t['dir']=='BUY':
            if lo<=t['sl']:   t['res'],t['pnl']='SL',-t['per']; fin=True
            elif hi>=t['tp']: t['res'],t['pnl']='TP', t['gan']; fin=True
        else:
            if hi>=t['sl']:   t['res'],t['pnl']='SL',-t['per']; fin=True
            elif lo<=t['tp']: t['res'],t['pnl']='TP', t['gan']; fin=True
        if fin:
            n = t['pnl']-t['spread']
            pnl_dia_bot[dia]+=n; capital_bot+=n
            t['salida']=ts; trades_bot.append(t)
        else: quedan.append(t)
    abiertos=quedan

    if et.weekday()<5 and et.hour==16 and et.minute<15:
        for t in abiertos:
            df=M15[t['sim']]
            pc=float(df.loc[ts]['close']) if ts in df.index else t['precio']
            dif=(pc-t['precio']) if t['dir']=='BUY' else (t['precio']-pc)
            t['pnl']=dif*VALOR_PUNTO[t['sim']]*t['lotes']
            t['res']='CIERRE'; t['salida']=ts
            n=t['pnl']-t['spread']
            pnl_dia_bot[dia]+=n; capital_bot+=n
            trades_bot.append(t)
        abiertos=[]
        continue

    if et.weekday()>=5: continue
    if not (9<=et.hour<16): continue
    if pnl_dia_bot[dia]>=META_DIARIA or pnl_dia_bot[dia]<=-STOP_DIARIO: continue
    sims_ab={t['sim'] for t in abiertos}
    if len(sims_ab)>=MAX_TRADES: continue
    lotes = calc_lotes(capital_bot)

    for sim in disp:
        if sim in sims_ab: continue
        if len(sims_ab)>=MAX_TRADES: break
        h1=H1[sim]; prev=h1.index[h1.index<=ts]
        if len(prev)==0: continue
        r=h1.loc[prev[-1]]
        df=M15[sim]
        if ts not in df.index: continue
        close=float(df.loc[ts]['close'])
        if D1[sim] is None: continue
        fd=D1[sim].index[D1[sim].index<=ts]
        if len(fd)==0: continue
        d_=senal(sim, r, D1[sim].loc[fd[-1]])
        if d_=='NEUTRO': continue
        atr=float(r['ATR']); sld=atr*SL_MULT; tpd=atr*TP_MULT
        vp=VALOR_PUNTO[sim]
        gan=round(tpd*vp*lotes,2); per=round(sld*vp*lotes,2)
        spr=SPREADS[sim]*lotes
        if gan<=spr: continue
        abiertos.append({'sim':sim,'dir':d_,'entrada':ts,'salida':None,
            'precio':close,'sl':close-sld if d_=='BUY' else close+sld,
            'tp':close+tpd if d_=='BUY' else close-tpd,
            'lotes':lotes,'gan':gan,'per':per,'spread':spr,'res':None,'pnl':0})
        sims_ab.add(sim)

bot = pd.DataFrame([{'fecha':t['salida'], 'dia':t['salida'].astimezone(UK_TZ).date(),
                     'simbolo':t['sim'], 'volumen':t['lotes'],
                     'neto':t['pnl']-t['spread'], 'res':t['res']}
                    for t in trades_bot if t['salida'] is not None])

mt5.shutdown()

# ================================================================
# METRICAS
# ================================================================
def metricas(df, cap_ini, nombre):
    if df is None or len(df)==0: return None
    n = len(df)
    neto = df['neto'].sum()
    gan = df[df['neto']>0]['neto']; per = df[df['neto']<0]['neto']
    wr = len(gan)/n*100
    pf = gan.sum()/abs(per.sum()) if len(per) and per.sum()!=0 else float('inf')
    diario = df.groupby('dia')['neto'].sum().reset_index()
    diario['ret'] = diario['neto']/cap_ini
    nd = len(diario)
    med = diario['ret'].mean(); std = diario['ret'].std(ddof=1) if nd>1 else 0
    down = diario[diario['ret']<0]['ret']
    std_d = down.std(ddof=1) if len(down)>1 else 0
    sharpe = med/std*np.sqrt(DIAS_ANIO) if std else 0
    sortino = med/std_d*np.sqrt(DIAS_ANIO) if std_d else 0
    eq = cap_ini + df['neto'].cumsum()
    dd_abs = (eq - eq.cummax()).min()
    dd_pct = ((eq - eq.cummax())/eq.cummax()*100).min()
    return {'nombre':nombre,'n':n,'neto':neto,'ret_pct':neto/cap_ini*100,
            'wr':wr,'pf':pf,'exp':df['neto'].mean(),
            'mejor':df['neto'].max(),'peor':df['neto'].min(),
            'nd':nd,'med_d':med*100,'std_d':std*100,
            'vol_anual':std*np.sqrt(DIAS_ANIO)*100,
            'sharpe':sharpe,'sortino':sortino,
            'dd_abs':dd_abs,'dd_pct':dd_pct,
            'dias_pos':len(diario[diario['neto']>0]),
            'mejor_dia':diario['neto'].max(),'peor_dia':diario['neto'].min(),
            'lotes':df['volumen'].sum(),'lote_medio':df['volumen'].mean(),
            'calmar': abs(neto/dd_abs) if dd_abs else 0}

m_man = metricas(manual, cap_inicial, 'MANUAL')
m_bot = metricas(bot, cap_inicial, 'BOT v15')

print('=' * 78)
print('COMPARATIVA — TU OPERATIVA vs BOT v15')
print('Periodo: ' + DESDE.strftime('%d/%m/%Y') + ' -> ' + HASTA.strftime('%d/%m/%Y'))
print('Capital inicial: ' + str(round(cap_inicial,2)))
print('=' * 78)

if m_bot is None:
    print('El bot no habria hecho trades en el periodo')
else:
    filas_tabla = [
        ('RENDIMIENTO', None, None),
        ('  P&L neto',            f"{m_man['neto']:+,.2f}",    f"{m_bot['neto']:+,.2f}"),
        ('  Retorno %',           f"{m_man['ret_pct']:+.2f}%", f"{m_bot['ret_pct']:+.2f}%"),
        ('  Capital final',       f"{cap_inicial+m_man['neto']:,.2f}", f"{cap_inicial+m_bot['neto']:,.2f}"),
        ('', None, None),
        ('EFICIENCIA', None, None),
        ('  Trades',              str(m_man['n']),             str(m_bot['n'])),
        ('  Win rate',            f"{m_man['wr']:.1f}%",       f"{m_bot['wr']:.1f}%"),
        ('  Profit factor',       f"{m_man['pf']:.2f}",        f"{m_bot['pf']:.2f}"),
        ('  Expectativa/trade',   f"{m_man['exp']:+,.2f}",     f"{m_bot['exp']:+,.2f}"),
        ('  Lotes totales',       f"{m_man['lotes']:.2f}",     f"{m_bot['lotes']:.2f}"),
        ('  Lote medio',          f"{m_man['lote_medio']:.3f}",f"{m_bot['lote_medio']:.3f}"),
        ('', None, None),
        ('RIESGO', None, None),
        ('  Max drawdown',        f"{m_man['dd_abs']:,.2f}",   f"{m_bot['dd_abs']:,.2f}"),
        ('  Max drawdown %',      f"{m_man['dd_pct']:.2f}%",   f"{m_bot['dd_pct']:.2f}%"),
        ('  Peor trade',          f"{m_man['peor']:,.2f}",     f"{m_bot['peor']:,.2f}"),
        ('  Mejor trade',         f"{m_man['mejor']:+,.2f}",   f"{m_bot['mejor']:+,.2f}"),
        ('  Peor dia',            f"{m_man['peor_dia']:,.2f}", f"{m_bot['peor_dia']:,.2f}"),
        ('  Mejor dia',           f"{m_man['mejor_dia']:+,.2f}",f"{m_bot['mejor_dia']:+,.2f}"),
        ('', None, None),
        ('VOLATILIDAD', None, None),
        ('  Dias operados',       str(m_man['nd']),            str(m_bot['nd'])),
        ('  Dias positivos',      f"{m_man['dias_pos']}/{m_man['nd']}", f"{m_bot['dias_pos']}/{m_bot['nd']}"),
        ('  Retorno diario med',  f"{m_man['med_d']:+.3f}%",   f"{m_bot['med_d']:+.3f}%"),
        ('  Desv. estandar dia',  f"{m_man['std_d']:.3f}%",    f"{m_bot['std_d']:.3f}%"),
        ('  Volatilidad anual',   f"{m_man['vol_anual']:.1f}%",f"{m_bot['vol_anual']:.1f}%"),
        ('', None, None),
        ('AJUSTADO POR RIESGO', None, None),
        ('  Sharpe',              f"{m_man['sharpe']:.2f}",    f"{m_bot['sharpe']:.2f}"),
        ('  Sortino',             f"{m_man['sortino']:.2f}",   f"{m_bot['sortino']:.2f}"),
        ('  Calmar (ret/DD)',     f"{m_man['calmar']:.2f}",    f"{m_bot['calmar']:.2f}"),
    ]
    print(f"{'METRICA':<26} {'TU':>22} {'BOT v15':>22}")
    print('-' * 78)
    for et_, a, b in filas_tabla:
        if a is None:
            print('' if et_=='' else et_)
        else:
            print(f"{et_:<26} {a:>22} {b:>22}")

    # ---- por instrumento ----
    print('')
    print('=' * 78)
    print('POR INSTRUMENTO')
    print('=' * 78)
    print('TU:')
    g = manual.groupby('simbolo').agg(n=('neto','size'), neto=('neto','sum'),
                                      wr=('neto', lambda x: (x>0).mean()*100))
    for s, r in g.sort_values('neto', ascending=False).iterrows():
        print(f"  {s:<12} {int(r['n']):>4} trades | WR {r['wr']:>5.1f}% | {r['neto']:>+11,.2f}")
    print('')
    print('BOT:')
    gb = bot.groupby('simbolo').agg(n=('neto','size'), neto=('neto','sum'),
                                    wr=('neto', lambda x: (x>0).mean()*100))
    for s, r in gb.sort_values('neto', ascending=False).iterrows():
        print(f"  {s:<12} {int(r['n']):>4} trades | WR {r['wr']:>5.1f}% | {r['neto']:>+11,.2f}")

    # ---- dia a dia ----
    print('')
    print('=' * 78)
    print('DIA A DIA')
    print('=' * 78)
    dm = manual.groupby('dia')['neto'].sum()
    db = bot.groupby('dia')['neto'].sum()
    dias = sorted(set(dm.index) | set(db.index))
    print(f"{'FECHA':<14} {'TU':>13} {'BOT':>13} {'DIFERENCIA':>14}")
    print('-' * 60)
    am = ab = 0
    for d in dias:
        v1 = dm.get(d, 0); v2 = db.get(d, 0)
        am += v1; ab += v2
        print(f"{str(d):<14} {v1:>+13,.2f} {v2:>+13,.2f} {v1-v2:>+14,.2f}")
    print('-' * 60)
    print(f"{'ACUMULADO':<14} {am:>+13,.2f} {ab:>+13,.2f} {am-ab:>+14,.2f}")

    # ---- veredicto ----
    print('')
    print('=' * 78)
    print('LECTURA')
    print('=' * 78)
    if m_man['neto'] > m_bot['neto']:
        print(f"  RENDIMIENTO: ganas tu por {m_man['neto']-m_bot['neto']:+,.2f}")
    else:
        print(f"  RENDIMIENTO: gana el bot por {m_bot['neto']-m_man['neto']:+,.2f}")
    if m_man['sharpe'] > m_bot['sharpe']:
        print(f"  RIESGO/RETORNO: mejor tu (Sharpe {m_man['sharpe']:.2f} vs {m_bot['sharpe']:.2f})")
    else:
        print(f"  RIESGO/RETORNO: mejor el bot (Sharpe {m_bot['sharpe']:.2f} vs {m_man['sharpe']:.2f})")
    if abs(m_man['dd_pct']) < abs(m_bot['dd_pct']):
        print(f"  DRAWDOWN: menor el tuyo ({m_man['dd_pct']:.1f}% vs {m_bot['dd_pct']:.1f}%)")
    else:
        print(f"  DRAWDOWN: menor el del bot ({m_bot['dd_pct']:.1f}% vs {m_man['dd_pct']:.1f}%)")
    if m_man['vol_anual'] < m_bot['vol_anual']:
        print(f"  VOLATILIDAD: menor la tuya ({m_man['vol_anual']:.0f}% vs {m_bot['vol_anual']:.0f}%)")
    else:
        print(f"  VOLATILIDAD: menor la del bot ({m_bot['vol_anual']:.0f}% vs {m_man['vol_anual']:.0f}%)")
    print('')
    print(f"  Esfuerzo: {m_man['n']} decisiones tuyas vs {m_bot['n']} automaticas")
    print('=' * 78)