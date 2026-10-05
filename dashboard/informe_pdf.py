# -*- coding: utf-8 -*-
# ================================================================
# INFORME EN PDF — la pieza que se entrega al cliente
#
# Convierte el diagnostico en un PDF de seis paginas con graficos:
#
#   Portada      las tres cifras que resumen todo
#   1  Resumen   aciertos, ganancia y perdida media, peor operacion
#   2  Donde se va el dinero: duracion, hora, instrumento
#   3  Coste de ejecucion: lo que ningun diario mide
#   4  Probabilidad de ruina, con y sin las peores operaciones
#   5  Las reglas que salen de sus propios numeros
#   6  Metodo: como se midio y contra que se comparo
#
# Uso:
#   python informe_pdf.py mi_historial.csv 3520 "Nombre del cliente"
# ================================================================

import os
import sys
from datetime import datetime

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
                                PageBreak, Image as RLImage)

import ejecucion as EJ

AZUL = colors.HexColor('#1e3a8a')
AZUL_CLARO = colors.HexColor('#dbeafe')
GRIS = colors.HexColor('#64748b')
ROJO = colors.HexColor('#dc2626')
VERDE = colors.HexColor('#16a34a')
LINEA = colors.HexColor('#e2e8f0')
MARCA = 'Diversifica'


def _estilos():
    s = getSampleStyleSheet()
    s.add(ParagraphStyle('Titulo', parent=s['Title'], fontSize=26, textColor=AZUL,
                         spaceAfter=4, alignment=0, leading=30))
    s.add(ParagraphStyle('Sub', parent=s['Normal'], fontSize=11.5, textColor=GRIS,
                         spaceAfter=18, leading=16))
    s.add(ParagraphStyle('H2', parent=s['Heading2'], fontSize=15, textColor=AZUL,
                         spaceBefore=16, spaceAfter=8))
    s.add(ParagraphStyle('Cuerpo', parent=s['Normal'], fontSize=10.5, leading=15, spaceAfter=7))
    s.add(ParagraphStyle('Cifra', parent=s['Normal'], fontSize=34, textColor=AZUL,
                         leading=38, spaceAfter=2))
    s.add(ParagraphStyle('CifraPie', parent=s['Normal'], fontSize=10, textColor=GRIS,
                         leading=13, spaceAfter=14))
    s.add(ParagraphStyle('Nota', parent=s['Normal'], fontSize=8.5, textColor=GRIS, leading=11))
    return s


def _tabla(df, anchos=None, destacar=None):
    datos = [list(df.columns)] + df.astype(str).values.tolist()
    t = Table(datos, colWidths=anchos, hAlign='LEFT')
    estilo = [
        ('BACKGROUND', (0, 0), (-1, 0), AZUL),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8.5),
        ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')]),
        ('LINEBELOW', (0, 0), (-1, -1), 0.4, LINEA),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ('LEFTPADDING', (0, 0), (-1, -1), 7),
    ]
    if destacar:
        for fila, color in destacar:
            estilo.append(('TEXTCOLOR', (0, fila), (-1, fila), color))
            estilo.append(('FONTNAME', (0, fila), (-1, fila), 'Helvetica-Bold'))
    t.setStyle(TableStyle(estilo))
    return t


def _grafico_curva(dx, ruta):
    d = dx['datos'].sort_values('cerrada')
    cap = d.attrs.get('capital', 3500.0)
    peores = d.nsmallest(5, 'pnl_neto').index
    fig, ax = plt.subplots(figsize=(7.2, 3.1))
    ax.plot(d['cerrada'], cap + d['pnl_neto'].cumsum(), color='#dc2626', lw=1.6, label='Tu curva real')
    sin = d.drop(peores)
    ax.plot(sin['cerrada'], cap + sin['pnl_neto'].cumsum(), color='#16a34a', lw=1.6,
            label='Sin las 5 peores operaciones')
    ax.axhline(cap, color='#94a3b8', ls='--', lw=1)
    ax.legend(frameon=False, fontsize=8.5, loc='upper left')
    ax.grid(alpha=0.25); ax.set_ylabel('USD', fontsize=8.5)
    ax.tick_params(labelsize=8)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, p: format(int(v), ',')))
    for sp in ('top', 'right'): ax.spines[sp].set_visible(False)
    plt.tight_layout(); plt.savefig(ruta, dpi=150); plt.close()


