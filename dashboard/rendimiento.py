# -*- coding: utf-8 -*-
# ================================================================
# RENDIMIENTO.PY — las metricas que mira un inversor institucional
#
#   Metricas:     Sharpe, Sortino, Calmar, drawdown, tiempo bajo el agua,
#                 tabla mensual
#   Atribucion:   de donde sale cada dolar (instrumento, hora, dia, duracion,
#                 tamano, manual o bot, y como se cerro la operacion)
#   Costes:       spread, comisiones y swap frente al beneficio bruto
#   Cumplimiento: que operaciones respetaron tus reglas y cuales no
# ================================================================

from datetime import timedelta

import numpy as np
import pandas as pd

import analisis as A

REGLAS = dict(riesgo_max_pct=1.0, max_posiciones=1, max_instrumentos_dia=2,
              ventana=(10.0, 22.0), max_perdidas_dia=3, perdida_max_dia_pct=3.0)


# ================================================================
# CURVA Y METRICAS
# ================================================================
MIN_DIAS_RATIOS = 60          # por debajo de esto, anualizar no significa nada


def curva_diaria(mov, balance, equity_actual=None):
    """Balance al cierre de cada dia y rentabilidad diaria sin contar depositos."""
    if len(mov) == 0:
        return pd.DataFrame()
    m = mov.copy()
    m['dia'] = pd.to_datetime(m['t']).dt.normalize()
    fin = m.groupby('dia')['balance'].last()
    dep = pd.Series(0.0, index=fin.index)
    if len(balance):
        b = balance.copy(); b['dia'] = pd.to_datetime(b['t']).dt.normalize()
        d = b.groupby('dia')['importe'].sum()
        dep = dep.add(d, fill_value=0).reindex(fin.index).fillna(0)
    base = float(mov['balance_inicial'].iloc[0]) if 'balance_inicial' in mov.columns else float(fin.iloc[0])
    prev = fin.shift(1).fillna(base)
    ret = (fin - prev - dep) / prev.replace(0, np.nan)      # rentabilidad sin contar depositos
    ret = ret.replace([np.inf, -np.inf], np.nan)
    c = pd.DataFrame(dict(balance=fin, deposito=dep, retorno=ret.fillna(0)))
    if equity_actual is not None and len(c):
        c.iloc[-1, c.columns.get_loc('balance')] = equity_actual
    return c


def metricas(curva):
    if len(curva) < 3:
        return {}
    r = curva['retorno'].values
    bal = curva['balance'].values
    pico = np.maximum.accumulate(bal)
    dd = (bal - pico) / pico
    bajo_agua = int((dd < -0.001).sum())
    dias = len(r)
    total = float(np.prod(1 + r) - 1)                      # encadenando las rentabilidades diarias
    vol = r.std() * np.sqrt(252)
    neg = r[r < 0]
    maxdd = float(dd.min())
    largo = dias >= MIN_DIAS_RATIOS                        # con menos dias, anualizar no dice nada
    anual = (1 + total) ** (252 / dias) - 1 if largo else None
    sharpe = (r.mean() * 252) / vol if (largo and vol > 0) else None
    sortino = (r.mean() * 252) / (neg.std() * np.sqrt(252)) if (largo and len(neg) > 2 and neg.std() > 0) else None
    return dict(dias=dias, suficientes=largo, min_dias=MIN_DIAS_RATIOS,
                retorno_total_pct=round(total * 100, 2),
                retorno_anualizado_pct=round(anual * 100, 2) if anual is not None else None,
                volatilidad_anual_pct=round(vol * 100, 2),
                sharpe=round(sharpe, 2) if sharpe is not None else None,
                sortino=round(sortino, 2) if sortino is not None else None,
                max_drawdown_pct=round(maxdd * 100, 2),
                calmar=round(anual / abs(maxdd), 2) if (anual is not None and maxdd < 0) else None,
                dias_bajo_el_agua=bajo_agua,
                mejor_dia_pct=round(float(r.max()) * 100, 2), peor_dia_pct=round(float(r.min()) * 100, 2),
                dias_positivos_pct=round(float((r > 0).mean()) * 100, 1))


