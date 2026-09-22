# -*- coding: utf-8 -*-
# ================================================================
# BACKTEST — ESTRATEGIA "¿ENTRO O NO?"
#
# Reproduce las 6 condiciones del validador sobre datos historicos
# y mide si el sistema habria sido rentable.
#
# Compara tambien variantes del filtro para ver cual funciona.
#
# Uso:
#   python backtest_entro.py           -> 30 dias
#   python backtest_entro.py 60        -> 60 dias
#   python backtest_entro.py 120       -> 120 dias
# ================================================================

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import sys
from datetime import datetime, timedelta
import pytz

MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'
UK = pytz.timezone('Europe/London')
DIAS = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 30

VP    = {'XAUUSD':100.0,'US30':1.0,'NAS100':1.0,'SpotBrent':100.0,'BTCUSD':1.0}
SPR   = {'XAUUSD':23.0,'US30':2.3,'NAS100':1.3,'SpotBrent':5.2,'BTCUSD':18.0}
LOTES = {'XAUUSD':0.2,'US30':2.0,'NAS100':2.0,'SpotBrent':2.0,'BTCUSD':0.4}
NOM   = {'XAUUSD':'Oro','US30':'Dow','NAS100':'Nasdaq','SpotBrent':'Brent','BTCUSD':'Bitcoin'}

MAX_HORAS = 8       # cierre forzado si no toca SL ni TP

if not mt5.initialize(MT5_PATH):
    print('Error MT5'); raise SystemExit

hasta = datetime.now(pytz.UTC)
desde = hasta - timedelta(days=DIAS + 30)

# ---------------- CARGA ----------------
def preparar(sim):
    r5 = mt5.copy_rates_range(sim, mt5.TIMEFRAME_M5, desde, hasta)
    r1 = mt5.copy_rates_range(sim, mt5.TIMEFRAME_H1, desde, hasta)
    rd = mt5.copy_rates_range(sim, mt5.TIMEFRAME_D1, desde - timedelta(days=40), hasta)
    if r5 is None or r1 is None or rd is None: return None

    def ind(df):
        c,h,l = df['close'],df['high'],df['low']
        ma10 = c.rolling(10).mean(); ma20 = c.rolling(20).mean()
        dl = c.diff()
        g = dl.where(dl>0,0.0).rolling(14).mean(); p = (-dl.where(dl<0,0.0)).rolling(14).mean()
        df['RSI'] = 100-(100/(1+g/p.replace(0,1e-10)))
        e12 = c.ewm(span=12,adjust=False).mean(); e26 = c.ewm(span=26,adjust=False).mean()
        mac = e12-e26; sig = mac.ewm(span=9,adjust=False).mean()
        ll = l.rolling(14).min(); hh = h.rolling(14).max()
        st = (c-ll)/(hh-ll).replace(0,1e-9)*100
        ao = c.rolling(5).mean()-c.rolling(34).mean()
        df['N'] = ((ma10>ma20).astype(int) + (df['RSI']>30).astype(int) +
                   (mac>sig).astype(int) + (st>50).astype(int) + (ao>0).astype(int))
        tr = pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
        df['ATR'] = tr.rolling(14).mean()
        return df

    m5 = pd.DataFrame(r5); m5['time']=pd.to_datetime(m5['time'],unit='s',utc=True); m5=m5.set_index('time').sort_index()
    m5 = ind(m5)
    rg = (m5['high']-m5['low']).replace(0,1e-9)
    m5['delta'] = ((m5['close']-m5['low'])/rg - (m5['high']-m5['close'])/rg) * m5['tick_volume']
    m5['comp'] = ((m5['close']-m5['low'])/rg*m5['tick_volume'])
    m5['vend'] = ((m5['high']-m5['close'])/rg*m5['tick_volume'])
    # flujo 5min = 1 vela M5 ; flujo 15min = 3 velas
    m5['f5']  = m5['comp'].rolling(1).sum()/(m5['comp'].rolling(1).sum()+m5['vend'].rolling(1).sum()).replace(0,1e-9)*100
    m5['f15'] = m5['comp'].rolling(3).sum()/(m5['comp'].rolling(3).sum()+m5['vend'].rolling(3).sum()).replace(0,1e-9)*100

    h1 = pd.DataFrame(r1); h1['time']=pd.to_datetime(h1['time'],unit='s',utc=True); h1=h1.set_index('time').sort_index()
    h1 = ind(h1)
    h1['ATR_REL'] = h1['ATR']/h1['ATR'].rolling(200).mean()
    h1['sesgo'] = np.where(h1['N']>=4,'ALCISTA',np.where(h1['N']<=1,'BAJISTA','MIXTO'))

    d1 = pd.DataFrame(rd); d1['time']=pd.to_datetime(d1['time'],unit='s',utc=True); d1=d1.set_index('time').sort_index()
    d1 = ind(d1)
    d1['sesgo'] = np.where(d1['N']>=4,'ALCISTA',np.where(d1['N']<=1,'BAJISTA','MIXTO'))

    return {'m5':m5.dropna(), 'h1':h1.dropna(), 'd1':d1.dropna()}

