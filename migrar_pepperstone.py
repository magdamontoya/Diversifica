# -*- coding: utf-8 -*-
# ================================================================
# MIGRADOR DOO PRIME -> PEPPERSTONE
#
# Recorre todos los .py de C:\diversifica\ y los adapta:
#   - Ruta del terminal MT5
#   - Nombres de simbolos
#   - Filling modes (Pepperstone usa 2 en todo)
#   - Valores por punto donde estan escritos a mano
#
# Hace BACKUP de cada archivo antes de tocarlo.
#
# Uso:
#   python migrar_pepperstone.py          -> muestra que cambiaria
#   python migrar_pepperstone.py aplicar  -> aplica los cambios
# ================================================================

import os
import re
import sys
import shutil
from datetime import datetime

CARPETA = r'C:\diversifica'
BACKUP  = r'C:\diversifica\backup_dooprime'

APLICAR = len(sys.argv) > 1 and sys.argv[1].lower() == 'aplicar'

# ---------- 1. RUTA DEL TERMINAL ----------
RUTA_VIEJA = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'
RUTA_NUEVA = 'C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe'

# ---------- 2. SIMBOLOS ----------
# Orden importa: los mas largos primero para no romper coincidencias
SIMBOLOS = [
    ('BTCUSD', 'BTCUSD'),
    ('ETHUSD', 'ETHUSD'),
    ('SOLUSD', 'SOLUSD'),
    ('XRPUSD', 'XRPUSD'),
    ('ADAUSD', 'ADAUSD'),
    ('SpotBrent',     'SpotBrent'),
    ('SpotCrude',     'SpotCrude'),
    ('NatGas',     'NatGas'),
    ('US500',      'US500'),
    # NAS100, US30, XAUUSD, GER40, XAGUSD -> se llaman igual
]

# ---------- 3. VALOR POR PUNTO ----------
# Solo donde este escrito a mano en diccionarios
VALOR_PUNTO_NUEVO = {
    'XAUUSD':    100.0,
    'US30':      1.0,
    'NAS100':    1.0,
    'US500':     1.0,
    'GER40':     1.16,
    'SpotBrent': 100.0,
    'SpotCrude': 100.0,
    'NatGas':    10000.0,
    'BTCUSD':    1.0,
    'ETHUSD':    1.0,
}

print('=' * 74)
print('MIGRADOR DOO PRIME -> PEPPERSTONE')
print('MODO: ' + ('APLICAR CAMBIOS' if APLICAR else 'SOLO MOSTRAR (usa "aplicar" para ejecutar)'))
print('=' * 74)

if not os.path.isdir(CARPETA):
    print('No existe la carpeta ' + CARPETA)
    raise SystemExit

if APLICAR and not os.path.isdir(BACKUP):
    os.makedirs(BACKUP)
    print('Carpeta de backup creada: ' + BACKUP)

SALTAR = ['exportar_datos.py','exportar_datos2.py','exportar_faltantes.py','extraer_5y.py']
archivos = [f for f in os.listdir(CARPETA) if f.endswith('.py') and f not in SALTAR]
if not archivos:
    print('No hay archivos .py en ' + CARPETA)
    raise SystemExit

total_cambios = 0
resumen = []

for arch in sorted(archivos):
    ruta = os.path.join(CARPETA, arch)
    try:
        with open(ruta, 'r', encoding='utf-8') as f:
            original = f.read()
    except UnicodeDecodeError:
        with open(ruta, 'r', encoding='latin-1') as f:
            original = f.read()

    texto = original
    cambios = []

    # --- ruta del terminal ---
    n = texto.count(RUTA_VIEJA)
    if n:
        texto = texto.replace(RUTA_VIEJA, RUTA_NUEVA)
        cambios.append('ruta MT5 (' + str(n) + ')')

    # variantes de la ruta con backslash
    ruta_bs = RUTA_VIEJA.replace('/', '\\\\')
    n = texto.count(ruta_bs)
    if n:
        texto = texto.replace(ruta_bs, RUTA_NUEVA.replace('/', '\\\\'))
        cambios.append('ruta MT5 backslash (' + str(n) + ')')

    # --- simbolos ---
    for viejo, nuevo in SIMBOLOS:
        # solo dentro de comillas, para no tocar comentarios sueltos
        for q in ["'", '"']:
            patron = q + viejo + q
            n = texto.count(patron)
            if n:
                texto = texto.replace(patron, q + nuevo + q)
                cambios.append(viejo + '->' + nuevo + ' (' + str(n) + ')')

    # --- filling modes: Pepperstone usa 2 ---
    n = len(re.findall(r"'type_filling':\s*[012]", texto))
    if n:
        texto = re.sub(r"'type_filling':\s*[012]", "'type_filling': 1", texto)
        cambios.append('filling->2 (' + str(n) + ')')

    n = len(re.findall(r"'filling':\s*\{[^}]*\}", texto))
    if n:
        texto = re.sub(r"'filling':\s*\{[^}]*\}",
                       "'filling':      {'XAUUSD': 2, 'US30': 2, 'NAS100': 2}", texto)
        cambios.append('dict filling (' + str(n) + ')')

    # --- valor por punto en diccionarios ---
    if 'valor_punto' in texto or 'VALOR_PUNTO' in texto:
        cambios.append('>>> REVISAR valor_punto A MANO')

    if cambios:
        total_cambios += 1
        resumen.append((arch, cambios))
        if APLICAR:
            shutil.copy2(ruta, os.path.join(BACKUP, arch))
            with open(ruta, 'w', encoding='utf-8') as f:
                f.write(texto)

# ---------- INFORME ----------
print('')
for arch, cambios in resumen:
    print(arch)
    for c in cambios:
        print('    ' + c)
    print('')

print('=' * 74)
print('Archivos con cambios: ' + str(total_cambios) + ' de ' + str(len(archivos)))
if APLICAR:
    print('Backups guardados en: ' + BACKUP)
    print('')
    print('SIGUIENTE PASO â€” validar sintaxis:')
    print('  python -c "import ast,os; [ast.parse(open(os.path.join(r\'C:\\diversifica\', f), encoding=\'utf-8\').read()) for f in os.listdir(r\'C:\\diversifica\') if f.endswith(\'.py\')]; print(\'Todo OK\')"')
else:
    print('')
    print('Para aplicar:  python migrar_pepperstone.py aplicar')

print('')
print('=' * 74)
print('TABLA DE VALOR POR PUNTO EN PEPPERSTONE')
print('=' * 74)
for k, v in VALOR_PUNTO_NUEVO.items():
    print('  ' + k.ljust(12) + str(v))
print('')
print('OJO: SpotBrent vale 100/punto, no 1000 como XBRUSD en Doo Prime.')
print('     Para la misma exposicion necesitas 10x mas lotes.')
print('     NatGas vale 10000/punto â€” extremadamente sensible.')
print('=' * 74)

