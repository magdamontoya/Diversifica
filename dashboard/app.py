# -*- coding: utf-8 -*-
# ================================================================
# DASHBOARD DIVERSIFICA
#
#   Resumen    P&L de hoy, semana, mes y total (USD y %), curva de capital,
#              posiciones abiertas
#   Mercados   los 5 instrumentos: velas con soportes y resistencias del
#              perfil de volumen, precio de compra y venta, tendencia del plan,
#              squeeze, RSI, flujo de compradores/vendedores, rangos y setup
#   Historial  todas las operaciones cerradas, con filtros y estadisticas
#   Noticias   titulares de 10 fuentes gratuitas, cada 10 minutos, con su tono,
#              y la agenda economica con los datos de alto impacto
#   Recap      ayer y semana: precios, correlaciones, base historica, agenda,
#              titulares y un texto listo para pegar en Claude
#   Plan diario  que instrumentos, en que direccion, donde entrar, stop,
#              objetivo, lotes para el 1%, rango esperado, razones y avisos
#   Oportunidades  el monitor en pantalla, con marcador de aciertos propio
#   Riesgo     exposicion efectiva, VaR, escenarios y distancia al margen
#   Rendimiento  Sharpe, drawdown, atribucion, costes y cumplimiento
#
# Solo lectura: el dashboard no abre ni cierra operaciones.
# Se actualiza solo cada pocos segundos.
#
# Arranque:  python -m streamlit run C:\diversifica\dashboard\app.py
# ================================================================

import os, sys
from datetime import datetime, date, timedelta

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analisis as A
import informes as I
import noticias as N
import oportunidades as O
import riesgo as RG
import niveles as NV
import contexto as CX
import planes as PL
import operativa as OP
import calculadora as CAL
import entradas as ENT
import rendimiento as RD
import ejecucion as EJ
import diagnostico as DG
import informe_pdf as PDF
import giros as GI

st.set_page_config(page_title='Diversifica', page_icon='📈', layout='wide')

# ---------------- acceso con clave (opcional) ----------------
CLAVE = os.environ.get('DASHBOARD_CLAVE')
if not CLAVE:
    try:
        sys.path.insert(0, 'C:/diversifica')
        import claves
        CLAVE = getattr(claves, 'DASHBOARD_CLAVE', None)
    except Exception:
        CLAVE = None
if CLAVE and not st.session_state.get('ok'):
    st.title('Diversifica')
    if st.text_input('Clave', type='password') == CLAVE:
        st.session_state['ok'] = True
        st.rerun()
    st.stop()

if not A.conectar():
    st.error('No se pudo conectar con MetaTrader 5. Comprueba que el terminal de Pepperstone esta abierto y con sesion iniciada.')
    st.stop()

# ---------------- barra lateral ----------------
st.sidebar.title('Diversifica')
refresco = st.sidebar.select_slider('Actualizar cada (segundos)', options=[5, 10, 15, 30, 60], value=15)
desde = st.sidebar.date_input('Historial desde', value=date(2026, 9, 1))
tf_grafico = st.sidebar.radio('Velas del grafico', ['M1', 'M5', 'M15', 'H1'], index=1, horizontal=True)
n_velas = st.sidebar.slider('Velas visibles', 50, 400, 150, step=25)
fuerza_min = st.sidebar.slider('Mostrar niveles con fuerza desde (%)', 10, 90, 40, step=5)
bollinger = st.sidebar.checkbox('Bandas de Bollinger', value=True)
if bollinger:
    cbb = st.sidebar.columns(2)
    bb_n = cbb[0].number_input('BB periodos', 10, 100, 20, step=5,
                               help='20 es el estandar y es lo que mide el squeeze. En M1, 50 va mas estable.')
    bb_k = cbb[1].number_input('BB desviaciones', 1.0, 3.0, 2.0, step=0.1)
else:
    bb_n, bb_k = 20, 2.0
st.sidebar.caption('Solo lectura: este panel no opera.')


def usd(x, signo=True):
    if x is None or pd.isna(x): return '-'
    return ('+' if signo and x > 0 else '') + '{:,.2f}'.format(x)


def color_pnl(v):
    if isinstance(v, (int, float)) and not pd.isna(v):
        return 'color: #16a34a' if v > 0 else ('color: #dc2626' if v < 0 else '')
    return ''


# ================================================================
# CABECERA: CUENTA
# ================================================================
@st.fragment(run_every=refresco)
def cabecera():
    c = A.cuenta()
    if c is None:
        st.warning('Sin datos de cuenta'); return
    bal, ops, mov = A.historial(datetime.combine(desde, datetime.min.time()))
    r = A.resumen_pnl(ops, bal, c['equity'])
    k = st.columns(7)
    k[0].metric('Equity', '{:,.2f}'.format(c['equity']), usd(c['flotante']) + ' flotante')
    k[1].metric('Balance', '{:,.2f}'.format(c['balance']))
    k[2].metric('P&L hoy', usd(r['hoy']), '{:+.2f}%'.format(r['hoy_pct']))
    k[3].metric('P&L semana', usd(r['semana']))
    k[4].metric('P&L mes', usd(r['mes']))
    k[5].metric('P&L total', usd(r['total']), '{:+.2f}% sobre {:,.0f} depositados'.format(r['total_pct'], r['depositado']))
    k[6].metric('Nivel de margen', ('{:,.0f}%'.format(c['nivel']) if c['nivel'] else 'sin uso'), '{:,.0f} libre'.format(c['libre']),
                delta_color='off')
    st.session_state['cuenta'] = c; st.session_state['hist'] = (bal, ops, mov); st.session_state['res'] = r


cabecera()
(tab_res, tab_merc, tab_hist, tab_not, tab_recap, tab_plan, tab_op, tab_riesgo, tab_rend,
 tab_mia, tab_calc) = st.tabs(
    ['Resumen', 'Mercados', 'Historial', 'Noticias', 'Recap', 'Plan diario', 'Oportunidades', 'Riesgo',
     'Rendimiento', 'Mi operativa', 'Calculadora'])


@st.cache_data(ttl=600, show_spinner=False)
def refrescar_noticias():
    return N.actualizar()          # como mucho una vez cada 10 minutos


@st.cache_data(ttl=3600, show_spinner=False)
def refrescar_agenda():
    return N.actualizar_agenda()   # como mucho una vez por hora


try:
    ESTADO_FUENTES = refrescar_noticias()
except Exception as e:
    ESTADO_FUENTES = pd.DataFrame([dict(fuente='todas', estado='error: ' + str(e)[:80])])
try:
    refrescar_agenda()
except Exception:
    pass

# ================================================================
# RESUMEN
# ================================================================
with tab_res:
    @st.fragment(run_every=refresco)
    def resumen():
        c = A.cuenta()
        bal, ops, mov = A.historial(datetime.combine(desde, datetime.min.time()))
        izq, der = st.columns([3, 2])
        with izq:
            st.subheader('Capital')
            if len(mov):
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=mov['t'], y=mov['balance'], mode='lines', name='Balance', line=dict(width=2)))
                fig.add_trace(go.Scatter(x=[mov['t'].iloc[-1], datetime.now(A.UK).replace(tzinfo=None)],
                                         y=[mov['balance'].iloc[-1], c['equity']], mode='lines+markers',
                                         name='Equity ahora', line=dict(dash='dot')))
                if len(bal):
                    dep = pd.merge_asof(bal.sort_values('t'), mov[['t', 'balance']].sort_values('t'), on='t')
                    fig.add_trace(go.Scatter(x=dep['t'], y=dep['balance'], mode='markers', name='Depositos',
                                             marker=dict(size=11, symbol='triangle-up', color='#facc15')))
                fig.update_layout(height=360, margin=dict(l=10, r=10, t=10, b=10), template='plotly_dark',
                                  legend=dict(orientation='h', y=1.08))
                st.plotly_chart(fig, width='stretch', key='capital')
            if len(ops):
                dia = ops.groupby(ops['cerrada'].dt.date)['pnl'].sum().reset_index()
                dia.columns = ['dia', 'pnl']
                fig = go.Figure(go.Bar(x=dia['dia'], y=dia['pnl'],
                                       marker_color=['#16a34a' if v >= 0 else '#dc2626' for v in dia['pnl']]))
                fig.update_layout(title='P&L por dia', height=260, margin=dict(l=10, r=10, t=35, b=10), template='plotly_dark')
                st.plotly_chart(fig, width='stretch', key='pnl_dia')
        with der:
            st.subheader('Posiciones abiertas')
            p = c['posiciones']
            if len(p):
                st.dataframe(p.style.map(color_pnl, subset=['pnl']).format(precision=2), width='stretch', hide_index=True)
                st.metric('Flotante total', usd(p['pnl'].sum()))
            else:
                st.info('Sin posiciones abiertas')
            r = A.resumen_pnl(ops, bal, c['equity'])
            if r.get('ops'):
                st.subheader('Estadisticas del periodo')
                e = st.columns(3)
                e[0].metric('Operaciones', r['ops']); e[1].metric('Aciertos', '{}%'.format(r['aciertos']))
                e[2].metric('Profit factor', r['pf'] if r['pf'] else '-')
                e = st.columns(3)
                e[0].metric('Ganancia media', usd(r['gana_media'])); e[1].metric('Perdida media', usd(r['pierde_media']))
                e[2].metric('Peor operacion', usd(r['peor']))
    resumen()


