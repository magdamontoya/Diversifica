# -*- coding: utf-8 -*-
# ================================================================
# ANALISIS INSTITUCIONAL — Pepperstone desde 07/09/2026
#
# 7 bloques:
#   1. Rendimiento     Sharpe, Sortino, Calmar, profit factor
#   2. Riesgo          drawdown, VaR, exposicion
#   3. Por operacion   win rate, duracion, rachas, distribucion
#   4. Atribucion      instrumento, direccion, hora, tamano, TP
#   5. Conducta        duracion vs resultado, promediado, coberturas
#   6. Dimensionamiento  riesgo real, consistencia, Kelly
#   7. Comparacion     manual vs bot, vs no operar
#
# Uso:  python analisis_institucional.py
# ================================================================

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import pytz

MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'
UK = pytz.timezone('Europe/London')
ET = pytz.timezone('America/New_York')
INICIO = datetime(2026, 9, 7, tzinfo=pytz.UTC)
DEPOSITOS = 10500.0

if not mt5.initialize(MT5_PATH):
    print('Error MT5'); raise SystemExit

# ---------------- RECONSTRUIR OPERACIONES ----------------
deals = mt5.history_deals_get(INICIO, datetime.now(pytz.UTC) + timedelta(hours=6))
if not deals:
    print('Sin historial'); mt5.shutdown(); raise SystemExit

d = pd.DataFrame([{
    'ticket': x.ticket, 'position': x.position_id, 'time': x.time, 'type': x.type,
    'entry': x.entry, 'symbol': x.symbol, 'volume': x.volume, 'price': x.price,
    'profit': x.profit, 'commission': x.commission, 'swap': x.swap,
} for x in deals])
d['dt'] = pd.to_datetime(d['time'], unit='s', utc=True)
d = d[d['volume'] > 0].copy()

# emparejar aperturas con cierres por position_id
ops = []
for pid, g in d.groupby('position'):
    g = g.sort_values('dt')
    ab = g[g['entry'] == 0]
    ci = g[g['entry'] == 1]
    if len(ab) == 0 or len(ci) == 0: continue
    a = ab.iloc[0]; c = ci.iloc[-1]
    neto = g['profit'].sum() + g['commission'].sum() + g['swap'].sum()
    ops.append({
        'symbol': a['symbol'],
        'dir': 'BUY' if a['type'] == 0 else 'SELL',
        'volume': a['volume'],
        'apertura': a['dt'], 'cierre': c['dt'],
        'precio_ent': a['price'], 'precio_sal': c['price'],
        'minutos': (c['dt'] - a['dt']).total_seconds() / 60,
        'pnl': neto,
        'swap': g['swap'].sum(),
    })

t = pd.DataFrame(ops).sort_values('apertura').reset_index(drop=True)
if len(t) == 0:
    print('Sin operaciones cerradas'); mt5.shutdown(); raise SystemExit

t['uk'] = t['apertura'].dt.tz_convert(UK)
t['hora'] = t['uk'].dt.hour
t['dia'] = t['uk'].dt.date
t['dow'] = t['uk'].dt.day_name()
t['acum'] = t['pnl'].cumsum()
t['pico'] = t['acum'].cummax()
t['dd'] = t['acum'] - t['pico']
t['ganadora'] = t['pnl'] > 0

gan = t[t['ganadora']]
per = t[~t['ganadora']]

info = mt5.account_info()
pos = mt5.positions_get()
flotante = sum(p.profit for p in pos) if pos else 0.0

print('#' * 78)
print('ANALISIS INSTITUCIONAL — DIVERSIFICA')
print('Periodo: 07/09/2026 al ' + datetime.now(UK).strftime('%d/%m/%Y'))
print('#' * 78)

dias_totales = (t['cierre'].max() - t['apertura'].min()).days + 1
dias_op = t['dia'].nunique()

