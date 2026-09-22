# -*- coding: utf-8 -*-
# ================================================================
# ORDENAR EL SERVIDOR — Diversifica
#
# Por defecto SOLO MUESTRA EL PLAN. No toca nada.
#     python C:\diversifica\ordenar.py
#
# Para aplicarlo, despues de revisar el plan:
#     python C:\diversifica\ordenar.py --ejecutar
#
# Que hace:
#   1. Deja en C:\diversifica solo los scripts que usamos (tus comandos
#      de siempre siguen funcionando igual, con las mismas rutas).
#   2. Mueve el resto a C:\diversifica\_archivo con "git mv", asi el
#      historial se conserva y se puede recuperar cualquier cosa.
#   3. Saca FUERA del repositorio la carpeta backup_dooprime (tiene claves
#      escritas dentro) y los datos antiguos -> C:\diversifica_archivo
#   4. Crea .gitignore para que datos, zips, claves y registros nunca
#      se suban a GitHub, y los quita del indice si ya estaban.
#
# Nada se borra. Si un script activo usa uno de los que se van a archivar,
# ese no se mueve y te avisa.
# ================================================================

import os, re, sys, stat, shutil, subprocess
from pathlib import Path

BASE = Path(os.environ.get('DIVERSIFICA_BASE', 'C:/diversifica'))
FUERA = Path(os.environ.get('DIVERSIFICA_FUERA', 'C:/diversifica_archivo'))           # fuera del repositorio
ARCHIVO = BASE / '_archivo'
EJECUTAR = '--ejecutar' in sys.argv

# ---------- lo que se queda en la raiz (en uso) ----------
ACTIVOS = {
    # operativa manual
    'checklist.py', 'checklist_btc.py', 'flujo.py', 'analisis_oro.py', 'analisis_xbrusd.py',
    'analisis_nas100.py', 'analisis_completo.py', 'entro.py', 'lotes.py', 'seguro.py', 'calendario.py',
    # monitores e informes
    'monitor_oportunidades.py', 'monitor_noticias.py', 'analisis_institucional.py', 'posicionamiento.py',
    # bot (se corregira con motor.py)
    'bot.py', 'bot_simular.py', 'finbert_news.py',
    # datos
    'exportar_backtest.py', 'exportar_m1_backtest.py',
    # utilidades del orden
    'inventario.py', 'ordenar.py', 'claves.py',
}

# ---------- a _archivo, agrupados (se conservan en Git) ----------
GRUPOS = {
    'bots_antiguos': ['bot_v14.py', 'bot_backup_v13.py', 'bot_backup_v14_ger40.py', 'bot_v7_backup.py'],
    'investigacion': ['backtest_entro.py', 'bot_vs_manual.py', 'comparativa_manual_bot.py', 'analisis_performance.py',
                      'replay_dia.py', 'replay_riesgo.py', 'replay_bot_v14.py', 'replay_filtro_delta.py',
                      'plan_salida.py', 'escaner_bot_todos.py'],
    'ordenes_sueltas': ['add_xauusd.py', 'buy_amzn.py', 'buy_ger40.py', 'buy_ger40_015.py', 'buy_goog2.py',
                        'buy_goog_nas.py', 'buy_mar.py', 'buy_nas100.py', 'buy_nas100_manual.py', 'buy_nas100_tp2.py',
                        'sell_limit_xng.py', 'pyramid_nas100.py', 'cerrar_todo.py', 'ver_trades.py',
                        'ver_trades_hoy.py', 'ver_senales.py'],
    'analisis_antiguos': ['analisis_energia.py', 'analisis_energy.py', 'analisis_ger40.py', 'analisis_ger40_nas100.py',
                          'analisis_sp500.py', 'analisis_xtiusd.py', 'bollinger.py', 'confluencia.py',
                          'contexto_macro.py', 'correlaciones.py', 'tendencia_d1_nas100.py', 'ticks_nas100.py',
                          'smart_ger40.py', 'smart_nas100.py', 'sr_3instrumentos.py', 'sr_amzn.py', 'sr_ger40.py',
                          'sr_mar.py', 'sr_nas100.py', 'sr_tech.py', 'sr_txn.py'],
    'monitores_antiguos': ['monitor_hormuz.py', 'monitor_velas.py', 'monitor_xau_nas.py', 'scalp_monitor.py',
                           'scanner.py', 'scanner_full.py'],
    'migracion_y_datos_antiguos': ['migrar_pepperstone.py', 'exportar_m1.py', 'exportar_pepperstone.py',
                                   'exportar_datos.py', 'exportar_datos2.py', 'exportar_faltantes.py', 'extraer_5y.py',
                                   'download_energy.py', 'download_hoy.py', 'download_m5.py', 'download_natgas.py',
                                   'fix.py', 'fix2.py'],
}