def _grafico_duracion(dx, ruta):
    t = dx['por_duracion']
    if t is None or len(t) == 0: return False
    orden = ['0-5 min', '5-15 min', '15-60 min', '1-4 horas', 'mas de 4 horas']
    t = t.set_index('grupo_minutos').reindex([o for o in orden if o in t['grupo_minutos'].values]).reset_index()
    fig, ax = plt.subplots(figsize=(7.2, 2.9))
    col = ['#16a34a' if v > 0 else '#dc2626' for v in t['resultado']]
    ax.bar(t['grupo_minutos'], t['resultado'], color=col)
    ax.axhline(0, color='#334155', lw=1)
    ax.grid(alpha=0.25, axis='y'); ax.tick_params(labelsize=8.5)
    ax.set_ylabel('USD', fontsize=8.5)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, p: format(int(v), ',')))
    for sp in ('top', 'right'): ax.spines[sp].set_visible(False)
    plt.tight_layout(); plt.savefig(ruta, dpi=150); plt.close()
    return True


def _grafico_coste(dx, ruta):
    ej = dx.get('ejecucion')
    if not ej or ej.get('por_instrumento') is None or len(ej['por_instrumento']) == 0: return False
    g = ej['por_instrumento'].head(6)
    fig, ax = plt.subplots(figsize=(7.2, 2.9))
    x = np.arange(len(g))
    ax.bar(x - 0.2, g['resultado'], width=0.4, color='#2563eb', label='Resultado')
    ax.bar(x + 0.2, -g['coste_spread'], width=0.4, color='#f59e0b', label='Coste de spread')
    ax.set_xticks(x); ax.set_xticklabels(g['simbolo'], fontsize=8.5)
    ax.axhline(0, color='#334155', lw=1)
    ax.legend(frameon=False, fontsize=8.5); ax.grid(alpha=0.25, axis='y')
    ax.tick_params(labelsize=8); ax.set_ylabel('USD', fontsize=8.5)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, p: format(int(v), ',')))
    for sp in ('top', 'right'): ax.spines[sp].set_visible(False)
    plt.tight_layout(); plt.savefig(ruta, dpi=150); plt.close()
    return True


def _grafico_montecarlo(dx, ruta):
    con = dx.get('montecarlo_con'); sin = dx.get('montecarlo_sin')
    if not con or not sin: return False
    fig, ax = plt.subplots(figsize=(7.2, 2.7))
    etiquetas = ['Probabilidad de\nquedarse sin cuenta', 'Probabilidad de\nperder la mitad',
                 'Probabilidad de\nterminar en positivo']
    a = [con['prob_quiebra_pct'], con['prob_perder_mitad_pct'], con['prob_positivo_pct']]
    b = [sin['prob_quiebra_pct'], sin['prob_perder_mitad_pct'], sin['prob_positivo_pct']]
    x = np.arange(len(etiquetas))
    ax.bar(x - 0.2, a, width=0.4, color='#dc2626', label='Con todas las operaciones')
    ax.bar(x + 0.2, b, width=0.4, color='#16a34a', label='Sin las 5 peores')
    for i, (va, vb) in enumerate(zip(a, b)):
        ax.text(i - 0.2, va + 1.5, str(va) + '%', ha='center', fontsize=8.5)
        ax.text(i + 0.2, vb + 1.5, str(vb) + '%', ha='center', fontsize=8.5)
    ax.set_xticks(x); ax.set_xticklabels(etiquetas, fontsize=8.5)
    ax.set_ylim(0, 112); ax.legend(frameon=False, fontsize=8.5, loc='upper center', ncol=2)
    ax.grid(alpha=0.25, axis='y'); ax.tick_params(labelsize=8)
    for sp in ('top', 'right'): ax.spines[sp].set_visible(False)
    plt.tight_layout(); plt.savefig(ruta, dpi=150); plt.close()
    return True


