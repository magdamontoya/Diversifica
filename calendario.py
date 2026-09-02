# -*- coding: utf-8 -*-
# ================================================================
# CALENDARIO ECONOMICO â€” DIVERSIFICA
# Fuente: Finnhub API
# Uso:  python calendario.py           -> hoy + manana
#       python calendario.py semana    -> 7 dias
# ================================================================

import requests
import sys
from datetime import datetime, timedelta
import pytz

from claves import FINNHUB_KEY as API_KEY
UK_TZ   = pytz.timezone('Europe/London')

# palabras clave -> instrumentos afectados
IMPACTO_INSTRUMENTOS = {
    'crude': 'XTIUSD XBRUSD',
    'oil': 'XTIUSD XBRUSD',
    'petroleum': 'XTIUSD XBRUSD',
    'gasoline': 'XTIUSD XBRUSD',
    'natural gas': 'NatGas',
    'eia': 'XTIUSD XBRUSD',
    'opec': 'XTIUSD XBRUSD',
    'fomc': 'TODOS',
    'fed ': 'TODOS',
    'interest rate': 'TODOS',
    'cpi': 'TODOS',
    'inflation': 'TODOS',
    'ppi': 'TODOS',
    'pce': 'TODOS',
    'nonfarm': 'TODOS',
    'payroll': 'TODOS',
    'unemployment': 'TODOS',
    'gdp': 'TODOS',
    'retail sales': 'NAS100 US30 XAUUSD',
    'consumer confidence': 'NAS100 US30',
    'ism': 'NAS100 US30',
    'pmi': 'NAS100 US30 GER40',
    'durable goods': 'NAS100 US30',
    'jobless': 'TODOS',
    'housing': 'NAS100 US30',
    'treasury': 'XAUUSD NAS100',
    'bond': 'XAUUSD NAS100',
}

PAISES = {'US': 'EEUU', 'GB': 'UK', 'EU': 'Euro', 'DE': 'Alemania',
          'JP': 'Japon', 'CN': 'China', 'CA': 'Canada'}
# paises que nos interesan
FILTRO_PAIS = {'US', 'GB', 'EU', 'DE', 'CN'}


def instrumentos_afectados(evento):
    e = evento.lower()
    hits = set()
    for clave, insts in IMPACTO_INSTRUMENTOS.items():
        if clave in e:
            for i in insts.split():
                hits.add(i)
    if 'TODOS' in hits:
        return 'TODOS'
    return ' '.join(sorted(hits)) if hits else ''


def impacto_txt(imp):
    try:
        i = int(imp)
    except:
        return 'BAJO '
    return {3: 'ALTO ', 2: 'MEDIO', 1: 'BAJO '}.get(i, 'BAJO ')


def obtener(desde, hasta):
    url = 'https://finnhub.io/api/v1/calendar/economic'
    try:
        r = requests.get(url, params={'from': desde, 'to': hasta,
                                      'token': API_KEY}, timeout=20)
        if r.status_code != 200:
            print('Error API: ' + str(r.status_code) + ' â€” ' + r.text[:200])
            return []
        d = r.json()
        return d.get('economicCalendar', d.get('result', []))
    except Exception as e:
        print('Error: ' + str(e))
        return []


def main():
    dias = 7 if (len(sys.argv) > 1 and sys.argv[1].lower().startswith('sem')) else 2
    hoy = datetime.now(UK_TZ).date()
    hasta = hoy + timedelta(days=dias)

    print('=' * 78)
    print('CALENDARIO ECONOMICO â€” ' + datetime.now(UK_TZ).strftime('%A %d %B %Y, %H:%M UK'))
    print('=' * 78)

    eventos = obtener(hoy.strftime('%Y-%m-%d'), hasta.strftime('%Y-%m-%d'))
    if not eventos:
        print('Sin eventos o error de conexion')
        return

    # organizar por dia
    por_dia = {}
    for e in eventos:
        pais = e.get('country', '')
        if pais not in FILTRO_PAIS:
            continue
        try:
            imp = int(e.get('impact', 1))
        except:
            imp = 1
        if imp < 2:              # solo medio y alto
            continue
        t = e.get('time', '')
        if not t:
            continue
        try:
            dt = datetime.strptime(t, '%Y-%m-%d %H:%M:%S')
            dt = pytz.UTC.localize(dt).astimezone(UK_TZ)
        except:
            continue
        por_dia.setdefault(dt.date(), []).append({
            'hora': dt.strftime('%H:%M'),
            'dt': dt,
            'pais': PAISES.get(pais, pais),
            'evento': e.get('event', ''),
            'imp': imp,
            'actual': e.get('actual'),
            'estimado': e.get('estimate'),
            'previo': e.get('prev'),
        })

    if not por_dia:
        print('Sin eventos de impacto medio/alto en el periodo')
        return

    ahora = datetime.now(UK_TZ)

    for dia in sorted(por_dia.keys()):
        if dia == hoy:
            titulo = 'HOY â€” ' + dia.strftime('%A %d/%m')
        elif dia == hoy + timedelta(days=1):
            titulo = 'MANANA â€” ' + dia.strftime('%A %d/%m')
        else:
            titulo = dia.strftime('%A %d/%m').upper()
        print('')
        print(titulo)
        print('-' * 78)

        for ev in sorted(por_dia[dia], key=lambda x: x['hora']):
            insts = instrumentos_afectados(ev['evento'])
            marca = ''
            if dia == hoy:
                dif = (ev['dt'] - ahora).total_seconds() / 60
                if -30 < dif < 0:
                    marca = ' <<< ACABA DE SALIR'
                elif 0 <= dif < 60:
                    marca = ' <<< EN ' + str(int(dif)) + ' MIN'
                elif dif < 0:
                    marca = ' (pasado)'

            linea = '  ' + ev['hora'] + ' | ' + impacto_txt(ev['imp']) + ' | '
            linea += ev['pais'].ljust(9) + '| ' + ev['evento'][:42].ljust(42)
            print(linea + marca)

            det = []
            if ev['estimado'] not in (None, ''):
                det.append('cons: ' + str(ev['estimado']))
            if ev['previo'] not in (None, ''):
                det.append('ant: ' + str(ev['previo']))
            if ev['actual'] not in (None, ''):
                det.append('REAL: ' + str(ev['actual']))
            if det:
                print('           ' + ' | '.join(det))
            if insts:
                print('           afecta: ' + insts)

    # ---- resumen de lo mas importante ----
    altos = []
    for dia in sorted(por_dia.keys()):
        for ev in por_dia[dia]:
            if ev['imp'] >= 3 and ev['dt'] > ahora:
                altos.append((ev['dt'], ev['evento'], instrumentos_afectados(ev['evento'])))
    if altos:
        print('')
        print('=' * 78)
        print('PROXIMOS EVENTOS DE ALTO IMPACTO')
        print('=' * 78)
        for dt, evento, insts in sorted(altos)[:6]:
            horas = (dt - ahora).total_seconds() / 3600
            cuando = ('en ' + str(round(horas, 1)) + 'h') if horas < 24 else dt.strftime('%a %d')
            print('  ' + dt.strftime('%d/%m %H:%M') + ' UK | ' + cuando.ljust(10) +
                  ' | ' + evento[:38].ljust(38) + (' | ' + insts if insts else ''))

    print('')
    print('=' * 78)


if __name__ == '__main__':
    main()
