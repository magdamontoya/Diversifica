# -*- coding: utf-8 -*-
# ================================================================
# PLANES.PY — plan A, plan B y plan C para cada instrumento
#
#   Plan A: lo que quieres que pase (entrada en el nodo, a favor del dia)
#   Plan B: si el precio no llega al nodo y rompe con fuerza
#   Plan C: si el mercado invalida la idea (que hacer entonces)
#
# Cada plan trae entrada, stop, objetivo, lotes al 1%, maxima ganancia,
# maxima perdida, relacion, coste del spread y el precio que lo invalida.
# Ademas: rango esperado del dia y de la semana, por que ese instrumento
# (fundamentales y tono de noticias) y que eventos pueden afectarlo y por que.
# ================================================================

import numpy as np
import pandas as pd
import MetaTrader5 as mt5

import analisis as A

try:
    import noticias as N
except Exception:
    N = None

# que mueve a cada instrumento, para explicar el "por que"
MOTORES = {
    'XAUUSD': ['Rendimientos de los bonos y dolar: si suben, el oro suele caer (no paga intereses).',
               'Riesgo geopolitico: la guerra y la incertidumbre le dan soporte.',
               'Compras de bancos centrales y flujos de ETF: sosten estructural de fondo.'],
    'NAS100': ['Rendimientos a largo plazo: es el indice mas sensible, porque su valor depende de beneficios lejanos.',
               'Resultados y noticias de las grandes tecnologicas, chips e inteligencia artificial.',
               'Aranceles y relacion con China: afectan a semiconductores y cadenas de suministro.'],
    'US30': ['Tipos de interes y curva de bonos: pesan sobre bancos e industriales.',
             'Petroleo y costes: encarecen a transporte e industria.',
             'Resultados de las grandes companias tradicionales que lo componen.'],
    'SpotBrent': ['Oferta y geopolitica: OPEP, Ormuz, sanciones y ataques mueven el precio en minutos.',
                  'Inventarios semanales de EE. UU.: sorpresas grandes mueven el precio al instante.',
                  'Dolar y demanda global: un dolar fuerte suele pesar sobre el crudo.'],
    'ETHUSD': ['Apetito por el riesgo: acompana a Bitcoin y a las bolsas en los dias de tension.',
               'Flujos de los ETF y actividad de la red: staking, comisiones y uso de las aplicaciones.',
               'Suele moverse mas que Bitcoin, al alza y a la baja: mismo motor, mayor amplitud.'],
    'BTCUSD': ['Apetito por el riesgo: se mueve con las bolsas en los dias de tension.',
               'Flujos de los ETF al contado: entradas y salidas marcan la tendencia de fondo.',
               'Rendimientos y liquidez: con tipos altos, los activos sin rendimiento sufren.'],
}

# palabras de la agenda que afectan a cada instrumento, con el motivo
EVENTOS = [
    (['cpi', 'ppi', 'pce', 'inflation', 'price index'], ('XAUUSD', 'NAS100', 'US30', 'BTCUSD', 'ETHUSD'),
     'La inflacion decide el rumbo de los tipos: mas inflacion, mas rendimientos y peor para bolsa y oro.'),
    (['pmi', 'ism', 'gdp', 'retail sales', 'durable', 'confidence'], ('NAS100', 'US30', 'XAUUSD'),
     'Mide la fuerza de la economia: un dato fuerte empuja los rendimientos al alza y presiona a la bolsa.'),
    (['payroll', 'unemployment', 'jobless', 'claims', 'employment'], ('XAUUSD', 'NAS100', 'US30', 'BTCUSD', 'ETHUSD'),
     'El empleo condiciona a la Fed: fuerte significa mas subidas; debil, alivio para bolsa y oro.'),
    (['fomc', 'fed', 'powell', 'warsh', 'interest rate', 'rate decision'], ('XAUUSD', 'NAS100', 'US30', 'BTCUSD', 'ETHUSD'),
     'Habla quien decide los tipos: es el evento que mas mueve a todos a la vez.'),
    (['crude', 'oil', 'inventories', 'opec', 'rig count', 'gasoline'], ('SpotBrent',),
     'Oferta y existencias de crudo: el Brent reacciona de inmediato.'),
    (['ecb', 'boe', 'boj', 'bailey', 'lagarde'], ('XAUUSD',),
     'Otros bancos centrales mueven el dolar, y el dolar mueve al oro.'),
]


def _vp(sim):
    with A.LOCK:
        i = mt5.symbol_info(sim)
    return (i.trade_tick_value / i.trade_tick_size) if (i and i.trade_tick_size) else 1.0, i


