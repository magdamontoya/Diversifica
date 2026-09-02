# -*- coding: utf-8 -*-
# ================================================================
# ANALISIS COMPLETO DE PERFORMANCE — AGOSTO 2026
# Sharpe, Sortino, volatilidad, drawdown, expectativa, comisiones
# ================================================================

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import pytz

UK = pytz.timezone('Europe/London')
MT5_PATH = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'

INICIO = datetime(2026, 8, 1, tzinfo=UK)
FIN    = datetime.now(UK) + timedelta(hours=2)
DIAS_TRADING_ANIO = 252

mt5.initialize(MT5_PATH)
deals = mt5.history_deals_get(INICIO, FIN)
info = mt5.account_info()
balance_final = info.balance

if not deals:
    print('Sin operaciones en el periodo')
    mt5.shutdown()
    raise SystemExit

# ---------- construir dataframe ----------
filas = []
depositos = 0.0
for d in deals:
    if d.type == 2:          # deposito/retiro
        depositos += d.profit
        continue
    if d.entry == 0:         # apertura
        continue
    dt = datetime.fromtimestamp(d.time, tz=pytz.UTC).astimezone(UK)
    filas.append({
        'fecha': dt,
        'dia': dt.date(),
        'simbolo': d.symbol,
        'tipo': 'BUY' if d.type == 0 else 'SELL',
        'volumen': d.volume,
        'bruto': d.profit,
        'comision': d.commission,
        'swap': d.swap,
        'neto': d.profit + d.commission + d.swap,
    })

df = pd.DataFrame(filas).sort_values('fecha').reset_index(drop=True)
n = len(df)
capital_inicial = balance_final - df['neto'].sum() - depositos

print('=' * 74)
print('ANALISIS DE PERFORMANCE — AGOSTO 2026')
print('=' * 74)
print(f"  Periodo:            {df['fecha'].min().strftime('%d/%m')} - {df['fecha'].max().strftime('%d/%m/%Y')}")
print(f"  Capital inicial:    {capital_inicial:>12,.2f}")
print(f"  Capital final:      {balance_final:>12,.2f}")
if depositos != 0:
    print(f"  Depositos/retiros:  {depositos:>12,.2f}")

# ================= RESULTADO =================
bruto = df['bruto'].sum()
com   = df['comision'].sum()
swp   = df['swap'].sum()
neto  = df['neto'].sum()
ret_pct = neto / capital_inicial * 100

print('')
print('-' * 74)
print('RESULTADO')
print('-' * 74)
print(f"  Trades cerrados:    {n:>12}")
print(f"  P&L bruto:          {bruto:>12,.2f}")
print(f"  Comisiones:         {com:>12,.2f}")
print(f"  Swap:               {swp:>12,.2f}")
print(f"  P&L NETO:           {neto:>12,.2f}")
print(f"  RETORNO:            {ret_pct:>11.2f}%")
print(f"  Costos / P&L bruto: {abs(com+swp)/abs(bruto)*100 if bruto else 0:>11.2f}%")

# ================= ESTADISTICAS DE TRADE =================
gan = df[df['neto'] > 0]['neto']
per = df[df['neto'] < 0]['neto']
wr = len(gan)/n*100 if n else 0
avg_g = gan.mean() if len(gan) else 0
avg_p = per.mean() if len(per) else 0
pf = gan.sum()/abs(per.sum()) if len(per) and per.sum() != 0 else float('inf')
expectativa = df['neto'].mean()

print('')
print('-' * 74)
print('ESTADISTICAS POR TRADE')
print('-' * 74)
print(f"  Ganadores:          {len(gan):>12}  ({wr:.1f}%)")
print(f"  Perdedores:         {len(per):>12}  ({100-wr:.1f}%)")
print(f"  Ganancia media:     {avg_g:>12,.2f}")
print(f"  Perdida media:      {avg_p:>12,.2f}")
print(f"  Ratio G/P:          {abs(avg_g/avg_p) if avg_p else 0:>12.2f}")
print(f"  Profit factor:      {pf:>12.2f}")
print(f"  Expectativa/trade:  {expectativa:>12,.2f}")
print(f"  Mejor trade:        {df['neto'].max():>12,.2f}")
print(f"  Peor trade:         {df['neto'].min():>12,.2f}")

# rachas
rachas_g = rachas_p = max_g = max_p = 0
for v in df['neto']:
    if v > 0:
        rachas_g += 1; rachas_p = 0; max_g = max(max_g, rachas_g)
    else:
        rachas_p += 1; rachas_g = 0; max_p = max(max_p, rachas_p)
print(f"  Racha ganadora max: {max_g:>12}")
print(f"  Racha perdedora max:{max_p:>12}")

# ================= VOLATILIDAD Y RIESGO =================
diario = df.groupby('dia')['neto'].sum().reset_index()
diario['ret'] = diario['neto'] / capital_inicial
n_dias = len(diario)

media_d = diario['ret'].mean()
std_d   = diario['ret'].std(ddof=1) if n_dias > 1 else 0
downside = diario[diario['ret'] < 0]['ret']
std_down = downside.std(ddof=1) if len(downside) > 1 else 0