def tabla_mensual(curva):
    if len(curva) < 2:
        return pd.DataFrame()
    m = curva.copy()
    m['mes'] = m.index.to_period('M')
    r = m.groupby('mes')['retorno'].apply(lambda x: (1 + x).prod() - 1) * 100
    p = m.groupby('mes')['balance'].last()
    return pd.DataFrame(dict(mes=[str(i) for i in r.index], retorno_pct=r.round(2).values,
                             balance_fin=p.round(2).values))


# ================================================================
# ATRIBUCION
# ================================================================
def _bucket_duracion(m):
    if m < 5: return '< 5 min'
    if m < 20: return '5-20 min'
    if m < 60: return '20-60 min'
    if m < 240: return '1-4 horas'
    if m < 1440: return '4-24 horas'
    return 'mas de un dia'


def atribucion(ops):
    """De donde sale cada dolar."""
    if len(ops) == 0:
        return {}
    o = ops.copy()
    o['hora'] = pd.to_datetime(o['abierta']).dt.hour
    o['dia_semana'] = pd.to_datetime(o['abierta']).dt.day_name()
    o['duracion'] = o['minutos'].apply(_bucket_duracion)
    o['tamano'] = pd.cut(o['lotes'], [0, 0.05, 0.1, 0.3, 0.6, 100],
                         labels=['<=0.05', '0.06-0.10', '0.11-0.30', '0.31-0.60', '> 0.60'])

    def g(col):
        x = o.groupby(col, observed=True)['pnl'].agg(['count', 'sum', 'mean'])
        x.columns = ['operaciones', 'pnl_total', 'pnl_medio']
        x['aciertos_pct'] = (o.groupby(col, observed=True)['pnl'].apply(lambda v: (v > 0).mean() * 100)).round(1)
        return x.round(2).reset_index()

    return {'Por instrumento': g('simbolo'), 'Por hora de entrada (UK)': g('hora'),
            'Por dia de la semana': g('dia_semana'), 'Por duracion': g('duracion'),
            'Por tamano (lotes)': g('tamano'), 'Por origen': g('origen'),
            'Por forma de cierre': g('cierre') if 'cierre' in o.columns else pd.DataFrame()}


def costes(ops):
    if len(ops) == 0:
        return {}
    com = float(ops['comision'].sum()) if 'comision' in ops.columns else 0.0
    swap = float(ops['swap'].sum()) if 'swap' in ops.columns else 0.0
    neto = float(ops['pnl'].sum())
    bruto = neto - com - swap
    ganadas = ops.loc[ops['pnl'] > 0, 'pnl'].sum()
    return dict(pnl_bruto=round(bruto, 2), comisiones=round(com, 2), swap=round(swap, 2), pnl_neto=round(neto, 2),
                coste_sobre_ganancias_pct=round(abs(com + swap) / ganadas * 100, 1) if ganadas > 0 else None,
                coste_medio_por_operacion=round(abs(com + swap) / len(ops), 2))