# ================================================================
# MERCADOS
# ================================================================
def grafico(sim, an, posiciones):
    d = A.velas(sim, tf_grafico, n_velas)
    if len(d) == 0:
        st.warning('Sin velas'); return
    pf = an['perfil_m5'] if tf_grafico in ('M1', 'M5') else an['perfil_m15']
    poc = an['poc_m5'] if tf_grafico in ('M1', 'M5') else an['poc_m15']
    ymin, ymax = d['low'].min(), d['high'].max()
    margen = (ymax - ymin) * 0.05
    fig = make_subplots(rows=1, cols=2, shared_yaxes=True, column_widths=[0.82, 0.18], horizontal_spacing=0.005)
    fig.add_trace(go.Candlestick(x=d['uk'], open=d['open'], high=d['high'], low=d['low'], close=d['close'],
                                 name=sim, increasing_line_color='#16a34a', decreasing_line_color='#dc2626'), row=1, col=1)
    if pf is not None and len(pf):
        v = pf[(pf['nivel'] >= ymin - margen) & (pf['nivel'] <= ymax + margen)]
        fig.add_trace(go.Bar(y=v['nivel'], x=v['compras'], orientation='h', name='compras', marker_color='rgba(22,163,74,0.7)'),
                      row=1, col=2)
        fig.add_trace(go.Bar(y=v['nivel'], x=-v['ventas'], orientation='h', name='ventas', marker_color='rgba(220,38,38,0.7)'),
                      row=1, col=2)
        fuertes = v[v['fuerza'] >= fuerza_min]
        for _, n in fuertes.iterrows():
            total_ = float(n['compras'] + n['ventas']) or 1.0
            sesgo = float(n['neto']) / total_          # -1 = solo ventas, +1 = solo compras
            if abs(sesgo) < 0.15:                      # empate: ni compradores ni vendedores mandan
                col, texto, c_txt = 'rgba(120,120,120,{})', 'NEUTRO ', '#8b8b8b'
            elif sesgo > 0:
                col, texto, c_txt = 'rgba(22,163,74,{})', 'COMPRA ', '#16a34a'
            else:
                col, texto, c_txt = 'rgba(220,38,38,{})', 'VENTA ', '#dc2626'
            etiqueta = texto + str(round(n['nivel'], an['dec'])) + '  (' + str(int(n['fuerza'])) + '%, sesgo ' + \
                       str(int(sesgo * 100)) + '%)'
            fig.add_hline(y=n['nivel'], line=dict(color=col.format(0.25 + 0.6 * n['fuerza'] / 100),
                                                  width=1 + 2 * n['fuerza'] / 100,
                                                  dash='dot' if abs(sesgo) < 0.15 else 'solid'),
                          annotation_text=etiqueta, annotation_position='top left',
                          annotation_font=dict(size=10, color=c_txt), row=1, col=1)
        if poc is not None:
            fig.add_hline(y=poc, line=dict(color='orange', dash='dash', width=2), annotation_text='POC ' + str(poc),
                          annotation_position='top left', row=1, col=1)
    # --- bandas de Bollinger (20 velas, 2 desviaciones) ---
    if bollinger and len(d) >= bb_n + 5:
        med = d['close'].rolling(int(bb_n)).mean()
        des = d['close'].rolling(int(bb_n)).std()
        alta = med + bb_k * des; baja = med - bb_k * des
        etiqueta_bb = 'Bollinger ' + str(int(bb_n)) + ', ' + str(round(bb_k, 1))
        fig.add_trace(go.Scatter(x=d['uk'], y=alta, mode='lines', name=etiqueta_bb + ' alta',
                                 line=dict(color='rgba(147,197,253,0.55)', width=1)), row=1, col=1)
        fig.add_trace(go.Scatter(x=d['uk'], y=baja, mode='lines', name=etiqueta_bb + ' baja',
                                 line=dict(color='rgba(147,197,253,0.55)', width=1),
                                 fill='tonexty', fillcolor='rgba(147,197,253,0.07)'), row=1, col=1)
        fig.add_trace(go.Scatter(x=d['uk'], y=med, mode='lines', name='media ' + str(int(bb_n)),
                                 line=dict(color='rgba(147,197,253,0.8)', width=1, dash='dot')), row=1, col=1)

    fig.add_hline(y=an['tick']['bid'], line=dict(color='#60a5fa', dash='dot', width=1),
                  annotation_text='bid ' + str(round(an['tick']['bid'], an['dec'])), annotation_position='bottom right', row=1, col=1)

    # --- suelo y techo del dia esperado ---
    try:
        r_ = I.rango_esperado(sim)
        if r_:
            for y_, txt_ in [(r_['normal_max'], 'techo'), (r_['normal_min'], 'suelo')]:
                fig.add_hline(y=y_, line=dict(color='rgba(96,165,250,0.45)', dash='dot', width=1),
                              annotation_text=txt_, annotation_position='bottom left',
                              annotation_font=dict(size=9, color='#60a5fa'), row=1, col=1)
    except Exception:
        pass

    # --- tus posiciones: entrada, break even, stop, objetivo y zona de resultado ---
    if len(posiciones):
        for _, p in posiciones[posiciones['simbolo'] == sim].iterrows():
            fig.add_hline(y=p['entrada'], line=dict(color='white', width=2),
                          annotation_text=p['tipo'] + ' ' + str(p['lotes']), row=1, col=1)
            if p['sl']: fig.add_hline(y=p['sl'], line=dict(color='#dc2626', dash='dash'), annotation_text='SL', row=1, col=1)
            if p['tp']: fig.add_hline(y=p['tp'], line=dict(color='#16a34a', dash='dash'), annotation_text='TP', row=1, col=1)
    fig.update_layout(height=560, margin=dict(l=10, r=10, t=10, b=10), template='plotly_dark', showlegend=False,
                      xaxis_rangeslider_visible=False, barmode='relative', bargap=0.05)
    fig.update_yaxes(range=[ymin - margen, ymax + margen])
    st.plotly_chart(fig, width='stretch', key='graf_' + sim)
    st.caption('Ultima vela ' + str(d['uk'].iloc[-1])[:16] + ' · actualizado ' +
               datetime.now(A.UK).strftime('%H:%M:%S'))


def panel(an):
    t = an['tick']; dec = an['dec']
    k = st.columns(3)
    k[0].metric('Venta (bid)', '{:,.{d}f}'.format(t['bid'], d=dec))
    k[1].metric('Compra (ask)', '{:,.{d}f}'.format(t['ask'], d=dec))
    k[2].metric('Spread', '{:,.{d}f}'.format(t['spread'], d=dec))
    tend = an['tendencia']
    st.markdown('**Tendencia:** D1 ' + tend['d1'] + ' · H1 ' + tend['h1'])
    dn = an.get('direccion')
    if dn:
        etiqueta = dn['plan'] if dn['plan'] else 'sin plan (hace falta ' + str(dn['umbral']) + ')'
        color = st.success if dn['plan'] == 'COMPRA' else (st.error if dn['plan'] == 'VENTA' else st.info)
        color('**Nota de direccion: ' + str(dn['nota']) + '** — ' + etiqueta)
        bl = dn['bloques']
        st.caption('volatilidad ' + str(bl['volatilidad']) + ' · volumen ' + str(bl['volumen']) +
                   ' · flujo ' + str(bl['flujo']) + ' · correlacion ' + str(bl['correlacion']))
        c_ = dn.get('confirmacion')
        if c_:
            st.caption('VWAP del dia ' + '{:,.{d}f}'.format(c_['vwap'], d=dec) + ' — ' +
                       ('de acuerdo con la direccion diaria (' + c_['direccion'].lower() + ')'
                        if c_['de_acuerdo'] else 'en desacuerdo con la direccion diaria'))
    # --- aviso de giro, justo debajo de la nota ---
    try:
        gv = GI.aviso(an.get('simbolo'))
    except Exception:
        gv = None
    if gv is None:
        st.caption('Aviso de giro: modelo sin entrenar (python giros.py entrenar)')
    elif gv['hay_aviso']:
        st.warning('**GIRO POSIBLE — ' + gv['direccion'] + '** · la tendencia de las ultimas '
                   '2 horas es ' + gv['tendencia_previa'].lower() + ' y el modelo detecta '
                   'agotamiento (confianza ' + str(int(gv['confianza'])) + '/100).  \n'
                   'Acierta el ' + str(gv['acierto_medido']) + '% en datos que no vio, y avisa '
                   'hacia la mitad del movimiento, no en el extremo. Es un aviso, no una entrada.')
    else:
        st.caption('Aviso de giro: no (probabilidad ' + str(gv['probabilidad']) +
                   ', hace falta ' + str(gv['umbral']) + ')')

    sq1, sq5 = an['squeeze_m1'], an['squeeze_m5']
    st.markdown('**Squeeze** — M1: ' + (sq1['punto'] + ' / ' + sq1['barra'] if sq1 else '-') +
                ' · M5: ' + (sq5['punto'] + ' / ' + sq5['barra'] if sq5 else '-'))
    st.markdown('**RSI** — M1: ' + ('{:.1f}'.format(an['rsi_m1']) if an['rsi_m1'] else '-') +
                ' · M5: ' + ('{:.1f}'.format(an['rsi_m5']) if an['rsi_m5'] else '-') +
                (' · H1: {:.1f}'.format(tend['rsi_h1']) if 'rsi_h1' in tend else ''))
    s = an['setup']
    if s:
        if s['compra']: st.success('Tu setup de COMPRA esta completo (verde + amarilla + compradores al alza)')
        elif s['venta']: st.error('Tu setup de VENTA esta completo (verde + azul oscuro + vendedores al alza)')
        else: st.caption('Tu setup de entrada: todavia no')
    fl = an['flujo']
    if fl:
        st.markdown('**Flujo** (compradores / vendedores por ticks)')
        tabla = pd.DataFrame([dict(ventana=str(v) + ' min', compras=fl[v]['compras'], ventas=fl[v]['ventas'],
                                   neto=fl[v]['neto'], pct_compra=fl[v]['pct_compra']) for v in (3, 5, 10, 15)])
        st.dataframe(tabla.style.map(color_pnl, subset=['neto']), hide_index=True, width='stretch', key='fl_' + an['simbolo'])
    st.markdown('**Donde comprar** (nodos compradores bajo el precio)')
    for pf_c, nombre in [(an['comprar'], '4h'), (an['comprar_m15'], '24h')]:
        if len(pf_c):
            st.dataframe(pf_c[['nivel', 'neto', 'fuerza', 'distancia']].assign(perfil=nombre), hide_index=True,
                         width='stretch', key='compra_' + nombre + an['simbolo'])
    st.markdown('**Donde vender** (nodos vendedores sobre el precio)')
    for pf_v, nombre in [(an['vender'], '4h'), (an['vender_m15'], '24h')]:
        if len(pf_v):
            st.dataframe(pf_v[['nivel', 'neto', 'fuerza', 'distancia']].assign(perfil=nombre), hide_index=True,
                         width='stretch', key='venta_' + nombre + an['simbolo'])
    ult = N.titulares(12, an['simbolo'], limite=5)
    if len(ult):
        st.markdown('**Ultimas noticias**')
        for _, n in ult.iterrows():
            marca = {'positivo': '🟢', 'negativo': '🔴'}.get(n['tono'], '⚪')
            st.markdown(marca + ' ' + n['fecha'].strftime('%H:%M') + ' · [' + n['titulo'] + '](' + n['enlace'] + ')')
    if len(an['rangos']):
        st.markdown('**Rangos** (posicion del precio dentro de cada ventana)')
        st.dataframe(an['rangos'], hide_index=True, width='stretch', key='rangos_' + an['simbolo'])


