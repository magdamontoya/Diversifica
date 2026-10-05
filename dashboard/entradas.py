# -*- coding: utf-8 -*-
# ================================================================
# ENTRADAS.PY — las entradas que salieron validadas en el backtest
#
# De todo lo probado, lo unico que mejoro de forma consistente fue la
# ORDEN LIMITADA a 1 ATR del precio, con el objetivo a la misma distancia
# que el stop:
#
#   a mercado            -10.85 USD por operacion
#   nodo de volumen       -2.22
#   limitada 1.0 ATR     +18.02   (A: +30.22  B: +5.74)
#
# Esta tabla calcula, para cada instrumento: donde poner la limitada de
# compra y la de venta, el objetivo, los lotes al riesgo elegido, y el
# comando de MT5 listo para copiar. SIN stop, como pediste.
# ================================================================

import numpy as np
import pandas as pd
import MetaTrader5 as mt5

import analisis as A
import oportunidades as OP

DIST_ATR = 1.0           # la limitada se pone a 1 ATR del precio
OBJETIVO_ATR = 1.0       # el objetivo, a la misma distancia (1:1 fue lo mejor)
VALIDEZ_HORAS = 3
TERMINAL = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'


def _atr_h1(sim):
    h1 = A.velas(sim, 'H1', 60, cerradas=True)
    if len(h1) < 20: return None
    return float(A.true_range(h1).rolling(14).mean().iloc[-1])


def entradas(sim, equity, riesgo=0.01, nivel_margen=10.0, margen_usado=0.0):
    """Las dos entradas limitadas del instrumento, con lotes y objetivo."""
    tk = A.tick(sim)
    if not tk: return None
    h1 = A.velas(sim, 'H1', 60, cerradas=True)
    if len(h1) < 20: return None
    atr = float(A.true_range(h1).rolling(14).mean().iloc[-1])
    if not atr or atr <= 0: return None
    # REFERENCIA FIJA: el cierre de la ultima vela de 1 hora YA CERRADA.
    # Con el precio del tick, los niveles se moverian con cada parpadeo y nunca
    # sabrias cuando entrar. Asi la entrada solo cambia una vez por hora.
    ref = float(h1['close'].iloc[-1])
    hora_ref = pd.Timestamp(A.a_uk(h1.index)[-1])
    p = float(tk['bid']); spread = float(tk['spread'])
    dec = A.INSTRUMENTOS.get(sim, {}).get('dec', 2)
    with A.LOCK:
        i = mt5.symbol_info(sim)
        t = mt5.symbol_info_tick(sim)
        m_lote = mt5.order_calc_margin(mt5.ORDER_TYPE_BUY, sim, 1.0, t.ask if t else p) or 0
    if i is None: return None
    vp = i.trade_tick_value / i.trade_tick_size if i.trade_tick_size else 1.0
    paso = i.volume_step or 0.01

    filas = []
    for tipo, dr in (('COMPRA', 1), ('VENTA', -1)):
        entrada = ref - dr * DIST_ATR * atr
        objetivo = entrada + dr * OBJETIVO_ATR * atr
        recorrido = abs(objetivo - entrada)
        # el tamano se calcula con el recorrido, ya que no hay stop
        lotes = equity * riesgo / (recorrido * vp) if recorrido > 0 else 0
        tope = max((equity / nivel_margen) - margen_usado, 0)
        if m_lote: lotes = min(lotes, tope / m_lote)
        lotes = np.floor(lotes / paso + 1e-9) * paso
        if lotes < (i.volume_min or 0.01): lotes = i.volume_min or 0.01
        ganancia = recorrido * vp * lotes
        coste = spread * vp * lotes
        filas.append(dict(
            instrumento=A.INSTRUMENTOS.get(sim, {}).get('nombre', sim), simbolo=sim, tipo=tipo,
            precio_ahora=round(p, dec), entrada=round(entrada, dec), objetivo=round(objetivo, dec),
            falta=round(abs(p - entrada), dec),
            cerca=('SI' if abs(p - entrada) <= 0.15 * atr else ''),
            lotes=round(float(lotes), 2),
            ganancia_usd=round(float(ganancia), 2), margen=round(float(m_lote * lotes), 2),
            coste_spread=round(float(coste), 2),
            pct_del_objetivo=round(float(coste / ganancia * 100), 1) if ganancia else None,
            atr_h1=round(atr, dec), referencia=round(ref, dec),
            fijada=hora_ref.strftime('%H:%M'),
            cambia=(hora_ref + pd.Timedelta(hours=1)).strftime('%H:%M')))
    return pd.DataFrame(filas)