def _lotes(sim, equity, dist, precio, riesgo=0.01, margen_min=10.0):
    vp, inf = _vp(sim)
    with A.LOCK:
        m_lote = mt5.order_calc_margin(mt5.ORDER_TYPE_BUY, sim, 1.0, precio) or 0
    l = equity * riesgo / (dist * vp)
    if m_lote: l = min(l, (equity / margen_min) / m_lote)
    paso = inf.volume_step if inf else 0.01
    l = np.floor(l / paso + 1e-9) * paso
    if inf and l < inf.volume_min - 1e-9: l = 0.0
    return round(float(l), 2), vp, (m_lote * l if m_lote else 0)


def rango_semanal(sim):
    """Cuanto suele recorrer en una semana, con el ultimo ano de semanas."""
    d = A.velas(sim, 'W1', 80, cerradas=True)
    if len(d) < 20: return None
    ap = A.velas(sim, 'W1', 1)
    if len(ap) == 0: return None
    arriba = d['high'] - d['open']; abajo = d['open'] - d['low']
    a0 = float(ap['open'].iloc[-1])
    return dict(apertura=a0, normal_max=a0 + float(arriba.median()), normal_min=a0 - float(abajo.median()),
                amplio_max=a0 + float(arriba.quantile(0.8)), amplio_min=a0 - float(abajo.quantile(0.8)),
                semana_max=float(ap['high'].iloc[-1]), semana_min=float(ap['low'].iloc[-1]))


def eventos_para(sim, agenda):
    """Los eventos de la agenda que afectan a este instrumento, con el motivo."""
    if agenda is None or len(agenda) == 0: return pd.DataFrame()
    filas = []
    for _, e in agenda.iterrows():
        t = str(e['evento']).lower()
        for claves, simbolos, motivo in EVENTOS:
            if sim in simbolos and any(k in t for k in claves):
                filas.append(dict(hora_uk=e['hora_uk'], pais=e['pais'], evento=e['evento'], impacto=e['impacto'],
                                  prevision=e.get('prevision'), anterior=e.get('anterior'), por_que=motivo))
                break
    return pd.DataFrame(filas)


def fundamentales(sim, an, horas_noticias=24):
    """Por que operar (o no) este instrumento: tendencia, estructura y tono de las noticias."""
    t = an['tendencia']; out = []
    out.append('Tendencia diaria ' + t['d1'].lower() + ' y horaria ' + t['h1'].lower() + '.')
    dirn = an.get('direccion')
    if dirn:
        bl = dirn['bloques']
        detalle = ', '.join(k + ' ' + ('+' if bl[k] >= 0 else '') + str(bl[k]) for k in bl)
        if dirn['plan']:
            out.append('Nota de direccion ' + str(dirn['nota']) + ': plan de ' + dirn['plan'].lower() +
                       ' (hace falta ' + str(dirn['umbral']) + '). Sale de ' + detalle + '.')
        else:
            out.append('Nota de direccion ' + str(dirn['nota']) + ': por debajo de ' + str(dirn['umbral']) +
                       ', asi que hoy no hay plan. Sale de ' + detalle + '.')
        c = dirn.get('confirmacion')
        if c:
            out.append('VWAP del dia y direccion diaria ' +
                       ('de acuerdo en ' + c['direccion'].lower() + ': es la senal mas estable del backtest.'
                        if c['de_acuerdo'] else 'en desacuerdo: el precio esta al otro lado del VWAP que su tendencia diaria.'))
    r = an['rangos']
    if len(r):
        p24 = r.loc[r['ventana'] == '24 horas', 'posicion_pct']
        if len(p24):
            v = float(p24.iloc[0])
            out.append('El precio esta en el ' + str(v) + '% del rango de 24 horas' +
                       (': en la parte alta, no conviene perseguir compras.' if v > 80 else
                        (': en la parte baja, no conviene perseguir ventas.' if v < 20 else '.')))
    fl = an['flujo']
    if fl:
        out.append('Flujo de los ultimos 5 minutos: ' + str(fl[5]['pct_compra']) + '% compradores (15 min: ' +
                   str(fl[15]['pct_compra']) + '%).')
    if N is not None:
        try:
            d = N.titulares(horas_noticias, sim)
            pos = int((d['tono'] == 'positivo').sum()) if len(d) else 0
            neg = int((d['tono'] == 'negativo').sum()) if len(d) else 0
            if len(d):
                out.append('Noticias de las ultimas ' + str(horas_noticias) + ' horas: ' + str(pos) + ' positivas y ' +
                           str(neg) + ' negativas (balance ' + str(pos - neg) + ').')
        except Exception:
            pass
    out += MOTORES.get(sim, [])
    return out