with tab_merc:
    # --- entradas con orden limitada a 1 ATR (lo unico que mejoro en el backtest) ---
    @st.fragment(run_every=refresco)
    def panel_entradas():
      with st.expander('Entradas con orden limitada a 1 ATR — las validadas en el backtest', expanded=True):
        st.caption('A mercado el backtest da -10.85 USD por operacion; en el nodo de volumen, -2.22; '
                   'con la limitada a 1 ATR, +18.02 (semestre A +30.22, semestre B +5.74). '
                   'Objetivo a la misma distancia que la entrada. Sin stop, como pediste.')
        c_ent = A.cuenta()
        eq_ent = c_ent['equity'] if c_ent else 3500.0
        mu_ent = float(c_ent['margen'] or 0) if c_ent else 0.0
        col_e = st.columns(3)
        riesgo_ent = col_e[0].selectbox('Riesgo por operacion', [0.005, 0.01, 0.02], index=1,
                                        format_func=lambda x: str(round(x * 100, 1)) + '%', key='riesgo_ent')
        nivel_ent = col_e[1].selectbox('Nivel de margen minimo', [10.0, 20.0, 30.0], index=1,
                                       format_func=lambda x: str(int(x * 100)) + '%', key='nivel_ent')
        col_e[2].metric('Equity', usd(eq_ent), 'actualizado ' + datetime.now(A.UK).strftime('%H:%M:%S'),
                        delta_color='off')
        solo_al = st.checkbox('Solo donde hay alerta activa', value=True, key='solo_alerta_ent',
                              help='Sin alerta no hay entrada. Desmarcalo para ver los seis instrumentos.')
        try:
            T_ent = ENT.tabla_todos(eq_ent, riesgo_ent, nivel_ent, mu_ent, solo_con_alerta=solo_al)
        except Exception as e:
            T_ent = pd.DataFrame(); st.caption('No se pudo calcular: ' + str(e)[:90])
        if len(T_ent) == 0 and solo_al:
            st.info('Ahora mismo no hay ninguna alerta activa con direccion, asi que no hay entrada. '
                    'Esperar tambien es operar.')
        if len(T_ent):
            cols_ent = ['instrumento', 'tipo', 'precio_ahora', 'entrada', 'objetivo', 'falta',
                        'cerca', 'lotes', 'ganancia_usd', 'margen', 'coste_spread', 'pct_del_objetivo']
            if 'alerta' in T_ent.columns:
                cols_ent = ['instrumento', 'tipo', 'alerta', 'nota_alerta'] + cols_ent[2:]
            st.dataframe(T_ent[cols_ent], hide_index=True, width='stretch', key='tabla_entradas')
            if 'motivo' in T_ent.columns:
                for _, f_ in T_ent.iterrows():
                    st.caption('**' + f_['instrumento'] + ' ' + f_['tipo'] + '** — ' + str(f_['motivo']))
            fij = T_ent['fijada'].iloc[0]; cam = T_ent['cambia'].iloc[0]
            st.caption('Los niveles salen del cierre de la vela de 1 hora de las ' + str(fij) +
                       ' y NO se mueven hasta las ' + str(cam) + '. Solo cambia la columna del precio '
                       'y la de cuanto falta. La columna "cerca" marca las entradas a menos de 0.15 ATR.')
            st.markdown('**Comando para dejar la orden**')
            cc = st.columns(2)
            opciones = [r['instrumento'] + ' · ' + r['tipo'] for _, r in T_ent.iterrows()]
            elegida = cc[0].selectbox('Entrada', opciones, key='sel_entrada')
            fila = T_ent.iloc[opciones.index(elegida)]
            cc[1].metric('Si llega al objetivo', usd(fila['ganancia_usd']))
            st.code(ENT.comando(fila), language='powershell')
            st.caption('La orden caduca en ' + str(ENT.VALIDEZ_HORAS) + ' horas si no se llena. '
                       'El coste del spread es el ' + str(fila['pct_del_objetivo']) + '% del objetivo. '
                       'Faltan ' + str(fila['falta']) + ' puntos para que el precio llegue a la entrada.')

    panel_entradas()

    sub = st.tabs([A.INSTRUMENTOS[s]['nombre'] + ' (' + s + ')' for s in A.INSTRUMENTOS])
    def _crear_panel_mercado(sim):
        # El fragmento se crea con un NOMBRE DISTINTO por instrumento. Si los seis se llaman
        # igual, Streamlit los identifica como el mismo y solo refresca uno: por eso las velas
        # de las demas pestanas se quedaban congeladas.
        @st.fragment(run_every=refresco)
        def _panel():
            an = A.analisis_instrumento(sim)
            if an is None:
                st.warning('Sin datos de ' + sim); return
            c = A.cuenta()
            izq, der = st.columns([7, 3])
            with izq:
                grafico(sim, an, c['posiciones'] if c else pd.DataFrame())
                fl = an['flujo']
                if fl is not None and len(fl.get('por_minuto', [])):
                    pm = fl['por_minuto']
                    fig = go.Figure(go.Bar(x=pm.index, y=pm['neto'],
                                           marker_color=['#16a34a' if v >= 0 else '#dc2626' for v in pm['neto']]))
                    fig.update_layout(title='Flujo neto minuto a minuto (ultimos 15)', height=220,
                                      margin=dict(l=10, r=10, t=35, b=10), template='plotly_dark')
                    st.plotly_chart(fig, width='stretch', key='flujo_' + sim)
            with der:
                panel(an)
        _panel.__name__ = 'mercado_' + sim
        _panel.__qualname__ = 'mercado_' + sim
        return _panel

    for pestana, sim in zip(sub, A.INSTRUMENTOS):
        with pestana:
            _crear_panel_mercado(sim)()

# ================================================================
# HISTORIAL
# ================================================================
with tab_hist:
    bal, ops, mov = A.historial(datetime.combine(desde, datetime.min.time()))
    if len(ops) == 0:
        st.info('Sin operaciones cerradas desde ' + str(desde))
    else:
        f = st.columns(3)
        simbolos = f[0].multiselect('Instrumento', sorted(ops['simbolo'].unique()))
        tipo = f[1].multiselect('Tipo', ['COMPRA', 'VENTA'])
        origen = f[2].multiselect('Origen', sorted(ops['origen'].unique()))
        x = ops.copy()
        if simbolos: x = x[x['simbolo'].isin(simbolos)]
        if tipo: x = x[x['tipo'].isin(tipo)]
        if origen: x = x[x['origen'].isin(origen)]
        r = A.resumen_pnl(x, bal, 0)
        e = st.columns(6)
        e[0].metric('Operaciones', len(x)); e[1].metric('P&L', usd(x['pnl'].sum()))
        e[2].metric('Aciertos', '{}%'.format(r.get('aciertos', '-'))); e[3].metric('Profit factor', r.get('pf') or '-')
        e[4].metric('Mejor', usd(r.get('mejor'))); e[5].metric('Peor', usd(r.get('peor')))
        por = x.groupby('simbolo')['pnl'].agg(['count', 'sum', 'mean']).round(2)
        por.columns = ['operaciones', 'pnl_total', 'pnl_medio']
        st.dataframe(por.style.map(color_pnl, subset=['pnl_total', 'pnl_medio']), width='stretch')
        st.dataframe(x.sort_values('cerrada', ascending=False).style.map(color_pnl, subset=['pnl']).format(precision=2),
                     width='stretch', hide_index=True, height=520)
        st.download_button('Descargar CSV', x.to_csv(index=False).encode('utf-8'), 'operaciones.csv', 'text/csv')
    if len(bal):
        st.subheader('Depositos y retiros')
        st.dataframe(bal, hide_index=True, width='stretch')


# ================================================================
# NOTICIAS
# ================================================================
def tabla_titulares(d, clave):
    if len(d) == 0:
        st.caption('Sin titulares en este periodo.'); return
    x = d[['fecha', 'fuente', 'tono', 'titulo', 'enlace']].copy()
    x['fecha'] = x['fecha'].dt.strftime('%d/%m %H:%M')
    st.dataframe(x, hide_index=True, width='stretch', key=clave,
                 column_config={'enlace': st.column_config.LinkColumn('enlace', display_text='abrir')})


def avisos_eventos():
    ev = N.proximos_eventos(24)
    ahora = datetime.now(A.UK).replace(tzinfo=None)
    for _, e in ev.iterrows():
        mins = (e['fecha'] - ahora).total_seconds() / 60
        cuando = ('en ' + str(int(mins)) + ' minutos') if 0 <= mins < 120 else (e['hora_uk'] if mins >= 0 else 'hace ' + str(int(-mins)) + ' min')
        texto = 'Dato de impacto ALTO ' + cuando + ': ' + str(e['pais']) + ' ' + str(e['evento'])
        (st.error if -15 <= mins <= 30 else st.warning)(texto + ('  — no abrir 15 minutos antes ni despues' if -15 <= mins <= 30 else ''))