def tabla_todos(equity, riesgo=0.01, nivel_margen=10.0, margen_usado=0.0, instrumentos=None,
                alertas=None, solo_con_alerta=True):
    """Una entrada por instrumento, solo donde hay alerta.

    Sin alerta no hay entrada: el backtest dice que entrar sin senal cuesta dinero,
    y la limitada solo mejora el precio, no convierte una mala idea en buena.
    Si hay varias alertas del mismo instrumento, manda la de mejor nota.
    """
    partes = []
    if solo_con_alerta:
        if alertas is None:
            try:
                alertas = OP.escanear(equity=equity)
            except Exception:
                alertas = pd.DataFrame()
        if alertas is None or len(alertas) == 0:
            return pd.DataFrame()
        al = alertas[alertas['direccion'].isin(['COMPRA', 'VENTA'])].copy()
        if 'nota' in al.columns:
            al['_orden'] = al['nota'].fillna(al.get('fuerza', 0))
        else:
            al['_orden'] = al.get('fuerza', 0)
        al = al.sort_values('_orden', ascending=False).drop_duplicates('simbolo', keep='first')
        for _, a in al.iterrows():
            d = entradas(a['simbolo'], equity, riesgo, nivel_margen, margen_usado)
            if d is None or len(d) == 0: continue
            d = d[d['tipo'] == a['direccion']].copy()
            if len(d) == 0: continue
            d['alerta'] = a.get('tipo', '')
            d['motivo'] = str(a.get('detalle', ''))[:70]
            d['nota_alerta'] = a.get('nota', a.get('fuerza'))
            partes.append(d)
    else:
        for s in (instrumentos or list(A.INSTRUMENTOS)):
            d = entradas(s, equity, riesgo, nivel_margen, margen_usado)
            if d is not None and len(d): partes.append(d)
    if not partes: return pd.DataFrame()
    return pd.concat(partes, ignore_index=True).sort_values(
        'nota_alerta' if 'nota_alerta' in partes[0].columns else 'instrumento', ascending=False)


def comando(fila):
    """El comando de MT5 para dejar la orden limitada, sin stop."""
    sim = fila['simbolo']; tipo = fila['tipo']
    orden = 'ORDER_TYPE_BUY_LIMIT' if tipo == 'COMPRA' else 'ORDER_TYPE_SELL_LIMIT'
    return ("python -c \"import MetaTrader5 as mt5; mt5.initialize('" + TERMINAL + "'); "
            "s='" + sim + "'; mt5.symbol_select(s,True); t=mt5.symbol_info_tick(s); "
            "exp=t.time+" + str(VALIDEZ_HORAS) + "*3600; "
            "r=mt5.order_send({'action':mt5.TRADE_ACTION_PENDING,'symbol':s,'volume':" + str(fila['lotes']) + ","
            "'type':mt5." + orden + ",'price':" + str(fila['entrada']) + ",'sl':0.0,'tp':" + str(fila['objetivo']) + ","
            "'deviation':20,'magic':77777777,'comment':'limitada 1 ATR',"
            "'type_time':mt5.ORDER_TIME_SPECIFIED,'expiration':exp,"
            "'type_filling':mt5.ORDER_FILLING_RETURN}); print(r.retcode, r.comment); mt5.shutdown()\"")