# ---------- fuera del repositorio ----------
CARPETAS_FUERA = ['backup_dooprime', 'data_energy', 'data_hoy', 'data_m5', 'datos', 'datos2', 'datos_5y', 'datos_pepperstone']
ARCHIVOS_FUERA = ['datos_5y.zip', 'datos_m1_2026.zip', 'datos_mt5_2y.zip', 'datos_pepperstone.zip',
                  'GER40_M1.csv', 'NAS100_M1.csv', 'US30_M1.csv', 'XAUUSD_M1.csv', 'XBRUSD_M1.csv']

GITIGNORE = """# --- Diversifica: nunca subir a GitHub ---
# secretos
claves.py
.env
*.key
# datos pesados y resultados
*.zip
*.csv
datos_*/
data_*/
# registros y estado del dia
log*.txt
plan_hoy.json
# python
__pycache__/
*.pyc
"""


def git(*args):
    r = subprocess.run(['git', '-C', str(BASE)] + list(args), capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()


def texto(p):
    try: return p.read_text(encoding='utf-8', errors='ignore')
    except OSError: return ''


_, salida = git('ls-files')
TRACKED = set(salida.splitlines())
# ordenar.py e inventario.py mencionan todos los nombres: no cuentan como "uso"
activos_txt = {n: texto(BASE / n) for n in ACTIVOS if (BASE / n).exists() and n not in ('ordenar.py', 'inventario.py')}


def lo_usa_un_activo(nombre):
    stem = Path(nombre).stem
    for n, t in activos_txt.items():
        if n == nombre: continue
        if re.search(r'^\s*(from\s+' + re.escape(stem) + r'\s+import|import\s+' + re.escape(stem) + r'\b)', t, re.M) \
                or (nombre in t):
            return n
    return None


print('=' * 90)
print(('EJECUTANDO' if EJECUTAR else 'PLAN (no se toca nada; agrega --ejecutar para aplicarlo)') + ' — ' + str(BASE))
print('=' * 90)

# ---------- 1. scripts a _archivo ----------
movs = []; retenidos = []
for grupo, lista in GRUPOS.items():
    for n in lista:
        p = BASE / n
        if not p.exists(): continue
        quien = lo_usa_un_activo(n)
        if quien:
            retenidos.append((n, quien)); continue
        movs.append((n, grupo))
print('\n1. SCRIPTS QUE SE ARCHIVAN en _archivo\\ (' + str(len(movs)) + ')')
for g in GRUPOS:
    xs = [n for n, gg in movs if gg == g]
    if xs: print('   ' + g.ljust(28) + ', '.join(xs))
if retenidos:
    print('   SE QUEDAN porque un script activo los usa:')
    for n, q in retenidos: print('      ' + n + '  (lo usa ' + q + ')')

# ---------- 2. fuera del repositorio ----------
fuera = []
for n in CARPETAS_FUERA + ARCHIVOS_FUERA:
    p = BASE / n
    if not p.exists(): continue
    # solo cuenta si aparece como ruta: 'datos/..', "datos\\..", 'datos'
    patron = r'''(['"/\\])''' + re.escape(n) + r'''(['"/\\])'''
    quien = next((a for a, t in activos_txt.items() if re.search(patron, t)), None) if n in CARPETAS_FUERA else None
    if quien:
        retenidos.append((n, quien)); print('   (se queda ' + n + ': lo menciona ' + quien + ')'); continue
    fuera.append(n)
print('\n2. SE SACAN DEL REPOSITORIO a ' + str(FUERA) + ' (' + str(len(fuera)) + ')')
for n in fuera: print('   ' + n)

# ---------- 3. lo que queda en la raiz ----------
restantes = sorted(p.name for p in BASE.iterdir() if p.is_file() and p.suffix == '.py'
                   and p.name not in {m for m, _ in movs})
no_clasif = [n for n in restantes if n not in ACTIVOS]
print('\n3. QUEDAN EN C:\\diversifica (' + str(len(restantes)) + ' scripts)')
print('   ' + ', '.join(n for n in restantes if n in ACTIVOS))
if no_clasif:
    print('   Sin clasificar (se dejan donde estan): ' + ', '.join(no_clasif))
faltan = sorted(n for n in ACTIVOS if not (BASE / n).exists())
if faltan:
    print('   No estan en el servidor: ' + ', '.join(faltan))

# ---------- 4. git ----------
pesados = [f for f in TRACKED if f.lower().endswith(('.zip', '.csv')) or f == 'claves.py'
           or f.startswith(('datos_', 'data_'))]
print('\n4. GIT')
print('   .gitignore: ' + ('se reemplaza' if (BASE / '.gitignore').exists() else 'se crea') + ' (datos, zips, claves, registros)')
print('   Archivos pesados o secretos que hoy estan dentro de Git y se quitan del indice (no del disco): ' + str(len(pesados)))
for f in sorted(pesados)[:15]: print('      ' + f)
if len(pesados) > 15: print('      ... y ' + str(len(pesados) - 15) + ' mas')

if not EJECUTAR:
    print('\nRevisa el plan. Si esta bien:  python C:\\diversifica\\ordenar.py --ejecutar')
    sys.exit(0)

# ================================================================
# EJECUCION
# ================================================================
print('\nAplicando...')
(BASE / '.gitignore').write_text(GITIGNORE, encoding='utf-8')
for f in pesados:
    git('rm', '-r', '--cached', '--quiet', f)

def liberar(p):
    # quita el atributo "solo lectura" de un archivo o de toda una carpeta
    try:
        if p.is_dir():
            for r, ds, fs in os.walk(p):
                for x in ds + fs:
                    try: os.chmod(os.path.join(r, x), stat.S_IWRITE | stat.S_IREAD)
                    except OSError: pass
        os.chmod(p, stat.S_IWRITE | stat.S_IREAD)
    except OSError:
        pass


fallos = []; hechos = 0
for n, g in movs:
    src = BASE / n; destino = ARCHIVO / g; destino.mkdir(parents=True, exist_ok=True); dst = destino / n
    if not src.exists():
        continue
    liberar(src)
    if dst.exists():                     # copia que dejo un intento anterior
        liberar(dst); dst.unlink()
    try:
        if n in TRACKED:
            code, out = git('mv', n, '_archivo/' + g + '/' + n)
            if code != 0: raise OSError(out)
        else:
            shutil.move(str(src), str(dst))
        hechos += 1
    except Exception:
        try:
            shutil.move(str(src), str(dst)); hechos += 1
        except Exception as e:
            fallos.append((n, str(e)))
            if dst.exists() and src.exists():
                try: dst.unlink()
                except OSError: pass

FUERA.mkdir(parents=True, exist_ok=True)
for n in fuera:
    src = BASE / n
    if not src.exists(): continue
    dst = FUERA / n
    if dst.exists():
        dst = FUERA / (Path(n).stem + '_dup' + Path(n).suffix)
    liberar(src)
    try:
        shutil.move(str(src), str(dst)); hechos += 1
    except Exception as e:
        fallos.append((n, str(e)))

print('   Movidos: ' + str(hechos))
if fallos:
    print('   NO se pudieron mover (' + str(len(fallos)) + '): probablemente estan abiertos en otro programa')
    for n, e in fallos: print('      ' + n + '  ->  ' + e[:90])
    print('   Cierra editores o ventanas que los tengan abiertos y vuelve a ejecutar: solo movera lo que falte.')

(ARCHIVO / 'LEEME.txt').write_text(
    'Scripts archivados el ' + __import__('datetime').date.today().isoformat() + '.\n'
    'No se usan en la operativa actual. Se conservan con su historial de Git.\n'
    'Para recuperar uno: copiarlo de vuelta a C:\\diversifica\n', encoding='utf-8')

git('add', '-A')
code, out = git('commit', '-m', 'Orden del servidor: archivo de scripts antiguos, .gitignore, datos fuera del repositorio')
print('   Commit: ' + (out.splitlines()[0] if out else 'sin cambios'))
print('\nListo. Falta subirlo a GitHub:  git -C C:\\diversifica push')
print('Datos antiguos y backup_dooprime en: ' + str(FUERA))