with tab_not:
    @st.fragment(run_every=max(refresco, 60))
    def pestana_noticias():
        avisos_eventos()
        c1, c2 = st.columns([2, 3])
        with c1:
            st.subheader('Tono de las noticias (24 h)')
            t = N.resumen_tono(24)
            st.dataframe(t.style.map(color_pnl, subset=['balance']), hide_index=True, width='stretch', key='tono24')
            st.caption('Tono de cada titular segun ' + N.motor_tono() + '. Mide si la noticia suena positiva o negativa; '
                       'no dice por si solo hacia donde ira el precio.')
            st.subheader('Agenda de hoy y manana')
            hoy0 = datetime.now(A.UK).replace(tzinfo=None, hour=0, minute=0, second=0, microsecond=0)
            ag = N.agenda(hoy0, hoy0 + timedelta(days=2))
            if len(ag):
                st.dataframe(ag.drop(columns=['fecha']), hide_index=True, width='stretch', key='agenda_not')
            else:
                st.caption('Sin eventos de impacto alto o medio (o la agenda no se pudo descargar).')
        with c2:
            st.subheader('Titulares')
            f1, f2 = st.columns(2)
            inst = f1.selectbox('Instrumento', ['Todos'] + list(N.NOMBRES.values()), key='f_inst')
            horas = f2.selectbox('Periodo', [3, 12, 24, 72, 168], index=2, format_func=lambda h: str(h) + ' horas', key='f_horas')
            clave = next((k for k, v in N.NOMBRES.items() if v == inst), None)
            tabla_titulares(N.titulares(horas, clave), 'tit_not')
        with st.expander('Estado de las fuentes (se actualizan cada 10 minutos)'):
            st.dataframe(ESTADO_FUENTES, hide_index=True, width='stretch', key='fuentes')
    pestana_noticias()


# ================================================================
# RECAP
# ================================================================
def bloque_copiar(texto, clave):
    st.markdown('**Analisis escrito, gratis:** copia este texto con el boton de la esquina superior derecha del recuadro '
                'y pegalo en tu chat de Claude. Lleva todos los datos, la agenda y los titulares.')
    st.code(texto, language=None)


@st.cache_data(ttl=600, show_spinner='Calculando el recap...')
def datos_recap(dias, horas, semanal):
    return I.resumen_periodo(dias), I.correlaciones(horas), I.base_historica(semanal)


with tab_recap:
    sub_ayer, sub_sem = st.tabs(['Recap ayer', 'Recap semanal'])
    for pestana, tipo, dias, horas in [(sub_ayer, 'ayer', 1, 48), (sub_sem, 'semanal', 5, 120)]:
        with pestana:
            rp, corr, bh = datos_recap(dias, horas, tipo == 'semanal')
            st.subheader('Precios: ' + ('la sesion de ayer' if tipo == 'ayer' else 'las ultimas 5 sesiones'))
            if len(rp):
                izq, der = st.columns([3, 2])
                with izq:
                    st.dataframe(rp.drop(columns=['simbolo']).style.map(color_pnl, subset=['cambio_pct']).format(precision=2),
                                 hide_index=True, width='stretch', key='rp_' + tipo)
                with der:
                    fig = go.Figure(go.Bar(x=rp['instrumento'], y=rp['cambio_pct'], text=rp['cambio_pct'].map('{:+.2f}%'.format),
                                           marker_color=['#16a34a' if v >= 0 else '#dc2626' for v in rp['cambio_pct']]))
                    fig.update_layout(height=280, margin=dict(l=10, r=10, t=10, b=10), template='plotly_dark', yaxis_title='%')
                    st.plotly_chart(fig, width='stretch', key='cambios_' + tipo)
                st.caption('rango_vs_normal: 1.0 es un rango tipico; por encima de 1.5, un periodo muy movido.')
            izq, der = st.columns(2)
            with izq:
                st.subheader('Correlaciones')
                if len(corr):
                    fig = go.Figure(go.Heatmap(z=corr.values, x=corr.columns, y=corr.index, zmin=-1, zmax=1,
                                               colorscale='RdBu', text=corr.values, texttemplate='%{text:.2f}'))
                    fig.update_layout(height=360, margin=dict(l=10, r=10, t=10, b=10), template='plotly_dark')
                    st.plotly_chart(fig, width='stretch', key='corr_' + tipo)
                    st.caption('Rendimientos horarios de las ultimas ' + str(horas) + ' horas. Cerca de +1: se mueven juntos; cerca de -1: al reves.')
            with der:
                st.subheader('Que paso historicamente despues')
                if len(bh):
                    st.dataframe(bh, hide_index=True, width='stretch', key='bh_' + tipo)
                st.caption('Lo que hizo cada instrumento en el ' + ('dia' if tipo == 'ayer' else 'semana') +
                           ' siguiente a otros periodos parecidos al ultimo. Es estadistica del pasado, no una prediccion.')
            horas_tit = 36 if tipo == 'ayer' else 24 * 8
            hoy0 = datetime.now(A.UK).replace(tzinfo=None, hour=0, minute=0, second=0, microsecond=0)
            ag = N.agenda(hoy0 - timedelta(days=1 if tipo == 'ayer' else 7), hoy0 + timedelta(days=1 if tipo == 'ayer' else 0))
            st.subheader('Agenda del periodo')
            if len(ag):
                st.dataframe(ag.drop(columns=['fecha']), hide_index=True, width='stretch', key='ag_' + tipo)
            else:
                st.caption('Sin eventos archivados para este periodo. La agenda se va guardando desde que arranca el dashboard.')
            st.subheader('Noticias y tono')
            st.dataframe(N.resumen_tono(horas_tit).style.map(color_pnl, subset=['balance']), hide_index=True,
                         width='stretch', key='tono_' + tipo)
            tit_por_inst = {}
            for k, nombre in N.NOMBRES.items():
                d = N.titulares(horas_tit, k)
                tit_por_inst[nombre] = d
                with st.expander(nombre + ' — ' + str(len(d)) + ' titulares'):
                    tabla_titulares(d.head(40), 'tit_' + tipo + '_' + k)
            if tipo == 'semanal':
                st.caption('El archivo de noticias empieza el dia que arrancas el dashboard: la primera semana estara incompleta.')
            bloque_copiar(I.texto_recap(tipo, rp, bh, corr, tit_por_inst, ag), 'copiar_' + tipo)


# ================================================================
# PLAN DIARIO
# ================================================================
@st.cache_data(ttl=25, show_spinner=False)
def datos_plan(equity_redondeado):
    return I.plan_diario(equity_redondeado)