# ================================================================
# 1. RENDIMIENTO
# ================================================================
print('')
print('=' * 78)
print('1. RENDIMIENTO')
print('=' * 78)

realizado = t['pnl'].sum()
diario = t.groupby('dia')['pnl'].sum()
ret_d = diario / DEPOSITOS
sharpe  = (ret_d.mean()/ret_d.std()*np.sqrt(252)) if ret_d.std() > 0 else 0
neg = ret_d[ret_d < 0]
sortino = (ret_d.mean()/neg.std()*np.sqrt(252)) if len(neg) > 1 and neg.std() > 0 else 0
dd_max = t['dd'].min()
calmar = (realizado/DEPOSITOS) / (abs(dd_max)/DEPOSITOS) if dd_max != 0 else 0
pf = gan['pnl'].sum()/abs(per['pnl'].sum()) if len(per) and per['pnl'].sum() != 0 else 99

print('  Depositos:              ' + str(round(DEPOSITOS,2)))
print('  Balance:                ' + str(round(info.balance,2)))
print('  Equity:                 ' + str(round(info.equity,2)))
print('  Flotante abierto:       ' + str(round(flotante,2)))
print('')
print('  P&L REALIZADO:          ' + str(round(realizado,2)))
print('  P&L REAL (con abierto): ' + str(round(realizado + flotante,2)))
print('')
print('  Retorno realizado:      ' + str(round(realizado/DEPOSITOS*100,2)) + '%')
print('  Retorno real:           ' + str(round((info.equity-DEPOSITOS)/DEPOSITOS*100,2)) + '%')
print('')
print('  Dias operados:          ' + str(dias_op) + ' de ' + str(dias_totales))
print('  Media diaria:           ' + str(round(realizado/dias_op,2)))
print('')
print('  Sharpe (anualizado):    ' + str(round(sharpe,2)))
print('  Sortino:                ' + str(round(sortino,2)))
print('  Calmar:                 ' + str(round(calmar,2)))
print('  Profit factor:          ' + str(round(pf,2)))
print('  Expectativa/operacion:  ' + str(round(t['pnl'].mean(),2)))
print('')
print('  REFERENCIA: Sharpe >1 bueno, >2 excepcional')
print('              PF >1.5 solido, >2 muy bueno')

# ================================================================
# 2. RIESGO
# ================================================================
print('')
print('=' * 78)
print('2. RIESGO')
print('=' * 78)
print('  Drawdown maximo:        ' + str(round(dd_max,2)) + '  (' + str(round(dd_max/DEPOSITOS*100,2)) + '% del capital)')
print('  Peor operacion:         ' + str(round(t['pnl'].min(),2)))
print('  Mejor operacion:        ' + str(round(t['pnl'].max(),2)))
print('  Peor dia:               ' + str(round(diario.min(),2)))
print('  Mejor dia:              ' + str(round(diario.max(),2)))
print('  Volatilidad diaria:     ' + str(round(diario.std(),2)))
if len(diario) > 3:
    print('  VaR 95% diario:         ' + str(round(np.percentile(diario, 5),2)))
print('  Swap total pagado:      ' + str(round(t['swap'].sum(),2)))
print('')
print('  EQUITY vs BALANCE')
print('  Balance sube con cada cierre; equity incluye lo abierto.')
print('  Diferencia actual: ' + str(round(info.equity - info.balance,2)))
if info.equity < info.balance * 0.9:
    print('  >>> El flotante negativo representa mas del 10% del balance')

# ================================================================
# 3. POR OPERACION
# ================================================================
print('')
print('=' * 78)
print('3. ANALISIS POR OPERACION')
print('=' * 78)
print('  Operaciones cerradas:   ' + str(len(t)))
print('  Ganadoras:              ' + str(len(gan)) + '  (' + str(round(len(gan)/len(t)*100,1)) + '%)')
print('  Perdedoras:             ' + str(len(per)) + '  (' + str(round(len(per)/len(t)*100,1)) + '%)')
print('')
print('  Ganancia media:         ' + str(round(gan['pnl'].mean(),2)) if len(gan) else '')
print('  Perdida media:          ' + str(round(per['pnl'].mean(),2)) if len(per) else '')
if len(gan) and len(per):
    print('  Ratio gan/per:          ' + str(round(abs(gan['pnl'].mean()/per['pnl'].mean()),2)))