sharpe = (media_d/std_d*np.sqrt(DIAS_TRADING_ANIO)) if std_d else 0
sortino = (media_d/std_down*np.sqrt(DIAS_TRADING_ANIO)) if std_down else 0
vol_anual = std_d*np.sqrt(DIAS_TRADING_ANIO)*100

# drawdown sobre curva de equity por trade
eq = capital_inicial + df['neto'].cumsum()
pico = eq.cummax()
dd_abs = (eq - pico)
dd_pct = (dd_abs/pico*100)
max_dd_abs = dd_abs.min()
max_dd_pct = dd_pct.min()

# VaR historico
var95 = np.percentile(df['neto'], 5)
var99 = np.percentile(df['neto'], 1)

print('')
print('-' * 74)
print('VOLATILIDAD Y RIESGO')
print('-' * 74)
print(f"  Dias operados:      {n_dias:>12}")
print(f"  Retorno diario med: {media_d*100:>11.3f}%")
print(f"  Desv. estandar dia: {std_d*100:>11.3f}%")
print(f"  Volatilidad anual:  {vol_anual:>11.2f}%")
print(f"  SHARPE (anualiz.):  {sharpe:>12.2f}")
print(f"  SORTINO (anualiz.): {sortino:>12.2f}")
print(f"  Max drawdown:       {max_dd_abs:>12,.2f}  ({max_dd_pct:.2f}%)")
print(f"  VaR 95% por trade:  {var95:>12,.2f}")
print(f"  VaR 99% por trade:  {var99:>12,.2f}")
if abs(max_dd_abs) > 0:
    print(f"  Calmar (ret/DD):    {abs(neto/max_dd_abs):>12.2f}")

# ================= POR INSTRUMENTO =================
print('')
print('-' * 74)
print('POR INSTRUMENTO')
print('-' * 74)
print(f"  {'SIMBOLO':<12} {'N':>5} {'WR%':>7} {'NETO':>12} {'MEDIA':>10} {'PEOR':>11}")
g = df.groupby('simbolo').agg(
    n=('neto','size'),
    neto=('neto','sum'),
    media=('neto','mean'),
    peor=('neto','min'),
    wr=('neto', lambda x: (x>0).mean()*100)
).sort_values('neto', ascending=False)
for s, r in g.iterrows():
    print(f"  {s:<12} {int(r['n']):>5} {r['wr']:>7.1f} {r['neto']:>+12,.2f} "
          f"{r['media']:>+10,.2f} {r['peor']:>+11,.2f}")

# ================= POR DIA =================
print('')
print('-' * 74)
print('POR DIA')
print('-' * 74)
acum = capital_inicial
for _, r in diario.iterrows():
    acum += r['neto']
    barra = '+' * min(int(abs(r['neto'])/50), 20) if r['neto'] > 0 else '-' * min(int(abs(r['neto'])/50), 20)
    print(f"  {str(r['dia'])}  {r['neto']:>+10,.2f}  {acum:>10,.2f}  {barra}")

pos_d = len(diario[diario['neto'] > 0])
print('')
print(f"  Dias positivos:     {pos_d} / {n_dias}  ({pos_d/n_dias*100:.1f}%)")
print(f"  Mejor dia:          {diario['neto'].max():>+12,.2f}")
print(f"  Peor dia:           {diario['neto'].min():>+12,.2f}")

# ================= POR TAMANO =================
print('')
print('-' * 74)
print('POR TAMANO DE POSICION')
print('-' * 74)
df['rango'] = pd.cut(df['volumen'], bins=[0,0.15,0.25,0.5,1.0,100],
                     labels=['<=0.15','0.16-0.25','0.26-0.50','0.51-1.0','>1.0'])
gt = df.groupby('rango', observed=True).agg(
    n=('neto','size'), neto=('neto','sum'), media=('neto','mean'),
    wr=('neto', lambda x: (x>0).mean()*100))
print(f"  {'LOTES':<12} {'N':>5} {'WR%':>7} {'NETO':>12} {'MEDIA':>10}")
for s, r in gt.iterrows():
    print(f"  {str(s):<12} {int(r['n']):>5} {r['wr']:>7.1f} {r['neto']:>+12,.2f} {r['media']:>+10,.2f}")

# ================= INTERPRETACION =================
print('')
print('=' * 74)
print('LECTURA')
print('=' * 74)
if sharpe > 2:      s_txt = 'excelente'
elif sharpe > 1:    s_txt = 'bueno'
elif sharpe > 0:    s_txt = 'positivo pero bajo'
else:               s_txt = 'negativo'
print(f"  Sharpe {sharpe:.2f} — {s_txt}")
print(f"    (>1 bueno, >2 muy bueno, >3 excepcional)")
print('')
if pf > 1.5:    p_txt = 'solido'
elif pf > 1.2:  p_txt = 'aceptable'
elif pf > 1:    p_txt = 'marginal'
else:           p_txt = 'perdedor'
print(f"  Profit factor {pf:.2f} — {p_txt}")
print(f"    (>1.5 solido, >2 muy bueno)")
print('')
print(f"  Expectativa {expectativa:+,.2f} por trade")
print(f"    Con {n} trades en el mes")
print('')
print(f"  Costos: {abs(com+swp):,.2f} ({abs(com+swp)/abs(bruto)*100 if bruto else 0:.1f}% del bruto)")

mt5.shutdown()
print('')
print('=' * 74)