with tab_plan:
    @st.fragment(run_every=max(refresco, 30))
    def pestana_plan():
        c = A.cuenta()
        eq = round(c['equity'], 0) if c else 0
        tabla, fichas = datos_plan(eq)
        _dias = ['lunes', 'martes', 'miercoles', 'jueves', 'viernes', 'sabado', 'domingo']
        _hoy = datetime.now(A.UK)
        st.subheader('Plan de hoy — ' + _dias[_hoy.weekday()] + ' ' + _hoy.strftime('%d/%m/%Y'))
        st.caption('Estrategia: ' + I.ESTRATEGIA + ' Es la unica que supero la validacion en los backtests, con una ventaja '
                   'pequena y pendiente de confirmar en cuenta demo. Esto es analisis, no asesoramiento financiero.')
        st.caption('Actualizado a las ' + datetime.now(A.UK).strftime('%H:%M:%S') + ' (hora UK). Se recalcula solo cada '
                   + str(max(refresco, 30)) + ' segundos.')
        avisos_eventos()
        st.dataframe(tabla[['instrumento', 'simbolo', 'd1', 'h1', 'direccion', 'fuerza', 'en_el_plan']],
                     hide_index=True, width='stretch', key='plan_tabla')
        hoy0_plan = datetime.now(A.UK).replace(tzinfo=None, hour=0, minute=0, second=0, microsecond=0)
        if not fichas:
            st.warning('Hoy ningun instrumento llega a la nota de direccion necesaria (' +
                       str(A.UMBRAL_DIRECCION) + '). El plan es no operar. '
                       'La nota combina volatilidad, volumen, flujo y correlacion: en 12 meses acerto el 53.8%, '
                       'frente al 48.8% de la tendencia diaria y horaria por si sola.')
        tit_plan = {}
        for f in fichas:
            d = f['dec']
            fmt = lambda x, d=d: '-' if x is None else '{:,.{d}f}'.format(x, d=d)
            with st.container(border=True):
                st.markdown('### ' + f['direccion'] + ' ' + f['instrumento'] + ' (' + f['simbolo'] + ')')
                pos = c['posiciones'] if c else pd.DataFrame()
                if len(pos):
                    for _, p_ in pos[pos['simbolo'] == f['simbolo']].iterrows():
                        txt = ('Tu posicion: ' + p_['tipo'] + ' ' + str(p_['lotes']) + ' @ ' + fmt(p_['entrada']) +
                               ' · ahora ' + fmt(p_['actual']) + ' · P&L ' + usd(p_['pnl']) +
                               ' · TP ' + (fmt(p_['tp']) if p_['tp'] else 'ninguno') +
                               ' · stop ' + (fmt(p_['sl']) if p_['sl'] else 'NINGUNO'))
                        (st.info if p_['sl'] else st.warning)(txt)
                k = st.columns(6)
                k[0].metric('Precio ahora', fmt(f['precio']))
                k[1].metric('Entrada (nodo)', fmt(f.get('entrada')),
                            (fmt(f['distancia_entrada']) + ' desde el precio') if f.get('distancia_entrada') is not None else None,
                            delta_color='off')
                k[2].metric('Stop', fmt(f.get('stop')))
                k[3].metric('Objetivo (1:1)', fmt(f.get('objetivo')))
                k[4].metric('Lotes (1%)', f.get('lotes', '-'))
                k[5].metric('Riesgo', usd(f.get('riesgo_usd'), signo=False))
                rg = f['rango']
                if rg:
                    st.markdown('**Rango esperado hoy** (desde la apertura ' + fmt(rg['apertura']) + '):  '
                                'normal ' + fmt(rg['normal_min']) + ' a ' + fmt(rg['normal_max']) +
                                ' · amplio ' + fmt(rg['amplio_min']) + ' a ' + fmt(rg['amplio_max']) +
                                ' · hoy de momento ' + fmt(rg['hoy_min']) + ' a ' + fmt(rg['hoy_max']))
                m5_ = A.velas(f['simbolo'], 'M5', 60, cerradas=True)
                atr5_ = float(A.true_range(m5_).rolling(14).mean().iloc[-1]) if len(m5_) > 20 else None
                an_ = A.analisis_instrumento(f['simbolo'])
                if atr5_ and an_:
                    pls = PL.construir_planes(f['simbolo'], an_, eq, atr5_, an_['tick']['spread'])
                    if pls:
                        sub_pl = st.tabs([x['nombre'] for x in pls])
                        for pest_, pl in zip(sub_pl, pls):
                            with pest_:
                                st.markdown(pl['idea'])
                                if pl['entrada'] is not None:
                                    kk = st.columns(7)
                                    kk[0].metric('Entrada', fmt(pl['entrada']), fmt(pl['distancia']) + ' desde el precio',
                                                 delta_color='off')
                                    kk[1].metric('Stop', fmt(pl['stop']))
                                    kk[2].metric('Objetivo', fmt(pl['objetivo']))
                                    kk[3].metric('Lotes (1%)', pl['lotes'])
                                    kk[4].metric('Maxima ganancia', usd(pl['max_ganancia']))
                                    kk[5].metric('Maxima perdida', usd(-pl['max_perdida'] if pl['max_perdida'] else None))
                                    kk[6].metric('Ratio', pl['ratio'])
                                    st.markdown('**Se invalida en ' + fmt(pl['invalida']) + '** · margen usado ' +
                                                usd(pl['margen'], signo=False) + ' · el spread se lleva el ' +
                                                str(pl['spread_pct']) + '% del objetivo')
                                    st.info('Si no sale como esperas: ' + str(pl['si_no_sale']))
                izq, der = st.columns(2)
                with izq:
                    st.markdown('**Por que este instrumento (fundamentales)**')
                    if an_:
                        for r in PL.fundamentales(f['simbolo'], an_):
                            st.markdown('- ' + r)
                    st.markdown('**Lectura tecnica**')
                    for r in f['razones']:
                        st.markdown('- ' + r)
                with der:
                    st.markdown('**Cuidado**')
                    if f['avisos']:
                        for a_ in f['avisos']:
                            st.warning(a_)
                    else:
                        st.caption('Sin avisos.')
                    rs = PL.rango_semanal(f['simbolo'])
                    if rs:
                        st.markdown('**Rango esperado de la semana** (desde la apertura ' + fmt(rs['apertura']) + '):  '
                                    'normal ' + fmt(rs['normal_min']) + ' a ' + fmt(rs['normal_max']) +
                                    ' · amplio ' + fmt(rs['amplio_min']) + ' a ' + fmt(rs['amplio_max']) +
                                    ' · esta semana ' + fmt(rs['semana_min']) + ' a ' + fmt(rs['semana_max']))
                    try:
                        ev = PL.eventos_para(f['simbolo'], N.agenda(hoy0_plan, hoy0_plan + timedelta(days=7)))
                    except Exception:
                        ev = pd.DataFrame()
                    if len(ev):
                        st.markdown('**Eventos que pueden afectarlo, y por que**')
                        st.dataframe(ev, hide_index=True, width='stretch', key='ev_' + f['simbolo'])
                    else:
                        st.caption('Sin eventos relevantes para este instrumento en la agenda de los proximos dias.')
                z1, z2 = st.columns(2)
                if len(f['zona']):
                    z1.markdown('Nodos de ' + ('compra' if f['direccion'] == 'COMPRA' else 'venta') + ' (4 horas)')
                    z1.dataframe(f['zona'][['nivel', 'neto', 'fuerza', 'distancia']], hide_index=True, width='stretch',
                                 key='z4_' + f['simbolo'])
                if len(f['zona24']):
                    z2.markdown('Nodos de ' + ('compra' if f['direccion'] == 'COMPRA' else 'venta') + ' (24 horas)')
                    z2.dataframe(f['zona24'][['nivel', 'neto', 'fuerza', 'distancia']], hide_index=True, width='stretch',
                                 key='z24_' + f['simbolo'])
                tn = N.titulares(12, f['simbolo'])
                tit_plan[f['instrumento']] = tn
                with st.expander('Noticias de las ultimas 12 horas (' + str(len(tn)) + ')'):
                    tabla_titulares(tn.head(20), 'tit_plan_' + f['simbolo'])
        tit_plan['Macro / Fed'] = N.titulares(12, 'MACRO')
        st.subheader('Reglas para reducir el riesgo')
        for r in I.REGLAS_RIESGO:
            st.markdown('- ' + r)
        hoy0 = datetime.now(A.UK).replace(tzinfo=None, hour=0, minute=0, second=0, microsecond=0)
        ag_hoy = N.agenda(hoy0, hoy0 + timedelta(days=1))
        st.subheader('Agenda de hoy')
        if len(ag_hoy):
            st.dataframe(ag_hoy.drop(columns=['fecha']), hide_index=True, width='stretch', key='ag_plan')
        else:
            st.caption('Sin eventos de impacto alto o medio hoy (o la agenda no se pudo descargar).')
        st.subheader('Que dicen los analistas')
        bloque_copiar(I.texto_plan(tabla, fichas, tit_plan, ag_hoy), 'copiar_plan')

    pestana_plan()


# ================================================================
# OPORTUNIDADES
# ================================================================
@st.cache_data(ttl=86400, show_spinner='Midiendo cuantas veces aguantan los niveles (solo la primera vez del dia)...')
def tasas_rebote():
    return NV.tasa_rebote_todos(90)


@st.cache_data(ttl=300, show_spinner=False)
def revisar_alertas(_marca):
    O.revisar()
    return True


with tab_op:
    @st.fragment(run_every=max(refresco, 30))
    def pestana_oportunidades():
        st.caption('Escaneo de los 5 instrumentos. Las marcadas como VALIDADAS cumplen lo unico que supero los '
                   'backtests: nodo de volumen a favor de la direccion del dia.')
        try:
            revisar_alertas(datetime.now(A.UK).strftime('%Y%m%d%H%M')[:-1])
        except Exception:
            pass
        c_ = A.cuenta()
        al = O.escanear(N.proximos_eventos(2), equity=(c_['equity'] if c_ else 0.0), tasas=tasas_rebote())
        try:
            O.archivar(al)
        except Exception as e:
            st.caption('No se pudo archivar la alerta: ' + str(e)[:60])
        st.subheader('Situacion de los 5 instrumentos')
        try:
            sit = CX.situacion()
            if len(sit):
                st.dataframe(sit, hide_index=True, width='stretch', key='situacion')
                st.caption('Ordenados por cercania al nodo a favor del plan. dist_nodo_atr por debajo de 0.3 es cuando '
                           'salta la alerta. volumen_rel y spread_vs_normal comparan con lo habitual de esta hora.')
        except Exception as e:
            st.caption('No se pudo calcular la situacion: ' + str(e)[:80])
        st.subheader('Alertas ahora — ' + datetime.now(A.UK).strftime('%H:%M:%S'))
        if len(al) == 0:
            st.info('Sin alertas en este momento.')
        else:
            for _, a in al.iterrows():
                if a['direccion'] not in ('COMPRA', 'VENTA'):
                    st.warning(a['instrumento'] + ' · ' + a['tipo'] + ' · ' + a['detalle']); continue
                coin = int(a.get('coinciden') or 0)
                cab = (('COINCIDEN ' + str(coin) + ' · ') if coin >= 2 else '') + \
                      ('VALIDADA · ' if a.get('validada') else '') + a['direccion'] + ' ' + a['instrumento'] + \
                      ' · ' + a['tipo'] + (' · nota ' + str(int(a['nota'])) + '/100' if pd.notna(a.get('nota')) else '')
                with st.expander(cab, expanded=bool(a.get('validada')) or coin >= 2):
                    if coin >= 2:
                        st.success('**' + str(coin) + ' alertas coinciden en ' + a['direccion'].lower() +
                                   ' sobre ' + a['instrumento'] + '.** En 12 meses, dos alertas de acuerdo '
                                   'multiplican por tres el resultado esperado frente a una sola.')
                    st.markdown(('**Validada**: ' if a.get('validada') else '') + a['detalle'] +
                                '  ·  plan del dia: ' + str(a['plan']))
                    k = st.columns(7)
                    k[0].metric('Entrada (' + str(a.get('tipo_entrada', '-')) + ')', a.get('entrada', '-'),
                                (str(a.get('distancia_entrada')) + ' desde el precio') if a.get('distancia_entrada') is not None else None,
                                delta_color='off')
                    k[1].metric('Stop', a.get('stop', '-'))
                    k[2].metric('Objetivo', a.get('objetivo', '-'), str(a.get('tipo_objetivo', '')), delta_color='off')
                    k[3].metric('Lotes (1%)', a.get('lotes', '-'))
                    k[4].metric('Ganancia', usd(a.get('ganancia_usd')))
                    k[5].metric('Perdida', usd(a.get('perdida_usd')))
                    k[6].metric('Ratio', a.get('rr', '-'))
                    sp = a.get('spread_pct_objetivo')
                    if sp is not None and pd.notna(sp):
                        (st.error if sp > 20 else st.caption)('El spread se lleva el ' + str(sp) + '% del objetivo' +
                                                              (': no compensa' if sp > 20 else ''))
                    st.caption('Orden limitada valida ' + str(a.get('validez_horas', 3)) + ' horas: se entra solo si el '
                               'precio llega al nivel. Entrar a mercado cuesta el spread, y en el backtest ese coste se '
                               'comia toda la ventaja.')
                    if a.get('obstaculos') and a['obstaculos'] != 'ninguno':
                        st.warning('Obstaculos antes del objetivo: ' + str(a['obstaculos']))
                    with st.expander('Contexto: ticks, volumen y noticias de ' + a['instrumento']):
                        try:
                            tk = CX.analisis_ticks(a['simbolo'])
                            if tk:
                                st.markdown('**Ticks** · actividad ' + str(tk['actividad']) + 'x lo normal de las ultimas 2 horas'
                                            ' · delta acumulado ' + str(tk['delta_acumulado']))
                                st.dataframe(tk['tabla'].style.map(color_pnl, subset=['neto']), hide_index=True,
                                             width='stretch', key='tk_' + a['simbolo'] + str(a['tipo'])[:6])
                            pt = CX.perfil_ticks(a['simbolo'])
                            if len(pt):
                                st.markdown('**Volumen por precio (ticks de la ultima hora)**')
                                st.dataframe(pt.head(10).style.map(color_pnl, subset=['neto']), hide_index=True,
                                             width='stretch', key='pt_' + a['simbolo'] + str(a['tipo'])[:6])
                            vr = CX.volumen_relativo(a['simbolo'])
                            if vr:
                                st.markdown('**Volumen** · ahora ' + str(vr['volumen_actual']) + ' frente a ' +
                                            str(vr['volumen_tipico']) + ' habitual a esta hora (' + str(vr['relativo']) + 'x)')
                            tn = CX.tono_noticias(a['simbolo'])
                            if tn and tn['titulares']:
                                st.markdown('**Noticias 12h** · ' + str(tn['positivos']) + ' positivas, ' +
                                            str(tn['negativos']) + ' negativas (balance ' + str(tn['balance']) + ')')
                                for _, n_ in tn['ultimos'].iterrows():
                                    st.markdown('- ' + n_['fecha'].strftime('%H:%M') + ' · [' + n_['titulo'] + '](' + n_['enlace'] + ')')
                        except Exception as e:
                            st.caption('Contexto no disponible: ' + str(e)[:80])
                    if pd.notna(a.get('n_confluencias')):
                        st.markdown('**Calidad del nivel** · nota ' + str(int(a['nota'])) + '/100  ·  confluencia (' +
                                    str(int(a['n_confluencias'])) + '): ' + str(a.get('confluencia', '-')) +
                                    '  ·  toques 24h: ' + str(a.get('toques_24h', '-')) + ' (hoy ' + str(a.get('toques_hoy', '-')) +
                                    '), rebotes ' + str(a.get('rebotes', '-')) + ' / roturas ' + str(a.get('roturas', '-')) +
                                    ('  ·  historico: rebota el ' + str(a['rebote_historico_pct']) + '% de las veces'
                                     if pd.notna(a.get('rebote_historico_pct')) else ''))
        tb = tasas_rebote()
        if len(tb):
            with st.expander('Fiabilidad de los niveles (ultimos 90 dias)'):
                st.dataframe(tb, hide_index=True, width='stretch', key='tasas')
                st.caption('De cada 100 veces que el precio toco un nodo de esa fuerza, cuantas rebotaron en la hora '
                           'siguiente (subiendo o bajando al menos medio ATR) en vez de romperlo.')
        st.subheader('Marcador del monitor')
        marc, hist_al = O.marcador(30)
        if len(marc):
            st.dataframe(marc, hide_index=True, width='stretch', key='marcador')
            st.caption('Movimiento medio a favor de la alerta, medido en ATR de 5 minutos, 15 y 60 minutos despues. '
                       'Por encima del 50% de aciertos y con movimiento medio positivo, la alerta aporta algo; '
                       'por debajo, es ruido. Hacen falta varias semanas de alertas para que sea fiable.')
        else:
            st.caption('Todavia no hay alertas archivadas. El marcador se llena solo con el paso de los dias.')
        if len(hist_al):
            with st.expander('Historial de alertas (' + str(len(hist_al)) + ')'):
                st.dataframe(hist_al, hide_index=True, width='stretch', key='hist_alertas')
    pestana_oportunidades()


