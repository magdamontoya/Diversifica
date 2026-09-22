# -*- coding: utf-8 -*-
# ================================================================
# INVENTARIO DEL SERVIDOR — solo lee, no mueve ni borra nada
#
# Revisa C:\diversifica (y subcarpetas) y responde:
#   - que archivos hay, cuanto pesan y cuando se modificaron por ultima vez
#   - que scripts usan a otros scripts (dependencias)
#   - cuales tienen claves o tokens escritos dentro (sin mostrarlos)
#   - cuales siguen apuntando a Doo Prime
#   - que tareas programadas de Windows ejecutan algo de aqui
#   - que esta en Git y que no
#
# Uso:   python C:\diversifica\inventario.py
# Crea:  C:\diversifica\inventario.csv
# ================================================================

import os, re, csv, subprocess, sys
from datetime import datetime
from pathlib import Path

BASE = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('C:/diversifica')
SALTAR = {'.git', '__pycache__', '.venv', 'venv', 'node_modules', '.ipynb_checkpoints'}
HOY = datetime.now()

PAT_SECRETO = re.compile(r'''(api[_-]?key|apikey|token|secret|password|passwd|bot_token)\s*[=:]\s*['"][A-Za-z0-9_\-:.]{12,}['"]''', re.I)
PAT_TELEGRAM = re.compile(r'\b\d{8,10}:[A-Za-z0-9_-]{30,}\b')
PAT_DOO = re.compile(r'doo\s*prime|dooprime|DooTechnology|Doo Prime', re.I)
PAT_IMPORT = re.compile(r'^\s*(?:from\s+([\w\.]+)\s+import|import\s+([\w\.]+))', re.M)


def ejecutar(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60, shell=isinstance(cmd, str))
        return r.stdout
    except Exception:
        return ''


# ---------- archivos ----------
archivos = []
for raiz, dirs, files in os.walk(BASE):
    dirs[:] = [d for d in dirs if d not in SALTAR]
    for f in files:
        p = Path(raiz) / f
        try:
            st = p.stat()
        except OSError:
            continue
        archivos.append(p)

scripts = [p for p in archivos if p.suffix.lower() == '.py']
nombres_py = {p.stem: p for p in scripts}
textos = {}
for p in scripts:
    try:
        textos[p] = p.read_text(encoding='utf-8', errors='ignore')
    except OSError:
        textos[p] = ''

# ---------- git ----------
en_git = set()
salida = ejecutar(['git', '-C', str(BASE), 'ls-files'])
for linea in salida.splitlines():
    en_git.add((BASE / linea.strip()).resolve())
git_ok = bool(salida)

# ---------- tareas programadas ----------
tareas = []
salida = ejecutar('schtasks /query /fo CSV /v')
if salida:
    lector = csv.reader(salida.splitlines())
    cab = None
    for fila in lector:
        if not fila: continue
        if cab is None or fila[0] in ('HostName', 'Nombre de host'):
            cab = fila; continue
        d = dict(zip(cab, fila))
        nombre = d.get('TaskName') or d.get('Nombre de tarea') or ''
        accion = d.get('Task To Run') or d.get('Tarea que se ejecutará') or ''
        if 'diversifica' in accion.lower() or 'python' in accion.lower():
            tareas.append({'tarea': nombre, 'ejecuta': accion,
                           'estado': d.get('Scheduled Task State') or d.get('Status') or d.get('Estado') or '',
                           'ultima': d.get('Last Run Time') or d.get('Hora de la última ejecución') or '',
                           'proxima': d.get('Next Run Time') or d.get('Hora próxima ejecución') or ''})
    vistos = set(); tareas = [t for t in tareas if not (t['tarea'] in vistos or vistos.add(t['tarea']))]
en_tareas = {p for p in scripts for t in tareas if p.name.lower() in t['ejecuta'].lower()}

# ---------- analisis por archivo ----------
filas = []
for p in archivos:
    st = p.stat()
    mod = datetime.fromtimestamp(st.st_mtime)
    fila = {'ruta': str(p.relative_to(BASE)), 'tipo': p.suffix.lower() or '(sin)', 'kb': round(st.st_size / 1024, 1),
            'modificado': mod.strftime('%Y-%m-%d'), 'dias': (HOY - mod).days,
            'en_git': 'si' if p.resolve() in en_git else 'no', 'lineas': '', 'usa': '', 'usado_por': '',
            'secretos': '', 'doo_prime': '', 'tarea_programada': 'si' if p in en_tareas else ''}
    if p.suffix.lower() == '.py':
        t = textos.get(p, '')
        fila['lineas'] = t.count('\n') + 1
        mods = {(a or b).split('.')[0] for a, b in PAT_IMPORT.findall(t)}
        fila['usa'] = ' '.join(sorted(m for m in mods if m in nombres_py and m != p.stem))
        fila['usado_por'] = ' '.join(sorted(q.stem for q, tq in textos.items()
                                            if q != p and (re.search(r'\b' + re.escape(p.stem) + r'\b', tq))))
        n_sec = len(PAT_SECRETO.findall(t)) + len(PAT_TELEGRAM.findall(t))
        fila['secretos'] = str(n_sec) if n_sec else ''
        fila['doo_prime'] = 'si' if PAT_DOO.search(t) else ''
    filas.append(fila)