print('')
print('  DURACION')
print('  Media ganadoras:        ' + str(round(gan['minutos'].mean(),1)) + ' min' if len(gan) else '')
print('  Media perdedoras:       ' + str(round(per['minutos'].mean(),1)) + ' min' if len(per) else '')
print('  Mediana general:        ' + str(round(t['minutos'].median(),1)) + ' min')
print('  Mas larga:              ' + str(round(t['minutos'].max()/60,1)) + ' horas')
print('')
print('  DISTRIBUCION DE RESULTADOS')
bins = [-1e9,-500,-200,-100,-50,0,50,100,200,500,1e9]
lab  = ['< -500','-500 a -200','-200 a -100','-100 a -50','-50 a 0',
        '0 a 50','50 a 100','100 a 200','200 a 500','> 500']
t['rango'] = pd.cut(t['pnl'], bins=bins, labels=lab)
dist = t.groupby('rango', observed=False).agg(n=('pnl','size'), total=('pnl','sum'))
for idx, row in dist.iterrows():
    if row['n'] == 0: continue
    print('    ' + str(idx).ljust(14) + str(int(row['n'])).rjust(4) + '  ' + str(round(row['total'],2)).rjust(11) + '  ' + '#'*int(row['n']))
print('')
racha_g = racha_p = mx_g = mx_p = 0
for w in t['ganadora']:
    if w: racha_g += 1; racha_p = 0; mx_g = max(mx_g, racha_g)
    else: racha_p += 1; racha_g = 0; mx_p = max(mx_p, racha_p)
print('  Max ganadoras seguidas: ' + str(mx_g))
print('  Max perdedoras seguidas:' + str(mx_p))

# ================================================================
# 4. ATRIBUCION
# ================================================================
print('')
print('=' * 78)
print('4. ATRIBUCION')
print('=' * 78)

def tabla(campo, titulo, orden=None):
    print('')
    print('  ' + titulo)
    print('  ' + '-'*68)
    g2 = t.groupby(campo).agg(n=('pnl','size'), wr=('ganadora','mean'),
                              total=('pnl','sum'), media=('pnl','mean'),
                              dur=('minutos','median'))
    if orden: g2 = g2.reindex([o for o in orden if o in g2.index])
    else: g2 = g2.sort_values('total', ascending=False)
    print('  ' + 'CATEGORIA'.ljust(14) + 'N'.rjust(5) + 'WR%'.rjust(8) + 'TOTAL'.rjust(12) + 'MEDIA'.rjust(10) + 'DUR_MED'.rjust(10))
    for idx, row in g2.iterrows():
        print('  ' + str(idx).ljust(14) + str(int(row['n'])).rjust(5) +
              str(round(row['wr']*100,1)).rjust(8) + str(round(row['total'],2)).rjust(12) +
              str(round(row['media'],2)).rjust(10) + str(round(row['dur'],1)).rjust(10))

tabla('symbol', 'POR INSTRUMENTO')
tabla('dir', 'POR DIRECCION')
tabla('dow', 'POR DIA DE LA SEMANA')

print('')
print('  POR HORA DE ENTRADA (UK)')
print('  ' + '-'*68)
gh = t.groupby('hora').agg(n=('pnl','size'), wr=('ganadora','mean'), total=('pnl','sum'))
for idx, row in gh.iterrows():
    print('  ' + str(int(idx)).zfill(2) + ':00' + str(int(row['n'])).rjust(6) +
          str(round(row['wr']*100,1)).rjust(8) + '%' + str(round(row['total'],2)).rjust(12))