def _pie(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(LINEA); canvas.setLineWidth(0.5)
    canvas.line(20 * mm, 15 * mm, 190 * mm, 15 * mm)
    canvas.setFont('Helvetica', 7.5); canvas.setFillColor(GRIS)
    canvas.drawString(20 * mm, 10.5 * mm, MARCA + ' · Auditoria de operativa · ' +
                      datetime.now().strftime('%d/%m/%Y'))
    canvas.drawRightString(190 * mm, 10.5 * mm, 'Pagina ' + str(canvas.getPageNumber()))
    canvas.setFont('Helvetica', 6.5)
    canvas.drawString(20 * mm, 7 * mm, 'Analisis de datos propios del cliente. No constituye asesoria de inversion.')
    canvas.restoreState()


def generar(dx, salida, cliente='', capital=None):
    s = _estilos()
    carpeta = os.path.dirname(os.path.abspath(salida)) or '.'
    g1 = os.path.join(carpeta, '_g_curva.png')
    g2 = os.path.join(carpeta, '_g_duracion.png')
    g3 = os.path.join(carpeta, '_g_coste.png')
    g4 = os.path.join(carpeta, '_g_montecarlo.png')
    _grafico_curva(dx, g1)
    hay_dur = _grafico_duracion(dx, g2)
    hay_coste = _grafico_coste(dx, g3)
    hay_mc = _grafico_montecarlo(dx, g4)

    r = dx['resumen']; con = dx['montecarlo_con']; sin = dx['montecarlo_sin']
    ej = dx.get('ejecucion')
    d = dx['datos']
    desde = str(pd.to_datetime(d['abierta']).min())[:10]
    hasta = str(pd.to_datetime(d['cerrada']).max())[:10]

    doc = SimpleDocTemplate(salida, pagesize=A4, title='Auditoria de operativa',
                            author=MARCA, leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=20 * mm, bottomMargin=22 * mm)
    h = []

    # ---------- PORTADA ----------
    h.append(Paragraph('Auditoria de operativa', s['Titulo']))
    sub = (cliente + ' · ' if cliente else '') + str(r['operaciones']) + ' operaciones · ' + \
          desde + ' a ' + hasta
    h.append(Paragraph(sub, s['Sub']))
    h.append(Spacer(1, 10))

    cifras = []
    if ej and ej.get('resumen'):
        cifras.append((str(ej['resumen']['pct_de_lo_ganado']) + '%',
                       'de todo lo que ganaste se fue en coste de ejecucion'))
    cifras.append((str(r['aciertos_pct']) + '%',
                   'de aciertos, y aun asi el resultado es ' + str(r['resultado_total']) + ' USD'))
    if con:
        cifras.append((str(con['prob_quiebra_pct']) + '%',
                       'de probabilidad de quedarte sin cuenta repitiendo esta operativa'))
    for valor, texto in cifras:
        h.append(Paragraph(valor, s['Cifra']))
        h.append(Paragraph(texto, s['CifraPie']))

    h.append(Spacer(1, 12))
    h.append(Paragraph('Que hay dentro', s['H2']))
    for linea in ['Donde se va el dinero: por duracion, hora del dia e instrumento.',
                  'Cuanto cuesta ejecutar, cruzando cada operacion con los ticks del mercado.',
                  'Con que probabilidad esta operativa termina sin cuenta.',
                  'Y las reglas que salen de tus propios numeros, con la cifra que las justifica.']:
        h.append(Paragraph('— ' + linea, s['Cuerpo']))
    h.append(PageBreak())

    # ---------- 1. RESUMEN ----------
    h.append(Paragraph('1. El resumen', s['H2']))
    filas = [['Operaciones', str(r['operaciones']) + ' en ' + str(r['dias_operados']) + ' dias'],
             ['Aciertos', str(r['aciertos_pct']) + '%'],
             ['Resultado total', str(r['resultado_total']) + ' USD'],
             ['Ganancia media', '+' + str(r['ganancia_media']) + ' USD'],
             ['Perdida media', str(r['perdida_media']) + ' USD']]
    if r['cuantas_borra']:
        filas.append(['Cada perdida borra', str(r['cuantas_borra']) + ' operaciones ganadoras'])
    filas += [['Peor operacion', str(r['peor']) + ' USD (' + str(r['peor_pct_de_lo_ganado']) +
               '% de lo ganado)'],
              ['Duracion mediana', str(r['minutos_mediana']) + ' minutos']]
    h.append(_tabla(pd.DataFrame(filas, columns=['Metrica', 'Valor']), [60 * mm, 105 * mm]))
    h.append(Spacer(1, 10))
    h.append(Paragraph('Tu curva real frente a la que tendrias sin tus cinco peores operaciones:',
                       s['Cuerpo']))
    h.append(RLImage(g1, width=165 * mm, height=71 * mm))
    h.append(PageBreak())

    # ---------- 2. DONDE SE VA EL DINERO ----------
    h.append(Paragraph('2. Donde se va el dinero', s['H2']))
    if hay_dur:
        h.append(Paragraph('Por duracion de la operacion:', s['Cuerpo']))
        h.append(RLImage(g2, width=165 * mm, height=66 * mm))
    for titulo, clave, col in [('Por hora del dia (hora de Londres)', 'por_franja', 'franja'),
                               ('Por instrumento', 'por_instrumento', 'simbolo')]:
        t = dx.get(clave)
        if t is None or len(t) == 0: continue
        h.append(Spacer(1, 8))
        h.append(Paragraph(titulo, s['Cuerpo']))
        cols = [c for c in (col, 'operaciones', 'aciertos_pct', 'resultado', 'media', 'peor')
                if c in t.columns]
        t2 = t[cols].head(7).rename(columns={col: 'Grupo', 'operaciones': 'Ops',
                                             'aciertos_pct': 'Aciertos %', 'resultado': 'Resultado',
                                             'media': 'Media', 'peor': 'Peor'})
        h.append(_tabla(t2, [36 * mm] + [25 * mm] * (len(cols) - 1)))
    h.append(PageBreak())

    # ---------- 3. COSTE DE EJECUCION ----------
    h.append(Paragraph('3. Lo que cuesta ejecutar', s['H2']))
    if ej and ej.get('veredicto'):
        h.append(Paragraph('Cada operacion se cruza con los ticks reales del mercado en ese '
                           'milisegundo. Ningun diario de operaciones mide esto.', s['Cuerpo']))
        for x in ej['veredicto']:
            h.append(Paragraph('— ' + x, s['Cuerpo']))
        if hay_coste:
            h.append(Spacer(1, 6))
            h.append(RLImage(g3, width=165 * mm, height=66 * mm))
        pi = ej.get('por_instrumento')
        if pi is not None and len(pi):
            cols = [c for c in ('simbolo', 'operaciones', 'resultado', 'coste_spread',
                                'coste_medio', 'coste_vs_resultado') if c in pi.columns]
            h.append(Spacer(1, 6))
            pi2 = pi[cols].head(7).rename(columns={
                'simbolo': 'Instrumento', 'operaciones': 'Ops', 'resultado': 'Resultado',
                'coste_spread': 'Coste spread', 'coste_medio': 'Coste medio',
                'coste_vs_resultado': 'Coste / resultado'})
            h.append(_tabla(pi2, [28 * mm, 17 * mm, 28 * mm, 28 * mm, 28 * mm, 32 * mm]))
            h.append(Paragraph('La ultima columna es cuantas veces el coste del spread supera al '
                               'resultado de ese instrumento. Por encima de 1, el spread se lleva '
                               'mas de lo que deja la operativa.', s['Nota']))
    else:
        h.append(Paragraph('No se pudo calcular el coste de ejecucion: hacen falta los ticks del '
                           'periodo analizado.', s['Cuerpo']))
    h.append(PageBreak())

    # ---------- 4. PROBABILIDAD DE RUINA ----------
    h.append(Paragraph('4. Si repitieras esta operativa', s['H2']))
    if con and sin:
        h.append(Paragraph('Se remuestrean 250 operaciones de tu propia distribucion, 4.000 veces. '
                           'No son supuestos: son tus resultados reales en otro orden.', s['Cuerpo']))
        if hay_mc:
            h.append(RLImage(g4, width=165 * mm, height=62 * mm))
        comp = pd.DataFrame([con, sin], index=['Con todas', 'Sin las 5 peores']).T.reset_index()
        comp.columns = ['Metrica', 'Con todas', 'Sin las 5 peores']
        h.append(Spacer(1, 6))
        h.append(_tabla(comp, [62 * mm, 45 * mm, 45 * mm]))
    h.append(PageBreak())

    # ---------- 5. LAS REGLAS ----------
    h.append(Paragraph('5. Las reglas que salen de tus numeros', s['H2']))
    h.append(Paragraph('Cada una con la cifra que la justifica. No son consejos generales: '
                       'salen de tus propias operaciones.', s['Cuerpo']))
    for x in dx['reglas']:
        h.append(Spacer(1, 4))
        t = Table([[Paragraph(x, s['Cuerpo'])]], colWidths=[165 * mm])
        t.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), AZUL_CLARO),
                               ('LEFTPADDING', (0, 0), (-1, -1), 10),
                               ('RIGHTPADDING', (0, 0), (-1, -1), 10),
                               ('TOPPADDING', (0, 0), (-1, -1), 7),
                               ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
                               ('LINEBEFORE', (0, 0), (0, -1), 3, AZUL)]))
        h.append(t)

    # ---------- 6. METODO ----------
    h.append(Spacer(1, 16))
    h.append(Paragraph('6. Como se midio', s['H2']))
    metodo = [
        'Los datos salen del historial de operaciones de la propia cuenta, sin estimaciones.',
        'El coste de ejecucion se calcula cruzando cada operacion con el tick vigente en ese '
        'milisegundo, no con el precio de cierre de la vela.',
        'La probabilidad de ruina se obtiene remuestreando la distribucion real de resultados, '
        'no suponiendo una tasa de acierto.',
        'Las reglas solo se incluyen cuando la diferencia es grande y hay muestra suficiente.',
    ]
    for x in metodo:
        h.append(Paragraph('— ' + x, s['Cuerpo']))
    h.append(Spacer(1, 10))
    h.append(Paragraph('Este informe analiza datos propios del cliente y no constituye asesoria '
                       'de inversion ni recomendacion de compra o venta.', s['Nota']))

    doc.build(h, onFirstPage=_pie, onLaterPages=_pie)
    for g in (g1, g2, g3, g4):
        if os.path.exists(g):
            try: os.remove(g)
            except OSError: pass
    return salida


def _cli_no_disponible():
    """En el dashboard el informe se genera desde la pestana Mi operativa."""
    raise SystemExit('Usa el boton de la pestana Mi operativa.')


if __name__ == '__main__':
    _cli_no_disponible()