# ================================================================
# RIESGO
# ================================================================
with tab_riesgo:
    @st.fragment(run_every=max(refresco, 30))
    def pestana_riesgo():
        c = A.cuenta()
        if c is None:
            st.warning('Sin datos de cuenta'); return
        exp = RG.exposicion(c); eq = c['equity']
        cart = RG.cartera(exp, eq); marg = RG.margen(c, exp)
        for nivel, texto in RG.avisos(exp, cart, marg, eq):
            {'rojo': st.error, 'ambar': st.warning, 'verde': st.success}[nivel](texto)
        if len(exp) == 0:
            st.info('Sin posiciones abiertas: no hay riesgo de mercado ahora mismo.'); return
        st.subheader('Exposicion')
        st.dataframe(exp.style.map(color_pnl, subset=['pnl']), hide_index=True, width='stretch', key='exp')
        st.caption('exposicion_usd: el valor total que controlas. por_1pct: lo que ganas o pierdes si ese '
                   'instrumento se mueve un 1%.')
        if cart:
            k = st.columns(6)
            k[0].metric('Exposicion bruta', '{:,.0f}'.format(cart['exposicion_bruta']),
                        str(cart['apalancamiento']) + 'x tu capital', delta_color='off')
            k[1].metric('Volatilidad diaria', usd(cart['vol_dia_usd'], signo=False), str(cart['vol_dia_pct']) + '% de la cuenta',
                        delta_color='off')
            k[2].metric('VaR 95% (1 dia)', usd(cart['var95_historico']))
            k[3].metric('VaR 99% (1 dia)', usd(cart['var99_historico']))
            k[4].metric('Peor dia del ano', usd(cart['peor_dia_usd']), cart['peor_dia_fecha'], delta_color='off')
            k[5].metric('Diversificacion', cart['diversificacion'],
                        'cerca de 1 = una sola apuesta', delta_color='off')
            st.caption('VaR 95%: en 19 de cada 20 dias normales no deberias perder mas que eso con estas posiciones. '
                       'Calculado con el ultimo ano de movimientos diarios reales.')
        if marg:
            k = st.columns(4)
            k[0].metric('Nivel de margen', ('{:,.0f}%'.format(marg['nivel']) if marg['nivel'] else 'sin uso'))
            k[1].metric('Margen usado', usd(marg['margen_usado'], signo=False))
            k[2].metric('Aviso de margen', ('{:.2f}% en contra'.format(marg['aviso_pct']) if marg['aviso_pct'] is not None else '-'),
                        'nivel ' + str(marg['aviso_en']) + '%', delta_color='off')
            k[3].metric('Cierre forzoso', ('{:.2f}% en contra'.format(marg['cierre_pct']) if marg['cierre_pct'] is not None else '-'),
                        'nivel ' + str(marg['cierre_en']) + '%', delta_color='off')
        st.subheader('Escenarios')
        esc, peores = RG.escenarios(exp, eq)
        if len(esc):
            st.dataframe(esc, hide_index=True, width='stretch', key='escenarios')
        if len(peores):
            st.markdown('**Si se repitiera uno de los cinco peores dias del ultimo ano**')
            st.dataframe(peores.style.map(color_pnl, subset=['pnl_usd']), hide_index=True, width='stretch', key='peores')
        if cart and len(cart['correlaciones']) > 1:
            st.subheader('Correlacion entre tus posiciones')
            co = cart['correlaciones']
            fig = go.Figure(go.Heatmap(z=co.values, x=co.columns, y=co.index, zmin=-1, zmax=1, colorscale='RdBu',
                                       text=co.values, texttemplate='%{text:.2f}'))
            fig.update_layout(height=300, margin=dict(l=10, r=10, t=10, b=10), template='plotly_dark')
            st.plotly_chart(fig, width='stretch', key='corr_riesgo')
    pestana_riesgo()


# ================================================================
# RENDIMIENTO
# ================================================================
with tab_rend:
    c = A.cuenta()
    bal, ops, mov = A.historial(datetime.combine(desde, datetime.min.time()))
    curva = RD.curva_diaria(mov, bal, c['equity'] if c else None)
    met = RD.metricas(curva)
    if not met:
        st.info('Hacen falta al menos unos dias de operaciones desde ' + str(desde) + ' para calcular las metricas.')
    else:
        st.subheader('Metricas')
        falta = lambda v, f: (f.format(v) if v is not None else 'faltan dias')
        if not met.get('suficientes'):
            st.info('Con ' + str(met['dias']) + ' dias de historial no se puede anualizar nada: el Sharpe, el Sortino, '
                    'el Calmar y el retorno anualizado aparecen cuando haya al menos ' + str(met['min_dias']) +
                    ' dias. Lo que si es fiable ya: el retorno del periodo, la maxima caida y el reparto de dias.')
        if len(bal):
            st.caption('En este periodo hubo ' + str(len(bal)) + ' movimiento(s) de dinero por ' +
                       usd(float(bal['importe'].sum())) + ' USD. Estan descontados: no cuentan como rentabilidad.')
        k = st.columns(6)
        k[0].metric('Retorno del periodo', '{:+.2f}%'.format(met['retorno_total_pct']))
        k[1].metric('Anualizado', falta(met['retorno_anualizado_pct'], '{:+.2f}%'))
        k[2].metric('Volatilidad anual', '{:.2f}%'.format(met['volatilidad_anual_pct']))
        k[3].metric('Sharpe', falta(met['sharpe'], '{}'))
        k[4].metric('Sortino', falta(met['sortino'], '{}'))
        k[5].metric('Calmar', falta(met['calmar'], '{}'))
        k = st.columns(6)
        k[0].metric('Maxima caida', '{:.2f}%'.format(met['max_drawdown_pct']))
        k[1].metric('Dias bajo el agua', str(met['dias_bajo_el_agua']) + ' de ' + str(met['dias']))
        k[2].metric('Dias positivos', '{:.1f}%'.format(met['dias_positivos_pct']))
        k[3].metric('Mejor dia', '{:+.2f}%'.format(met['mejor_dia_pct']))
        k[4].metric('Peor dia', '{:+.2f}%'.format(met['peor_dia_pct']))
        k[5].metric('Operaciones', len(ops))
        st.caption('Sharpe: rentabilidad por unidad de riesgo; por encima de 1 es bueno, por encima de 2 es excelente. '
                   'Calmar: rentabilidad anual dividida por la mayor caida. Son las cifras que mira un inversor antes '
                   'que el retorno total.')
        izq, der = st.columns([3, 2])
        with izq:
            bal_s = curva['balance']; pico = bal_s.cummax(); dd = (bal_s - pico) / pico * 100
            fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.68, 0.32], vertical_spacing=0.04)
            fig.add_trace(go.Scatter(x=bal_s.index, y=bal_s.values, mode='lines', name='Balance', line=dict(width=2)), row=1, col=1)
            fig.add_trace(go.Scatter(x=dd.index, y=dd.values, fill='tozeroy', name='Caida %',
                                     line=dict(width=1, color='#dc2626')), row=2, col=1)
            fig.update_layout(height=420, margin=dict(l=10, r=10, t=10, b=10), template='plotly_dark', showlegend=False)
            st.plotly_chart(fig, width='stretch', key='curva_rend')
        with der:
            men = RD.tabla_mensual(curva)
            if len(men):
                st.markdown('**Rentabilidad mensual**')
                st.dataframe(men.style.map(color_pnl, subset=['retorno_pct']), hide_index=True, width='stretch', key='mensual')
            cost = RD.costes(ops)
            if cost:
                st.markdown('**Costes**')
                tc = pd.DataFrame([cost]).T.rename(columns={0: 'valor'})
                tc['valor'] = tc['valor'].astype(str)
                st.dataframe(tc, width='stretch', key='costes')
        st.subheader('De donde sale cada dolar')
        at = RD.atribucion(ops)
        sub = st.tabs(list(at.keys()))
        for pest, (nombre, tab) in zip(sub, at.items()):
            with pest:
                if len(tab):
                    st.dataframe(tab.style.map(color_pnl, subset=['pnl_total', 'pnl_medio']), hide_index=True,
                                 width='stretch', key='at_' + nombre[:12])
                    fig = go.Figure(go.Bar(x=tab.iloc[:, 0].astype(str), y=tab['pnl_total'],
                                           marker_color=['#16a34a' if v >= 0 else '#dc2626' for v in tab['pnl_total']]))
                    fig.update_layout(height=260, margin=dict(l=10, r=10, t=10, b=10), template='plotly_dark')
                    st.plotly_chart(fig, width='stretch', key='atg_' + nombre[:12])
        st.subheader('Cumplimiento de tus reglas')
        marcadas, resumen_c = RD.cumplimiento(ops, curva)
        if len(resumen_c):
            st.dataframe(resumen_c, hide_index=True, width='stretch', key='cumpl_resumen')
            no = marcadas[~marcadas['conforme']]
            with st.expander('Operaciones que no siguieron las reglas (' + str(len(no)) + ')'):
                st.dataframe(no[['abierta', 'simbolo', 'tipo', 'lotes', 'pnl', 'incumplimientos']],
                             hide_index=True, width='stretch', key='cumpl_no')
        st.subheader('Informe para un inversor')
        texto = RD.informe_mensual(curva, ops, met, RD.costes(ops), resumen_c)
        st.code(texto, language=None)
        st.download_button('Descargar informe', texto.encode('utf-8'),
                           'informe_' + datetime.now(A.UK).strftime('%Y%m') + '.txt', 'text/plain')


