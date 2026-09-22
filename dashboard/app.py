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
tab_res, tab_merc, tab_hist = st.tabs(['Resumen', 'Mercados', 'Historial'])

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
            col = 'rgba(22,163,74,{})' if n['neto'] > 0 else 'rgba(220,38,38,{})'
            fig.add_hline(y=n['nivel'], line=dict(color=col.format(0.25 + 0.6 * n['fuerza'] / 100), width=1 + 2 * n['fuerza'] / 100),
                          row=1, col=1)
        if poc is not None:
            fig.add_hline(y=poc, line=dict(color='orange', dash='dash', width=2), annotation_text='POC ' + str(poc),
                          annotation_position='top left', row=1, col=1)
    fig.add_hline(y=an['tick']['bid'], line=dict(color='#60a5fa', dash='dot', width=1),
                  annotation_text='bid ' + str(round(an['tick']['bid'], an['dec'])), annotation_position='bottom right', row=1, col=1)
    if len(posiciones):
        for _, p in posiciones[posiciones['simbolo'] == sim].iterrows():
            fig.add_hline(y=p['entrada'], line=dict(color='white', width=2), annotation_text=p['tipo'] + ' ' + str(p['lotes']), row=1, col=1)
            if p['sl']: fig.add_hline(y=p['sl'], line=dict(color='#dc2626', dash='dash'), annotation_text='SL', row=1, col=1)
            if p['tp']: fig.add_hline(y=p['tp'], line=dict(color='#16a34a', dash='dash'), annotation_text='TP', row=1, col=1)
    fig.update_layout(height=560, margin=dict(l=10, r=10, t=10, b=10), template='plotly_dark', showlegend=False,
                      xaxis_rangeslider_visible=False, barmode='relative', bargap=0.05)
    fig.update_yaxes(range=[ymin - margen, ymax + margen])
    st.plotly_chart(fig, width='stretch', key='graf_' + sim)


def panel(an):
    t = an['tick']; dec = an['dec']
    k = st.columns(3)
    k[0].metric('Venta (bid)', '{:,.{d}f}'.format(t['bid'], d=dec))
    k[1].metric('Compra (ask)', '{:,.{d}f}'.format(t['ask'], d=dec))
    k[2].metric('Spread', '{:,.{d}f}'.format(t['spread'], d=dec))
    tend = an['tendencia']
    st.markdown('**Plan del dia:** ' + tend['plan'] + '  \nD1 ' + tend['d1'] + ' · H1 ' + tend['h1'])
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
    if len(an['rangos']):
        st.markdown('**Rangos** (posicion del precio dentro de cada ventana)')
        st.dataframe(an['rangos'], hide_index=True, width='stretch', key='rangos_' + an['simbolo'])


with tab_merc:
    sub = st.tabs([A.INSTRUMENTOS[s]['nombre'] + ' (' + s + ')' for s in A.INSTRUMENTOS])
    for pestana, sim in zip(sub, A.INSTRUMENTOS):
        with pestana:
            @st.fragment(run_every=refresco)
            def mercado(sim=sim):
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
            mercado()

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