print('')
print('  POR TAMANO DE POSICION')
print('  ' + '-'*68)
t['banda_vol'] = pd.cut(t['volume'], bins=[0,0.3,0.6,1.5,3.5,100],
                        labels=['<=0.3','0.3-0.6','0.6-1.5','1.5-3.5','>3.5'])
gv = t.groupby('banda_vol', observed=False).agg(n=('pnl','size'), wr=('ganadora','mean'),
                                                total=('pnl','sum'), media=('pnl','mean'))
for idx, row in gv.iterrows():
    if row['n'] == 0: continue
    print('  ' + str(idx).ljust(10) + str(int(row['n'])).rjust(5) +
          str(round(row['wr']*100,1)).rjust(8) + '%' + str(round(row['total'],2)).rjust(12) +
          str(round(row['media'],2)).rjust(10))

# ================================================================
# 5. CONDUCTA
# ================================================================
print('')
print('=' * 78)
print('5. ANALISIS CONDUCTUAL')
print('=' * 78)

print('')
print('  DURACION vs RESULTADO')
print('  ' + '-'*68)
t['banda_dur'] = pd.cut(t['minutos'], bins=[0,5,15,60,240,1440,1e9],
                        labels=['<5 min','5-15 min','15-60 min','1-4 h','4-24 h','>1 dia'])
gd = t.groupby('banda_dur', observed=False).agg(n=('pnl','size'), wr=('ganadora','mean'),
                                                total=('pnl','sum'), media=('pnl','mean'))
for idx, row in gd.iterrows():
    if row['n'] == 0: continue
    marca = ''
    if row['total'] < 0: marca = '  <<< PIERDE'
    print('  ' + str(idx).ljust(12) + str(int(row['n'])).rjust(5) +
          str(round(row['wr']*100,1)).rjust(8) + '%' + str(round(row['total'],2)).rjust(12) +
          str(round(row['media'],2)).rjust(10) + marca)

corr = t['minutos'].corr(t['pnl'])
print('')
print('  Correlacion duracion/resultado: ' + str(round(corr,3)))
if corr < -0.2:
    print('  >>> NEGATIVA: cuanto mas dura una posicion, peor resultado')
elif corr > 0.2:
    print('  >>> POSITIVA: las posiciones largas funcionan mejor')
else:
    print('  >>> Sin relacion clara')

print('')
print('  DESPUES DE GANAR vs DESPUES DE PERDER')
print('  ' + '-'*68)
t['prev'] = t['ganadora'].shift()
for v, nombre in [(True,'Tras ganadora'), (False,'Tras perdedora')]:
    sub = t[t['prev'] == v]
    if len(sub) == 0: continue
    print('  ' + nombre.ljust(18) + str(len(sub)).rjust(4) + ' ops | WR ' +
          str(round(sub['ganadora'].mean()*100,1)).rjust(5) + '% | media ' +
          str(round(sub['pnl'].mean(),2)).rjust(9) + ' | vol med ' + str(round(sub['volume'].mean(),2)))

print('')
print('  COBERTURAS (largo y corto a la vez en el mismo instrumento)')
print('  ' + '-'*68)
solapes = 0
for sim in t['symbol'].unique():
    s = t[t['symbol'] == sim].sort_values('apertura')
    for i, a in s.iterrows():
        otros = s[(s['apertura'] < a['cierre']) & (s['cierre'] > a['apertura']) &
                  (s['dir'] != a['dir']) & (s.index != i)]
        solapes += len(otros)