# ================================================================
# PESTANA 10 — MI OPERATIVA (lo que dicen mis propias operaciones)
# ================================================================
with tab_mia:
    st.subheader('Lo que dicen tus propias operaciones')
    c_mia = A.cuenta()
    eq_mia = c_mia['equity'] if c_mia else 3800.0

    # --- avisos en vivo sobre lo que tienes abierto ---
    try:
        avs = OP.avisos_vivos(c_mia)
        if avs:
            st.markdown('**Ahora mismo**')
            for nivel, txt in avs:
                (st.error if nivel == 'rojo' else st.warning)(txt)
        elif c_mia is not None and len(c_mia['posiciones']) == 0:
            st.success('Sin posiciones abiertas: ninguna regla en riesgo.')
        else:
            st.success('Las posiciones abiertas cumplen tus reglas.')
    except Exception as e:
        st.caption('No se pudieron calcular los avisos: ' + str(e)[:90])

    dias_mia = st.slider('Dias de historial a analizar', 30, 365, 120, 30, key='dias_mia')
    desde_mia = datetime.now(A.UK).replace(tzinfo=None) - timedelta(days=dias_mia)

    @st.cache_data(ttl=300, show_spinner='Analizando tu historial...')
    def _ops_mias(dias, _marca):
        return OP.operaciones(datetime.now(A.UK).replace(tzinfo=None) - timedelta(days=dias))

    dm = _ops_mias(dias_mia, datetime.now(A.UK).strftime('%Y%m%d%H%M')[:-1])
    if len(dm) < 10:
        st.info('Hacen falta al menos 10 operaciones cerradas en el periodo elegido.')
    else:
        r = OP.resumen(dm)
        k = st.columns(6)
        k[0].metric('Operaciones', r['operaciones'])
        k[1].metric('Aciertos', str(r['aciertos_pct']) + '%')
        k[2].metric('Resultado', usd(r['pnl_total']))
        k[3].metric('Ganancia media', usd(r['ganancia_media']))
        k[4].metric('Perdida media', usd(r['perdida_media']))
        k[5].metric('Duracion mediana', str(r['minutos_mediana']) + ' min')
        if r['cuantas_borra']:
            st.warning('Cada perdida borra ' + str(r['cuantas_borra']) + ' operaciones ganadoras. '
                       'Tu peor operacion se llevo el ' + str(r['peor_pct_de_lo_ganado']) + '% de todo lo que ganaste.')

        st.markdown('**Las reglas que salen de tus datos**')
        for txt in OP.reglas_desde_datos(dm):
            st.markdown('- ' + txt)

        st.subheader('De donde sale y donde se va el dinero')
        sub_mia = st.tabs(['Duracion', 'Tamano', 'Orden del dia', 'Hora', 'Instrumento'])
        for pest_, col_ in zip(sub_mia, ['grupo_minutos', 'grupo_tamano', 'grupo_orden', 'franja', 'simbolo']):
            with pest_:
                t = OP.tabla(dm, col_)
                if len(t):
                    st.dataframe(t.style.map(color_pnl, subset=['pnl_total', 'pnl_medio', 'peor']),
                                 hide_index=True, width='stretch', key='tmia_' + col_)

        st.subheader('Que pasaria si repitieras 250 operaciones como estas')
        mc = OP.monte_carlo(dm['pnl'].values, eq_mia)
        mc2 = OP.monte_carlo(dm.drop(dm.nsmallest(5, 'pnl').index)['pnl'].values, eq_mia)
        if mc and mc2:
            comp = pd.DataFrame([mc, mc2], index=['con todas tus operaciones', 'sin las 5 peores']).T
            comp = comp.astype(str)
            st.dataframe(comp, width='stretch', key='mc_mia')
            st.caption('4.000 simulaciones remuestreando tus resultados reales. La diferencia entre las dos columnas '
                       'es lo que te cuestan las operaciones sin control.')
            if mc['prob_quiebra_pct'] > 10:
                st.error('Repitiendo esta operativa, la probabilidad de quedarte sin cuenta es del ' +
                         str(mc['prob_quiebra_pct']) + '%. Sin las cinco peores operaciones baja al ' +
                         str(mc2['prob_quiebra_pct']) + '%.')

        try:
            real, sin = OP.curva_sin_peores(dm, eq_mia)
            f = go.Figure()
            f.add_trace(go.Scatter(x=real['fecha'], y=real['real'], name='tu curva real',
                                   line=dict(color='#dc2626', width=2)))
            f.add_trace(go.Scatter(x=sin['fecha'], y=sin['sin_las_peores'], name='sin las 5 peores',
                                   line=dict(color='#16a34a', width=2, dash='dot')))
            f.update_layout(height=340, margin=dict(l=10, r=10, t=30, b=10),
                            title='Tu curva frente a la que habrias tenido evitando cinco operaciones')
            st.plotly_chart(f, width='stretch', key='curva_mia')
        except Exception:
            pass
        st.download_button('Descargar mis operaciones (CSV)', dm.to_csv(index=False).encode('utf-8'),
                           'mis_operaciones.csv', 'text/csv', key='dl_mia')


    # ================================================================
    # COSTE DE EJECUCION — lo que ningun diario de operaciones mide
    # ================================================================
    st.divider()
    st.subheader('Lo que te cuesta ejecutar')
    st.caption('Cruza cada operacion cerrada con el tick del mercado en ese milisegundo. '
               'De ahi sale cuanto del resultado se fue en spread, cuanto se perdio frente al '
               'precio que habia disponible, y en que horas la ejecucion sale mas cara.')

    col_ej = st.columns([2, 2, 3])
    dias_ej = col_ej[0].selectbox('Periodo', [7, 30, 90, 365], index=1,
                                  format_func=lambda x: 'ultimos ' + str(x) + ' dias', key='dias_ej')
    carpeta_ej = col_ej[1].text_input('Carpeta de ticks', EJ.CARPETA_TICKS, key='carpeta_ej')
    calcular_ej = col_ej[2].button('Calcular coste de ejecucion', key='btn_ejecucion',
                                   width='stretch')

    if calcular_ej:
        with st.spinner('Cruzando operaciones con los ticks...'):
            try:
                ops_ej = EJ.desde_mt5(datetime.now() - timedelta(days=int(dias_ej)))
                st.session_state['ops_ej'] = ops_ej
                st.session_state['res_ej'] = EJ.analizar(ops_ej, carpeta_ej) if len(ops_ej) else None
            except Exception as e:
                st.session_state['res_ej'] = None
                st.error('No se pudo calcular: ' + str(e)[:160])

    res_ej = st.session_state.get('res_ej')
    ops_ej = st.session_state.get('ops_ej')
    if res_ej is None and calcular_ej:
        st.info('Hacen falta los ticks de los instrumentos operados. Exportalos con '
                'exportar_ticks.py y descomprime el zip en la carpeta indicada.')
    elif res_ej is not None and not res_ej.get('ok'):
        st.warning(res_ej.get('aviso', 'No se pudo cruzar con los ticks.'))
    elif res_ej is not None and res_ej.get('ok'):
        r_ej = EJ.resumen(res_ej)
        k = st.columns(4)
        k[0].metric('Coste de spread', usd(r_ej['coste_spread_total']),
                    str(r_ej['pct_de_lo_ganado']) + '% de lo ganado', delta_color='inverse')
        k[1].metric('Por operacion', usd(r_ej['coste_por_operacion']),
                    str(r_ej['operaciones']) + ' operaciones', delta_color='off')
        k[2].metric('Sin costes habrias hecho', usd(r_ej['resultado_sin_costes']),
                    'real ' + usd(r_ej['resultado_real']), delta_color='off')
        lv = EJ.limitada_vs_mercado(res_ej)
        if lv:
            k[3].metric('Ahorro con limitadas', usd(lv['ahorro_estimado']),
                        usd(lv['por_operacion']) + ' por operacion', delta_color='off')
        for linea in EJ.veredicto(res_ej):
            st.markdown('- ' + linea)
        cc = st.columns(2)
        with cc[0]:
            st.markdown('**Por instrumento**')
            st.dataframe(EJ.por_instrumento(res_ej), hide_index=True, width='stretch', key='ej_instr')
        with cc[1]:
            st.markdown('**Por hora (Londres)**')
            ph = EJ.por_hora_uk(res_ej)
            if len(ph):
                st.dataframe(ph, hide_index=True, width='stretch', key='ej_hora')
                peor_h = ph.nlargest(1, 'veces_lo_normal')
                if len(peor_h) and float(peor_h['veces_lo_normal'].iloc[0]) > 1.5:
                    st.error('A las ' + str(int(peor_h['hora'].iloc[0])) + ':00 el spread esta ' +
                             str(float(peor_h['veces_lo_normal'].iloc[0])) + ' veces por encima de lo normal.')

        # ---- el informe en PDF, con todo lo anterior dentro ----
        st.markdown('**Informe completo**')
        cpdf = st.columns([3, 2])
        nombre_pdf = cpdf[0].text_input('Nombre que aparece en el informe', '', key='nombre_pdf',
                                        placeholder='Tu nombre o el del cliente')
        if cpdf[1].button('Generar informe en PDF', key='btn_pdf', width='stretch'):
            with st.spinner('Generando el informe...'):
                try:
                    dx = DG.diagnostico_completo(ops_ej, eq_mia)
                    dx['ejecucion'] = dict(resumen=r_ej, veredicto=EJ.veredicto(res_ej),
                                           por_instrumento=EJ.por_instrumento(res_ej),
                                           por_hora=EJ.por_hora_uk(res_ej), limitada=lv)
                    os.makedirs(OP.CARPETA, exist_ok=True)
                    destino = os.path.join(OP.CARPETA, 'auditoria.pdf')
                    PDF.generar(dx, destino, nombre_pdf, eq_mia)
                    with open(destino, 'rb') as f:
                        st.session_state['pdf_bytes'] = f.read()
                except Exception as e:
                    st.error('No se pudo generar: ' + str(e)[:200])
        if st.session_state.get('pdf_bytes'):
            st.download_button('Descargar auditoria.pdf', st.session_state['pdf_bytes'],
                               'auditoria_' + datetime.now(A.UK).strftime('%Y%m%d') + '.pdf',
                               'application/pdf', key='dl_pdf', width='stretch')