DATOS = {}
print('='*84)
print('BACKTEST — ESTRATEGIA "¿ENTRO O NO?"   ULTIMOS ' + str(DIAS) + ' DIAS')
print('='*84)
for sim in VP:
    if not mt5.symbol_select(sim, True): continue
    d = preparar(sim)
    if d is None: print(sim.ljust(11)+'sin datos'); continue
    DATOS[sim] = d
    print(sim.ljust(11) + str(len(d['m5'])).rjust(7) + ' velas M5')
mt5.shutdown()
if not DATOS: raise SystemExit('Sin datos')

corte = hasta - timedelta(days=DIAS)


# ---------------- NIVELES (perfil de volumen rolling) ----------------
def niveles_en(h1, ts, precio, horas=96, paso_pct=0.25):
    ventana = h1[h1.index <= ts].tail(horas)
    if len(ventana) < 20: return []
    paso = precio*paso_pct/100
    lo, hi = float(ventana['low'].min()), float(ventana['high'].max())
    if paso <= 0 or hi <= lo: return []
    niv = np.arange(np.floor(lo/paso)*paso, np.ceil(hi/paso)*paso+paso, paso)
    perf = {round(n,4):0.0 for n in niv}
    for _, v in ventana.iterrows():
        l_,h_ = float(v['low']), float(v['high'])
        dentro = [n for n in perf if l_ <= n <= h_]
        if not dentro: continue
        pn = float(v['tick_volume'])/len(dentro)
        for n in dentro: perf[n] += pn
    maxv = max(perf.values()) if perf else 0
    if maxv == 0: return []
    return [{'precio':n,'fuerza':v/maxv*100,'dist':(n-precio)/precio*100} for n,v in perf.items()]