# ================================================================
# CUMPLIMIENTO DE TUS REGLAS
# ================================================================
def cumplimiento(ops, curva):
    """Marca cada operacion como conforme o no conforme a las reglas del plan."""
    if len(ops) == 0:
        return pd.DataFrame(), pd.DataFrame()
    o = ops.sort_values('abierta').copy()
    bal = curva['balance'] if len(curva) else pd.Series(dtype=float)
    fallos = []
    for idx, t in o.iterrows():
        f = []
        ini = pd.to_datetime(t['abierta']); h = ini.hour + ini.minute / 60
        if not (REGLAS['ventana'][0] <= h < REGLAS['ventana'][1]):
            f.append('fuera de la ventana ' + str(int(REGLAS['ventana'][0])) + '-' + str(int(REGLAS['ventana'][1])) + ' UK')
        solapa = o[(o['abierta'] < t['cerrada']) & (o['cerrada'] > t['abierta'])]
        if len(solapa) > REGLAS['max_posiciones']:
            f.append(str(len(solapa)) + ' posiciones a la vez')
        dia = ini.normalize()
        del_dia = o[pd.to_datetime(o['abierta']).dt.normalize() == dia]
        if del_dia['simbolo'].nunique() > REGLAS['max_instrumentos_dia']:
            f.append(str(del_dia['simbolo'].nunique()) + ' instrumentos en el dia')
        previas = del_dia[del_dia['cerrada'] < t['abierta']]
        seguidas = 0
        for v in previas.sort_values('cerrada')['pnl'][::-1]:
            if v < 0: seguidas += 1
            else: break
        if seguidas >= REGLAS['max_perdidas_dia']:
            f.append('abierta tras ' + str(seguidas) + ' perdidas seguidas')
        b = bal[bal.index <= dia]
        capital = float(b.iloc[-1]) if len(b) else None
        if capital and t['pnl'] < -capital * REGLAS['riesgo_max_pct'] / 100 * 1.5:
            f.append('perdida de ' + str(round(t['pnl'], 2)) + ' USD, muy por encima del ' +
                     str(REGLAS['riesgo_max_pct']) + '% del capital')
        if t.get('cierre') == 'manual' and t['pnl'] < 0:
            f.append('cerrada a mano en perdida (sin stop que la limitara)')
        fallos.append(' | '.join(f))
    o['incumplimientos'] = fallos
    o['conforme'] = o['incumplimientos'] == ''
    resumen = pd.DataFrame([
        dict(regla='Operaciones conformes', valor=str(int(o['conforme'].sum())) + ' de ' + str(len(o)) +
             ' (' + str(round(o['conforme'].mean() * 100, 1)) + '%)'),
        dict(regla='P&L de las conformes', valor=str(round(o.loc[o['conforme'], 'pnl'].sum(), 2)) + ' USD'),
        dict(regla='P&L de las NO conformes', valor=str(round(o.loc[~o['conforme'], 'pnl'].sum(), 2)) + ' USD'),
        dict(regla='Fuera de horario', valor=int(o['incumplimientos'].str.contains('ventana').sum())),
        dict(regla='Varias posiciones a la vez', valor=int(o['incumplimientos'].str.contains('a la vez').sum())),
        dict(regla='Perdidas por encima del limite', valor=int(o['incumplimientos'].str.contains('muy por encima').sum())),
    ])
    return o, resumen


def informe_mensual(curva, ops, met, cost, resumen_cump):
    """Texto listo para guardar o enviar a un inversor."""
    if len(curva) == 0:
        return 'Sin datos suficientes.'
    ini, fin = curva.index[0].date(), curva.index[-1].date()
    men = tabla_mensual(curva)
    at = atribucion(ops)
    def t(df): return df.to_string(index=False) if len(df) else '(sin datos)'
    return f"""INFORME DE RESULTADOS
Periodo: {ini} a {fin}

RESUMEN
  Retorno del periodo      {met.get('retorno_total_pct')} %
  Retorno anualizado       {met.get('retorno_anualizado_pct') if met.get('suficientes') else 'faltan dias'}
  Volatilidad anualizada   {met.get('volatilidad_anual_pct')} %
  Sharpe                   {met.get('sharpe')}
  Sortino                  {met.get('sortino')}
  Calmar                   {met.get('calmar')}
  Maxima caida             {met.get('max_drawdown_pct')} %
  Dias bajo el agua        {met.get('dias_bajo_el_agua')} de {met.get('dias')}
  Dias positivos           {met.get('dias_positivos_pct')} %

COSTES
  P&L bruto {cost.get('pnl_bruto')} | comisiones {cost.get('comisiones')} | swap {cost.get('swap')} | neto {cost.get('pnl_neto')}
  Los costes se llevan el {cost.get('coste_sobre_ganancias_pct')}% de las ganancias brutas.

RENTABILIDAD MENSUAL
{t(men)}

ATRIBUCION POR INSTRUMENTO
{t(at.get('Por instrumento', pd.DataFrame()))}

ATRIBUCION POR FORMA DE CIERRE
{t(at.get('Por forma de cierre', pd.DataFrame()))}

CUMPLIMIENTO DE LAS REGLAS
{t(resumen_cump)}
"""