# ================================================================
# PESTANA 11 — CALCULADORA (que hacer con lo que ya tengo abierto)
# ================================================================
with tab_calc:
    st.subheader('Calculadora de salidas')
    st.caption('Prueba todas las formas de cerrar o mantener tus posiciones y las ordena por resultado esperado. '
               'No existe una combinacion que gane siempre: lo que se busca es la que mas gana de media y la que '
               'menos pierde en el peor caso.')
    c_cal = A.cuenta()
    if c_cal is None or len(c_cal['posiciones']) == 0:
        st.info('Sin posiciones abiertas. Esta pestana trabaja sobre lo que tienes en el mercado.')
    else:
        # --- 6. una sola direccion ---
        for txt in CAL.una_direccion(c_cal['posiciones']):
            st.warning(txt)

        sims = sorted(c_cal['posiciones']['simbolo'].unique())
        col1, col2 = st.columns([2, 1])
        sim_cal = col1.selectbox('Instrumento', sims,
                                 format_func=lambda s_: A.INSTRUMENTOS.get(s_, {}).get('nombre', s_), key='sim_cal')
        dias_cal = col2.selectbox('Horizonte', [1, 2, 3, 5], index=0, key='dias_cal',
                                  format_func=lambda d_: str(d_) + (' dia' if d_ == 1 else ' dias'))
        pos_cal = c_cal['posiciones'][c_cal['posiciones']['simbolo'] == sim_cal].reset_index(drop=True)
        st.dataframe(pos_cal[['tipo', 'lotes', 'entrada', 'actual', 'sl', 'tp', 'pnl']].style.map(color_pnl, subset=['pnl']),
                     hide_index=True, width='stretch', key='pos_cal')

        with st.spinner('Probando combinaciones...'):
            comb, vol_pct = CAL.combinaciones(pos_cal, sim_cal, dias_cal)
        if len(comb) == 0:
            st.info('Demasiadas posiciones para probar todas las combinaciones (maximo 10).')
        else:
            st.caption('Volatilidad usada: ' + str(round(vol_pct, 2)) + '% a ' + str(dias_cal) +
                       (' dia' if dias_cal == 1 else ' dias') + ', calculada con los ultimos 90 dias.')
            k = st.columns(3)
            mejor_esp = comb.iloc[0]
            mejor_peor = comb.sort_values('peor', ascending=False).iloc[0]
            actual = comb[comb['combinacion'] == 'mantener todo']
            k[0].metric('Mejor por resultado esperado', usd(mejor_esp['esperado']), mejor_esp['combinacion'],
                        delta_color='off')
            k[1].metric('Mejor en el peor caso', usd(mejor_peor['peor']), mejor_peor['combinacion'], delta_color='off')
            if len(actual):
                k[2].metric('Si no tocas nada', usd(actual.iloc[0]['esperado']),
                            'peor caso ' + usd(actual.iloc[0]['peor']), delta_color='off')

            sub_cal = st.tabs(['Mejores combinaciones', 'Frontera', 'Distribucion de precios', 'Evento', 'Tamano (Kelly)'])
            with sub_cal[0]:
                st.dataframe(comb.head(12).style.map(color_pnl, subset=['esperado', 'peor', 'mejor']),
                             hide_index=True, width='stretch', key='comb_cal')
                st.caption('esperado = media ponderada por la probabilidad de cada precio. peor / mejor = extremos '
                           'del rango de 3 desviaciones. break_even = precio donde el conjunto cruza cero.')
            with sub_cal[1]:
                fr = CAL.frontera(comb)
                st.dataframe(fr.style.map(color_pnl, subset=['esperado', 'peor', 'mejor']), hide_index=True,
                             width='stretch', key='front_cal')
                try:
                    f = go.Figure()
                    f.add_trace(go.Scatter(x=comb['peor'], y=comb['esperado'], mode='markers', name='todas',
                                           marker=dict(size=6, color='rgba(150,150,150,0.5)'),
                                           text=comb['combinacion']))
                    f.add_trace(go.Scatter(x=fr['peor'], y=fr['esperado'], mode='markers+lines', name='frontera',
                                           marker=dict(size=10, color='#16a34a'), text=fr['combinacion']))
                    f.update_layout(height=380, xaxis_title='peor caso (USD)', yaxis_title='resultado esperado (USD)',
                                    margin=dict(l=10, r=10, t=30, b=10))
                    st.plotly_chart(f, width='stretch', key='front_graf')
                except Exception:
                    pass
                st.caption('Las de la frontera son las unicas que merece la pena considerar: para cualquier otra, '
                           'existe una que gana mas arriesgando lo mismo.')
            with sub_cal[2]:
                dist, _ = CAL.distribucion(sim_cal, dias_cal)
                if dist is not None:
                    vp_ = CAL._vp(sim_cal)
                    dist = dist.copy()
                    dist['resultado_si_no_tocas'] = [round(CAL.valor(pos_cal, px, vp_), 2) for px in dist['precio']]
                    dist['precio'] = dist['precio'].round(3); dist['prob_pct'] = (dist['prob'] * 100).round(2)
                    st.dataframe(dist[['precio', 'prob_pct', 'resultado_si_no_tocas']].style.map(
                        color_pnl, subset=['resultado_si_no_tocas']), hide_index=True, width='stretch', key='dist_cal')
            with sub_cal[3]:
                hora_ev = st.number_input('Hora del evento (UK)', 0, 23, 15, key='hora_ev')
                ev = CAL.evento(sim_cal, int(hora_ev))
                if ev:
                    st.markdown('Con ' + str(ev['muestras']) + ' dias de historial, a las ' + str(ev['hora']) +
                                ':00 UK este instrumento se mueve de media **' + str(ev['mov_absoluto_pct']) +
                                '%** en la hora siguiente, y sube el ' + str(ev['pct_al_alza']) + '% de las veces. '
                                'Uno de cada diez dias se mueve mas del ' + str(ev['p90_pct']) + '%.')
                    st.dataframe(CAL.impacto_evento(pos_cal, sim_cal, ev).style.map(color_pnl, subset=['resultado']),
                                 hide_index=True, width='stretch', key='ev_cal')
                else:
                    st.caption('Sin datos suficientes para esa hora.')
            with sub_cal[4]:
                b_, ops_, m_ = A.historial(datetime.now(A.UK).replace(tzinfo=None) - timedelta(days=120))
                kl = CAL.kelly(ops_, c_cal['equity']) if len(ops_) else None
                if kl:
                    kk = st.columns(4)
                    kk[0].metric('Tus aciertos', str(kl['aciertos_pct']) + '%')
                    kk[1].metric('Relacion ganancia/perdida', kl['relacion'])
                    kk[2].metric('Kelly', str(kl['kelly_pct']) + '%')
                    kk[3].metric('Medio Kelly (prudente)', str(kl['medio_kelly_pct']) + '%')
                    (st.error if kl['kelly_pct'] <= 0 else st.info)(kl['veredicto'])
                    st.caption('Esperanza por operacion: ' + usd(kl['esperanza_por_operacion']) +
                               '. Si es negativa, ningun tamano arregla el sistema.')
                else:
                    st.caption('Hacen falta al menos 20 operaciones cerradas en los ultimos 120 dias.')