# ---------------- MOTOR ----------------
def correr(exigir_nivel=True, exigir_flujo=True, min_cond=5, max_horas=MAX_HORAS):
    trades = []
    for sim, D in DATOS.items():
        m5, h1, d1 = D['m5'], D['h1'], D['d1']
        idx = m5.index[m5.index >= corte]
        lotes = LOTES[sim]; vp = VP[sim]; spr = SPR[sim]
        ultimo_cierre = None
        cache_niv = {}

        for ts in idx:
            if ultimo_cierre and ts <= ultimo_cierre: continue
            f = m5.loc[ts]
            precio = float(f['close'])

            ph1 = h1.index[h1.index <= ts]
            pd1 = d1.index[d1.index <= ts]
            if len(ph1)==0 or len(pd1)==0: continue
            rh1 = h1.loc[ph1[-1]]; rd1 = d1.loc[pd1[-1]]
            s_h1 = rh1['sesgo']; s_d1 = rd1['sesgo']
            ar = float(rh1['ATR_REL']) if pd.notna(rh1['ATR_REL']) else 1.0
            atr_h1 = float(rh1['ATR'])
            rsi_m5 = float(f['RSI']); f5 = float(f['f5'])

            # niveles: recalcular cada hora
            clave = (sim, ph1[-1])
            if clave not in cache_niv:
                cache_niv.clear()
                cache_niv[clave] = niveles_en(h1, ts, precio)
            nvs = cache_niv[clave]
            cerca = [n for n in nvs if n['fuerza'] >= 70 and abs(n['dist']) <= 0.35]
            sop = [n for n in cerca if n['dist'] < 0]
            res = [n for n in cerca if n['dist'] > 0]

            for direccion in ['BUY','SELL']:
                c1 = (s_d1 == 'ALCISTA') if direccion=='BUY' else (s_d1 == 'BAJISTA')
                c2 = (s_h1 != 'BAJISTA') if direccion=='BUY' else (s_h1 != 'ALCISTA')
                c3 = len(sop)>0 if direccion=='BUY' else len(res)>0
                c4 = (f5 >= 55) if direccion=='BUY' else (f5 <= 45)
                c5 = (rsi_m5 < 72) if direccion=='BUY' else (rsi_m5 > 28)
                c6 = 0.6 <= ar <= 1.6
                cond = [c1,c2,c3,c4,c5,c6]
                n_ok = sum(cond)

                if not c1 or not c5: continue
                if exigir_nivel and not c3: continue
                if exigir_flujo and not c4: continue
                if n_ok < min_cond: continue

                # SL y TP desde niveles, con respaldo en ATR
                if direccion=='BUY':
                    arr = sorted([n for n in nvs if n['dist']>0.1 and n['fuerza']>=60], key=lambda x:x['dist'])
                    aba = sorted([n for n in nvs if n['dist']<-0.1 and n['fuerza']>=60], key=lambda x:-x['dist'])
                    tp = arr[0]['precio'] if arr else precio + atr_h1*1.5
                    sl = aba[0]['precio'] if aba else precio - atr_h1*1.0
                else:
                    aba = sorted([n for n in nvs if n['dist']<-0.1 and n['fuerza']>=60], key=lambda x:-x['dist'])
                    arr = sorted([n for n in nvs if n['dist']>0.1 and n['fuerza']>=60], key=lambda x:x['dist'])
                    tp = aba[0]['precio'] if aba else precio - atr_h1*1.5
                    sl = arr[0]['precio'] if arr else precio + atr_h1*1.0

                # descartar si el R:R es malo
                r_ = abs(precio-sl); b_ = abs(tp-precio)
                if r_ <= 0 or b_/r_ < 0.8: continue

                # simular
                fut = m5[(m5.index > ts) & (m5.index <= ts + timedelta(hours=max_horas))]
                res_ = None
                for t2, v2 in fut.iterrows():
                    hi_, lo_ = float(v2['high']), float(v2['low'])
                    if direccion=='BUY':
                        if lo_ <= sl: res_ = ('SL', sl, t2); break
                        if hi_ >= tp: res_ = ('TP', tp, t2); break
                    else:
                        if hi_ >= sl: res_ = ('SL', sl, t2); break
                        if lo_ <= tp: res_ = ('TP', tp, t2); break
                if res_ is None:
                    if len(fut)==0: continue
                    res_ = ('TIEMPO', float(fut['close'].iloc[-1]), fut.index[-1])

                dif = (res_[1]-precio) if direccion=='BUY' else (precio-res_[1])
                pnl = dif*vp*lotes - spr*lotes
                trades.append({'sim':sim,'dir':direccion,'hora':ts,'ent':precio,'out':res_[1],
                               'res':res_[0],'pnl':pnl,'cond':n_ok,'salida':res_[2]})
                ultimo_cierre = res_[2]
                break

    if not trades: return None
    t = pd.DataFrame(trades).sort_values('hora')
    t['acum'] = t['pnl'].cumsum(); t['pico'] = t['acum'].cummax(); t['dd'] = t['acum']-t['pico']
    g = t[t['pnl']>0]
    return {'df':t,'trades':len(t),'WR':round(len(g)/len(t)*100,1),
            'PnL':round(t['pnl'].sum(),2),'exp':round(t['pnl'].mean(),2),
            'DD':round(t['dd'].min(),2),
            'PF':round(g['pnl'].sum()/abs(t[t['pnl']<=0]['pnl'].sum()),2) if len(t[t['pnl']<=0]) else 99}