salida_csv = BASE / 'inventario.csv'
with open(salida_csv, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(filas[0].keys()) if filas else ['ruta'])
    w.writeheader(); w.writerows(filas)

# ================================================================
# RESUMEN EN PANTALLA
# ================================================================
print('=' * 100)
print('INVENTARIO DE ' + str(BASE) + '   ' + HOY.strftime('%d/%m/%Y %H:%M'))
print('=' * 100)
tam = sum(p.stat().st_size for p in archivos) / 1024 / 1024
print('Archivos: ' + str(len(archivos)) + '  |  scripts Python: ' + str(len(scripts)) + '  |  tamano total: ' + str(round(tam, 1)) + ' MB')
por_tipo = {}
for f in filas: por_tipo[f['tipo']] = por_tipo.get(f['tipo'], 0) + 1
print('Por tipo: ' + ', '.join(k + ' ' + str(v) for k, v in sorted(por_tipo.items(), key=lambda x: -x[1])))
carpetas = sorted({str(Path(f['ruta']).parent) for f in filas})
print('Carpetas: ' + ', '.join(carpetas))

print('\n' + '-' * 100)
print('SCRIPTS PYTHON (del mas reciente al mas antiguo)')
print('-' * 100)
print('MODIFICADO  DIAS  LINEAS  GIT  TAREA  SECRETOS  DOO   SCRIPT                                   USADO POR')
for f in sorted([f for f in filas if f['tipo'] == '.py'], key=lambda x: x['dias']):
    print(f['modificado'] + str(f['dias']).rjust(6) + str(f['lineas']).rjust(8) + '  ' + f['en_git'].ljust(4) +
          (f['tarea_programada'] or '-').ljust(7) + (f['secretos'] or '-').ljust(10) + (f['doo_prime'] or '-').ljust(6) +
          f['ruta'].ljust(41) + f['usado_por'][:40])

print('\n' + '-' * 100)
print('TAREAS PROGRAMADAS QUE EJECUTAN PYTHON O ALGO DE DIVERSIFICA')
print('-' * 100)
if tareas:
    for t in tareas:
        print('  ' + t['tarea'])
        print('      ejecuta: ' + t['ejecuta'])
        print('      estado: ' + t['estado'] + ' | ultima: ' + t['ultima'] + ' | proxima: ' + t['proxima'])
else:
    print('  Ninguna encontrada (o no se pudo leer el Programador de tareas)')

print('\n' + '-' * 100)
print('ALERTAS')
print('-' * 100)
sec = [f['ruta'] for f in filas if f['secretos']]
doo = [f['ruta'] for f in filas if f['doo_prime']]
fuera_git = [f['ruta'] for f in filas if f['tipo'] == '.py' and f['en_git'] == 'no']
grandes = [f['ruta'] + ' (' + str(f['kb']) + ' KB)' for f in filas if f['kb'] > 5000]
print('  Scripts con claves o tokens escritos dentro: ' + str(len(sec)))
for r in sec: print('      ' + r)
print('  Scripts que mencionan Doo Prime: ' + str(len(doo)))
for r in doo: print('      ' + r)
print('  Scripts fuera de Git: ' + (str(len(fuera_git)) if git_ok else 'no se pudo leer Git'))
for r in fuera_git[:40]: print('      ' + r)
print('  Archivos de mas de 5 MB (no deberian ir al repositorio): ' + str(len(grandes)))
for r in grandes: print('      ' + r)
if git_ok:
    pend = ejecutar(['git', '-C', str(BASE), 'status', '--short'])
    print('  Cambios sin guardar en Git: ' + str(len([l for l in pend.splitlines() if l.strip()])))
remoto = ejecutar(['git', '-C', str(BASE), 'remote', '-v'])
print('  Repositorio remoto: ' + (remoto.splitlines()[0] if remoto else 'ninguno'))

print('\nDetalle completo en: ' + str(salida_csv))
print('Nada se ha movido ni borrado.')