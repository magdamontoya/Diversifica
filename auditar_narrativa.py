# -*- coding: utf-8 -*-
"""
auditar_narrativa.py
Pasa el clasificador por titulares REALES de las fuentes RSS y saca
una tabla para revisarla a mano.

Esto no mide si predice el precio. Mide algo anterior y mas basico:
si el clasificador entiende lo que lee.

Uso:
    python C:\\diversifica\\auditar_narrativa.py

Deja el resultado en auditoria_narrativa.csv, con una columna vacia
'correcto' para que la rellenes tu con 1 o 0.
Solo biblioteca estandar: no hace falta instalar nada.
"""

import csv
import re
import ssl
import sys
import urllib.request
from datetime import datetime
from xml.etree import ElementTree

from reglas_narrativa import clasificar

# ---------------------------------------------------------------------------
# FUENTES
# Cambia esta lista por las diez que ya lee tu pestana de Noticias.
# ---------------------------------------------------------------------------

FUENTES = [
    ("OilPrice",    "https://oilprice.com/rss/main"),
    ("Reuters",     "https://news.google.com/rss/search?q=crude+oil+when:2d&hl=en-US&gl=US&ceid=US:en"),
    ("Brent",       "https://news.google.com/rss/search?q=brent+crude+when:2d&hl=en-US&gl=US&ceid=US:en"),
    ("OPEP",        "https://news.google.com/rss/search?q=OPEC+oil+when:2d&hl=en-US&gl=US&ceid=US:en"),
    ("Ormuz",       "https://news.google.com/rss/search?q=Strait+of+Hormuz+when:2d&hl=en-US&gl=US&ceid=US:en"),
]

TIEMPO_ESPERA = 20


def _descargar(url):
    contexto = ssl.create_default_context()
    contexto.check_hostname = False
    contexto.verify_mode = ssl.CERT_NONE
    peticion = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 (auditoria narrativa)"})
    with urllib.request.urlopen(peticion, timeout=TIEMPO_ESPERA,
                                context=contexto) as r:
        return r.read()


def _titulares(xml_bytes):
    """Saca los titulares de un RSS. Tolerante con formatos raros."""
    salida = []
    try:
        raiz = ElementTree.fromstring(xml_bytes)
    except ElementTree.ParseError:
        return salida
    for item in raiz.iter():
        if item.tag.endswith("item") or item.tag.endswith("entry"):
            titulo, fecha = None, ""
            for hijo in item:
                etiqueta = hijo.tag.split("}")[-1]
                if etiqueta == "title" and hijo.text:
                    titulo = re.sub(r"\s+", " ", hijo.text).strip()
                elif etiqueta in ("pubDate", "published", "updated") and hijo.text:
                    fecha = hijo.text.strip()
            if titulo:
                salida.append((titulo, fecha))
    return salida


def main():
    filas = []
    print()
    for nombre, url in FUENTES:
        try:
            crudo = _descargar(url)
        except Exception as e:
            print("  %-10s FALLO: %s" % (nombre, e))
            continue
        titulares = _titulares(crudo)
        print("  %-10s %d titulares" % (nombre, len(titulares)))
        for titulo, fecha in titulares:
            r = clasificar(titulo)
            filas.append({
                "fuente": nombre,
                "fecha": fecha,
                "titular": titulo,
                "tema": r["tema"] or "",
                "direccion": r["direccion"] or "",
                "signo": r["signo"],
                "motivo": r["motivo"],
                "correcto": "",
            })

    if not filas:
        print("\n  No se descargo ningun titular. Revisa la conexion.\n")
        return 1

    # --- resumen en pantalla ------------------------------------------------
    total = len(filas)
    sin_tema = sum(1 for f in filas if not f["tema"])
    alcistas = sum(1 for f in filas if f["signo"] == 1)
    bajistas = sum(1 for f in filas if f["signo"] == -1)
    neutros = total - alcistas - bajistas

    print()
    print("=" * 78)
    print("  %d titulares   |   %d alcistas   %d bajistas   %d neutros"
          % (total, alcistas, bajistas, neutros))
    print("  sin tema reconocido: %d  (%.0f %%)"
          % (sin_tema, 100.0 * sin_tema / total))
    print("=" * 78)
    print()

    # --- lo clasificado, para ojearlo --------------------------------------
    print("  LO QUE SI HA CLASIFICADO")
    print("  " + "-" * 74)
    for f in filas:
        if f["signo"] != 0:
            marca = "ALZA " if f["signo"] == 1 else "BAJA "
            print("  %s %-52s [%s]" % (marca, f["titular"][:52], f["motivo"]))

    # --- lo que se le escapa: aqui estan las palabras que faltan ------------
    print()
    print("  LO QUE NO HA SABIDO LEER  <-- de aqui salen las palabras nuevas")
    print("  " + "-" * 74)
    mostrados = 0
    for f in filas:
        if not f["tema"]:
            print("        %s" % f["titular"][:70])
            mostrados += 1
            if mostrados >= 25:
                print("        ... y %d mas en el csv"
                      % (sin_tema - mostrados))
                break

    # --- csv ---------------------------------------------------------------
    nombre_csv = "auditoria_narrativa_%s.csv" % datetime.now().strftime("%Y%m%d_%H%M")
    with open(nombre_csv, "w", newline="", encoding="utf-8-sig") as fh:
        campos = ["fuente", "fecha", "titular", "tema", "direccion",
                  "signo", "motivo", "correcto"]
        escritor = csv.DictWriter(fh, fieldnames=campos)
        escritor.writeheader()
        escritor.writerows(filas)

    print()
    print("  Guardado en %s" % nombre_csv)
    print()
    print("  QUE HACER AHORA:")
    print("  1. Abrelo en Excel.")
    print("  2. Mira solo las filas con signo distinto de 0.")
    print("  3. Pon 1 en 'correcto' si el signo te parece bien, 0 si no.")
    print("  4. Cuenta. Por debajo del 80 por ciento las reglas no valen aun.")
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