print('  Solapes largo/corto detectados: ' + str(solapes//2))
print('  (cada solape congela el P&L y bloquea capital sin generar nada)')

# ================================================================
# 6. DIMENSIONAMIENTO
# ================================================================
print('')
print('=' * 78)
print('6. DIMENSIONAMIENTO')
print('=' * 78)
print('  Volumen medio:          ' + str(round(t['volume'].mean(),3)))
print('  Volumen mediano:        ' + str(round(t['volume'].median(),3)))
print('  Volumen maximo:         ' + str(round(t['volume'].max(),2)))
print('  Desviacion del volumen: ' + str(round(t['volume'].std(),3)))
cv = t['volume'].std()/t['volume'].mean() if t['volume'].mean() else 0
print('  Coef. de variacion:     ' + str(round(cv,2)))
if cv > 0.8:
    print('  >>> ALTA dispersion de tamanos — el sizing no es consistente')
corr_v = t['volume'].corr(t['pnl'])
print('')
print('  Correlacion tamano/resultado: ' + str(round(corr_v,3)))
if len(gan) and len(per):
    p_ = len(gan)/len(t)
    b_ = abs(gan['pnl'].mean()/per['pnl'].mean())
    kelly = p_ - (1-p_)/b_
    print('')
    print('  Kelly fraction:         ' + str(round(kelly,3)))
    print('  Kelly / 4 (prudente):   ' + str(round(kelly/4,3)))
    print('  = arriesgar ' + str(round(kelly/4*100,1)) + '% del capital por operacion')
    print('    sobre ' + str(round(DEPOSITOS,0)) + ' son ' + str(round(DEPOSITOS*kelly/4,2)) + ' por trade')

# ================================================================
# 7. COMPARACION
# ================================================================
print('')
print('=' * 78)
print('7. COMPARACION')
print('=' * 78)
print('  Tu operativa (realizado): ' + str(round(realizado,2)) + '  (' + str(round(realizado/DEPOSITOS*100,2)) + '%)')
print('  Tu operativa (real):      ' + str(round(info.equity-DEPOSITOS,2)) + '  (' + str(round((info.equity-DEPOSITOS)/DEPOSITOS*100,2)) + '%)')
print('  No haber operado:         0.00  (0%)')
print('')
print('  COMPRAR Y MANTENER desde el 07/09:')
for sim in ['XAUUSD','US30','NAS100','BTCUSD','SpotBrent']:
    if not mt5.symbol_select(sim, True): continue
    r = mt5.copy_rates_range(sim, mt5.TIMEFRAME_D1, INICIO, datetime.now(pytz.UTC))
    if r is None or len(r) < 2: continue
    dd2 = pd.DataFrame(r)
    ini = float(dd2['open'].iloc[0]); fin = float(dd2['close'].iloc[-1])
    print('    ' + sim.ljust(12) + str(round(ini,2)).rjust(11) + '  ->  ' + str(round(fin,2)).rjust(11) +
          '   ' + ('{:+.2f}'.format((fin-ini)/ini*100)).rjust(8) + '%')

# ================================================================
# RESUMEN
# ================================================================
print('')
print('#' * 78)
print('RESUMEN')
print('#' * 78)
mejor_dur = gd['total'].idxmax() if len(gd) else 'n/a'
peor_dur  = gd['total'].idxmin() if len(gd) else 'n/a'
mejor_ins = t.groupby('symbol')['pnl'].sum().idxmax()
peor_ins  = t.groupby('symbol')['pnl'].sum().idxmin()
print('  Win rate:                ' + str(round(len(gan)/len(t)*100,1)) + '%')
print('  Profit factor:           ' + str(round(pf,2)))
print('  Mejor banda de duracion: ' + str(mejor_dur))
print('  Peor banda de duracion:  ' + str(peor_dur))
print('  Mejor instrumento:       ' + mejor_ins)
print('  Peor instrumento:        ' + peor_ins)
print('  Drawdown maximo:         ' + str(round(dd_max/DEPOSITOS*100,2)) + '%')
print('  Correlacion duracion:    ' + str(round(corr,3)))
print('')
print('  Realizado ' + str(round(realizado,2)) + ' | Flotante ' + str(round(flotante,2)) +
      ' | NETO ' + str(round(realizado+flotante,2)))
print('#' * 78)

mt5.shutdown()