# ---------------- VARIANTES ----------------
print('')
print('='*84)
print('COMPARATIVA DE FILTROS')
print('='*84)
variantes = [
    ('COMPLETO (nivel + flujo, 5/6)',  True,  True,  5),
    ('Sin exigir flujo (5/6)',         True,  False, 5),
    ('Sin exigir nivel (5/6)',         False, True,  5),
    ('Solo D1 + momentum (4/6)',       False, False, 4),
    ('Muy estricto (6/6)',             True,  True,  6),
]
res = []
guardados = {}
for nombre, en, ef, mc in variantes:
    r = correr(en, ef, mc)
    if r is None:
        res.append({'filtro':nombre,'trades':0,'WR':0,'PnL':0,'exp':0,'PF':0,'DD':0}); continue
    guardados[nombre] = r
    res.append({'filtro':nombre,'trades':r['trades'],'WR':r['WR'],'PnL':r['PnL'],
                'exp':r['exp'],'PF':r['PF'],'DD':r['DD']})
print(pd.DataFrame(res).to_string(index=False))

# ---------------- DETALLE DEL COMPLETO ----------------
mejor = guardados.get('COMPLETO (nivel + flujo, 5/6)')
if mejor:
    t = mejor['df']
    print('')
    print('='*84)
    print('DETALLE — FILTRO COMPLETO')
    print('='*84)
    print('  HORA UK      | INSTR   | DIR  | ENTRADA    | SALIDA     | RES     | COND | P&L')
    print('  ' + '-'*78)
    for _, r in t.iterrows():
        print('  ' + r['hora'].tz_convert(UK).strftime('%d/%m %H:%M').ljust(12) + ' | ' +
              NOM[r['sim']].ljust(7) + ' | ' + r['dir'].ljust(4) + ' | ' +
              str(round(r['ent'],2)).ljust(10) + ' | ' + str(round(r['out'],2)).ljust(10) + ' | ' +
              str(r['res']).ljust(7) + ' | ' + str(r['cond']).rjust(4) + ' | ' +
              str(round(r['pnl'],2)).rjust(9))
    print('  ' + '-'*78)
    print('  Trades ' + str(mejor['trades']) + ' | WR ' + str(mejor['WR']) + '% | PF ' + str(mejor['PF']) +
          ' | P&L ' + str(mejor['PnL']) + ' | DD ' + str(mejor['DD']))
    print('')
    print('  POR INSTRUMENTO')
    for s in sorted(t['sim'].unique()):
        x = t[t['sim']==s]; w = len(x[x['pnl']>0])/len(x)*100
        print('    ' + NOM[s].ljust(9) + str(len(x)).rjust(3) + ' | WR ' + str(round(w,1)).rjust(5) +
              '% | ' + str(round(x['pnl'].sum(),2)).rjust(10))
    print('')
    print('  POR TIPO DE SALIDA')
    for r_ in t['res'].unique():
        x = t[t['res']==r_]
        print('    ' + str(r_).ljust(9) + str(len(x)).rjust(3) + ' | ' + str(round(x['pnl'].sum(),2)).rjust(10))
    print('')
    print('  POR NUMERO DE CONDICIONES')
    for c in sorted(t['cond'].unique()):
        x = t[t['cond']==c]; w = len(x[x['pnl']>0])/len(x)*100
        print('    ' + str(c) + '/6  ' + str(len(x)).rjust(3) + ' | WR ' + str(round(w,1)).rjust(5) +
              '% | ' + str(round(x['pnl'].sum(),2)).rjust(10))

print('')
print('='*84)
print('Lotes usados: ' + str(LOTES))
print('='*84)
# ---------------- SL/TP POR ATR ----------------
print('')
print('='*84)
print('COMPARATIVA SL/TP POR ATR  (filtro completo, 5/6)')
print('='*84)
res2 = []
for slm, tpm in [(1.0,1.5),(1.5,2.0),(2.0,3.0),(2.5,3.0),(3.0,3.0),(2.0,4.0),(1.5,3.0)]:
    r = correr(True, True, 5, MAX_HORAS, slm, tpm)
    if r is None: continue
    res2.append({'SL':str(slm)+'xATR','TP':str(tpm)+'xATR','trades':r['trades'],
                 'WR':r['WR'],'PF':r['PF'],'PnL':r['PnL'],'exp':r['exp'],'DD':r['DD']})
if res2:
    print(pd.DataFrame(res2).sort_values('PnL', ascending=False).to_string(index=False))
print('='*84)