def construir_planes(sim, an, equity, atr5, spread):
    """Plan A (nodo a favor), plan B (ruptura) y plan C (si se invalida)."""
    t = an['tendencia']; dec = an['dec']; p = an['precio']
    # La direccion la decide la NOTA COMPUESTA (volatilidad, volumen, flujo y correlacion),
    # que en 12 meses acerto el 53.8% frente al 48.8% de la tendencia D1+H1 sola.
    dirn = an.get('direccion')
    if dirn and dirn.get('plan'):
        compra = dirn['plan'] == 'COMPRA'
        venta = dirn['plan'] == 'VENTA'
    else:
        compra = venta = False
    if not (compra or venta):
        return []
    dr = 1 if compra else -1
    dist = 1.5 * atr5 + spread
    planes = []

    def ficha(nombre, idea, entrada, dist_, objetivo, invalida, si_no_sale):
        lotes, vp, margen = _lotes(sim, equity, dist_, entrada)
        stop = entrada - dr * dist_
        ganancia = abs(objetivo - entrada) * vp * lotes
        perdida = dist_ * vp * lotes
        return dict(nombre=nombre, idea=idea, direccion='COMPRA' if compra else 'VENTA',
                    entrada=round(entrada, dec), stop=round(stop, dec), objetivo=round(objetivo, dec),
                    lotes=lotes, margen=round(margen, 2), max_ganancia=round(ganancia, 2),
                    max_perdida=round(perdida, 2), ratio=round(ganancia / perdida, 2) if perdida > 0 else None,
                    spread_pct=round(spread / abs(objetivo - entrada) * 100, 1) if objetivo != entrada else None,
                    invalida=round(invalida, dec), si_no_sale=si_no_sale,
                    distancia=round(entrada - p, dec))

    # --- PLAN A: entrada en el nodo a favor del dia
    zona = an['comprar'] if compra else an['vender']
    zona24 = an['comprar_m15'] if compra else an['vender_m15']
    opuesto = an['vender'] if compra else an['comprar']
    if len(zona):
        entrada = float(zona['nivel'].iloc[0])
        obj = float(opuesto['nivel'].iloc[0]) if len(opuesto) and dr * (float(opuesto['nivel'].iloc[0]) - entrada) > 0.8 * dist \
            else entrada + dr * dist
        planes.append(ficha('Plan A — rebote en el nodo',
                            'Orden limitada en el nodo ' + ('comprador' if compra else 'vendedor') + ' de ' +
                            str(round(entrada, dec)) + ' (fuerza ' + str(int(zona['fuerza'].iloc[0])) + '%). '
                            'Es la unica entrada que supero la validacion. Valida 3 horas.',
                            entrada, dist, obj, entrada - dr * dist,
                            'Si en 3 horas no llega al nivel, se cancela y se espera al plan B o al dia siguiente.'))
    # --- PLAN B: ruptura con la tendencia
    h1 = A.velas(sim, 'H1', 10, cerradas=True)
    if len(h1) >= 5:
        alto = float(h1['high'].iloc[-4:-1].max()); bajo = float(h1['low'].iloc[-4:-1].min())
        nivel = alto if compra else bajo
        entrada = nivel + dr * 0.1 * atr5
        obj = entrada + dr * 2 * dist
        planes.append(ficha('Plan B — ruptura de 3 horas',
                            'Si el precio no retrocede y rompe el ' + ('maximo' if compra else 'minimo') +
                            ' de las ultimas 3 horas (' + str(round(nivel, dec)) + '), se entra a favor del movimiento '
                            'con objetivo mas amplio (2 veces el riesgo).',
                            entrada, dist, obj, nivel - dr * 0.5 * atr5,
                            'Si rompe y vuelve dentro del rango (ruptura falsa), se cierra: es la senal de que no hay continuidad.'))
    # --- PLAN C: se invalida la direccion
    nivel24 = float(zona24['nivel'].iloc[0]) if len(zona24) else None
    texto_c = ('Si el precio cierra al otro lado del nodo del plan A, la idea del dia queda anulada. '
               'Entonces: no insistir en esa direccion. ')
    if nivel24:
        texto_c += ('La siguiente zona con volumen de verdad esta en ' + str(round(nivel24, dec)) +
                    ' (perfil de 24 horas): ahi se puede volver a mirar, pero solo si la tendencia diaria y la horaria '
                    'siguen de acuerdo. ')
    texto_c += ('Si ademas D1 y H1 dejan de coincidir, el dia se cierra sin operar ese instrumento. '
                'Nunca abrir la posicion contraria para "compensar": eso es una cobertura y solo congela la perdida.')
    planes.append(dict(nombre='Plan C — si se invalida', idea=texto_c, direccion='-', entrada=None, stop=None,
                       objetivo=None, lotes=None, margen=None, max_ganancia=None, max_perdida=None, ratio=None,
                       spread_pct=None, invalida=None, si_no_sale=None, distancia=None))
    return planes
