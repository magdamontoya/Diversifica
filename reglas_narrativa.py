# -*- coding: utf-8 -*-
"""
reglas_narrativa.py
Clasificador de titulares de petroleo por efecto sobre el precio.

Basado en:
  - Kaplan et al. (2024) "Unifying Economic and Language Models for
    Enhanced Sentiment Analysis of the Oil Market" (CrudeBERT)
  - Ren et al. (2021) "Does news tone help forecast oil?" Economic Modelling

PRINCIPIO: no se clasifica por tono emocional, se clasifica por efecto
sobre la OFERTA y la DEMANDA.

    Menos oferta, misma demanda  -> escasez  -> precio SUBE
    Mas oferta,  misma demanda   -> excedente-> precio BAJA
    Mas demanda, misma oferta    -> escasez  -> precio SUBE
    Menos demanda,misma oferta   -> excedente-> precio BAJA

Un titular se clasifica cruzando DOS dimensiones:
    1. el TEMA  (de que habla)
    2. la DIRECCION (sube, baja, se mantiene)
El signo final sale de la tabla EFECTO.
"""

import re
import unicodedata

# ---------------------------------------------------------------------------
# DIMENSION 1 - TEMAS
# Cada tema es una lista de patrones. Se busca en minusculas, sin acentos.
# ---------------------------------------------------------------------------

TEMAS = {

    # --- OFERTA FISICA -----------------------------------------------------
    "produccion": [
        "oil output", "crude output", "oil production", "crude production",
        "produccion de crudo", "produccion de petroleo", "bpd", "b/d",
        "barrels per day", "barriles diarios", "pumping", "wellhead",
    ],
    "exportaciones": [
        "oil export", "crude export", "exportaciones de crudo", "cargoes",
        "shipments", "cargamentos", "loadings", "export plan",
    ],
    "importaciones": [
        "oil import", "crude import", "importaciones de crudo",
        "refinery runs", "refinery intake", "crude intake",
    ],
    "inventarios": [
        "inventories", "stockpiles", "crude stocks", "inventarios",
        "existencias", "api data", "eia report", "cushing",
        "crude build", "crude draw", "commercial stocks",
    ],

    # --- LIBERACION DE RESERVAS --------------------------------------------
    # Caso aparte: los inventarios BAJAN pero el crudo SALE al mercado.
    # Es lo contrario de un inventario que cae por consumo. Siempre bajista.
    "liberacion_reservas": [
        "strategic reserve", "reserva estrategica", "spr release",
        "releases barrels", "release of barrels", "reserve release",
        "libera barriles", "liberacion de reservas", "emergency stocks",
        "from reserves", "de las reservas", "tap reserves", "taps reserves",
        "iea release", "coordinated release",
    ],

    # --- DEMANDA -----------------------------------------------------------
    "demanda": [
        "oil demand", "crude demand", "demanda de crudo", "consumption",
        "consumo", "fuel demand", "jet fuel", "gasoline demand",
        "driving season", "mobility",
    ],

    # --- INTERRUPCIONES (todo esto quita barriles del mercado) --------------
    "interrupcion": [
        "explosion", "blast", "fire at", "refinery fire", "incendio",
        "accident", "accidente", "casualties", "injured", "killed",
        "outage", "shutdown", "halted", "suspended", "force majeure",
        "spill", "vertido", "leak", "fuga", "rupture",
        "pipeline damage", "pipeline halt", "oleoducto",
        "attack", "ataque", "attacks", "strike on", "strikes russian",
        "strikes oil", "struck", "shelling", "drone", "missile", "misil",
        "sabotage", "seizure", "seized", "hijack", "incautacion",
        "naval mine", "mina naval", "struck a mine", "mined", "minas",
        "insurance premium", "war risk premium", "prima de guerra",
        "hurricane", "huracan", "storm shuts", "evacuated",
        "strike action", "huelga", "walkout",
    ],

    # --- NUEVA CAPACIDAD (todo esto anade barriles futuros) -----------------
    "nueva_capacidad": [
        "discovery", "discovers", "descubrimiento", "finds oil", "oil find",
        "new field", "nuevo yacimiento", "drilling", "perforacion",
        "rig count", "rigs", "startup", "comes online", "first oil",
        "expansion", "capacity increase", "new refinery",
    ],

    # --- OPEP / POLITICA DE PRODUCCION -------------------------------------
    "opep": [
        "opec", "opep", "opec+", "quota", "cuota", "output cut",
        "production cut", "recorte de produccion", "output hike",
        "spare capacity", "compliance", "aramco", "saudi output",
    ],

    # --- GEOPOLITICA / SANCIONES -------------------------------------------
    "geopolitica": [
        "sanction", "sancion", "embargo", "blockade", "bloqueo",
        "price cap", "tope al precio", "hormuz", "ormuz", "strait",
        "estrecho", "war", "guerra", "conflict", "conflicto",
        "ceasefire", "alto el fuego", "tregua", "truce",
        "peace", "paz", "talks", "negociaciones", "deal", "acuerdo",
        "nuclear", "enrichment", "enriquecimiento",
    ],

    # --- MACRO -------------------------------------------------------------
    "macro": [
        "recession", "recesion", "gdp", "pib", "rate cut", "rate hike",
        "tipos de interes", "inflation", "inflacion", "dollar index",
        "stimulus", "estimulo", "pmi", "manufacturing",
    ],
}

# ---------------------------------------------------------------------------
# DIMENSION 2 - DIRECCION
# ---------------------------------------------------------------------------

SUBE = [
    "rise", "rises", "rose", "rising", "up", "jump", "jumps", "jumped",
    "surge", "surges", "surged", "climb", "climbs", "climbed", "soar",
    "soars", "gain", "gains", "gained", "increase", "increases",
    "increased", "higher", "boost", "boosts", "boosted", "record high",
    "grow", "grows", "growth", "expand", "expands", "hike", "raises",
    "sube", "suben", "subio", "aumenta", "aumento", "crece", "repunta",
    "__NUM_POS__", "beats expectations", "more than expected",
]

BAJA = [
    "fall", "falls", "fell", "falling", "down", "drop", "drops", "dropped",
    "slump", "slumps", "slumped", "decline", "declines", "declined",
    "decrease", "decreases", "decreased", "lower", "plunge", "plunges",
    "plunged", "slide", "slides", "cut", "cuts", "reduce", "reduces",
    "reduced", "shrink", "shrinks", "weaken", "weakens", "tumble",
    "baja", "bajan", "cae", "caen", "cayo", "recorta", "recorte",
    "desciende", "disminuye", "__NUM_NEG__", "misses", "less than expected",
]

PLANO = [
    "flat", "steady", "unchanged", "stable", "unaffected", "holds",
    "maintain", "maintains", "sin cambios", "estable", "se mantiene",
    "plano", "inalterado", "no change",
]

# ---------------------------------------------------------------------------
# TABLA DE EFECTO
# (tema, direccion) -> signo sobre el precio
#   +1 alcista   -1 bajista   0 neutro
#
# Esta es la tabla que invierte la intuicion. Leela despacio.
# ---------------------------------------------------------------------------

EFECTO = {
    # Mas produccion = mas oferta = precio baja
    ("produccion",      "sube"): -1,
    ("produccion",      "baja"): +1,

    # Mas exportaciones = mas crudo llega al mercado = precio baja
    ("exportaciones",   "sube"): -1,
    ("exportaciones",   "baja"): +1,

    # Mas importaciones = alguien esta comprando = precio sube
    ("importaciones",   "sube"): +1,
    ("importaciones",   "baja"): -1,

    # Mas inventarios = excedente = precio baja
    ("inventarios",     "sube"): -1,
    ("inventarios",     "baja"): +1,

    # Demanda: directo
    ("demanda",         "sube"): +1,
    ("demanda",         "baja"): -1,

    # Interrupcion: el hecho de que ocurra ya es alcista,
    # la direccion apenas importa
    ("interrupcion",    "sube"): +1,
    ("interrupcion",    "baja"): +1,
    ("interrupcion",   "plano"): +1,
    ("interrupcion",    "nada"): +1,

    # Nueva capacidad: oferta futura = bajista
    ("nueva_capacidad", "sube"): -1,
    ("nueva_capacidad", "baja"): +1,
    ("nueva_capacidad", "nada"): -1,

    # OPEP: recorte de produccion = alcista
    ("opep",            "sube"): -1,
    ("opep",            "baja"): +1,

    # Macro: crecimiento = mas demanda = alcista
    ("macro",           "sube"): +1,
    ("macro",           "baja"): -1,

    # Liberacion de reservas: siempre bajista, haya cifra o no
    ("liberacion_reservas", "sube"):  -1,
    ("liberacion_reservas", "baja"):  -1,
    ("liberacion_reservas", "plano"): -1,
    ("liberacion_reservas", "nada"):  -1,
    ("liberacion_reservas", "mixta"): -1,
}

# ---------------------------------------------------------------------------
# GEOPOLITICA - caso aparte
# Aqui la direccion no sirve: lo que importa es si la tension sube o baja.
# Se resuelve con frases completas, no con palabras sueltas.
# ---------------------------------------------------------------------------

GEO_ALCISTA = [
    "rejects", "rejected", "rechaza", "rechazo",
    "unacceptable", "inaceptable", "inadequate", "inadecuada",
    "talks collapse", "talks fail", "talks stall", "breakdown",
    "ruptura de las negociaciones", "sin acuerdo",
    "escalate", "escalation", "escalada", "intensify", "intensifies",
    "new sanctions", "nuevas sanciones", "tighten sanctions",
    "closure", "closes strait", "cierre del estrecho", "blockade",
    "violates", "violated", "breach", "viola", "rompe la tregua",
    "threatens", "threat", "amenaza", "warns of",
    "prepares strikes", "military operation", "operacion militar",
    "seizes tanker", "attacks vessel", "ataca buque",
]

GEO_BAJISTA = [
    "ceasefire agreed", "ceasefire holds", "alto el fuego acordado",
    "truce", "tregua", "peace deal", "acuerdo de paz",
    "agreement reached", "acuerdo alcanzado", "deal signed",
    "talks progress", "avanzan las negociaciones", "breakthrough",
    "facilitate dialogue", "facilitar el dialogo", "offers to mediate",
    "mediate", "mediation", "mediacion", "deeply concerned about",
    "calls for restraint", "llama a la contencion", "back to the table",
    "resume", "resumes", "reopen", "reopens", "reanuda", "reapertura",
    "sanctions lifted", "sanctions eased", "levanta sanciones",
    "de-escalate", "de-escalation", "desescalada",
    "war nearly over", "guerra casi terminada", "withdrawal", "retirada",
    "flows restored", "flujos restablecidos", "exports resume",
]

# ---------------------------------------------------------------------------
# NORMALIZACION Y CLASIFICACION
# ---------------------------------------------------------------------------

def _limpiar(texto):
    """Minusculas y sin acentos, para que 'produccion' case con 'producción'."""
    t = texto.lower()
    t = unicodedata.normalize("NFD", t)
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return t


def _contiene(texto, patrones):
    """True si alguno de los patrones aparece en el texto.

    Los marcadores __NUM_POS__ y __NUM_NEG__ buscan cifras con signo.
    Van separados a proposito: si ambos usaran la misma expresion,
    un titular con '-16.0%' activaria a la vez subida y bajada y
    quedaria clasificado como contradictorio.
    """
    for p in patrones:
        if p == "__NUM_POS__":
            if re.search(r"\+\s?\d", texto):
                return True
        elif p == "__NUM_NEG__":
            if re.search(r"(?<![\w])-\s?\d", texto):
                return True
        elif p in texto:
            return True
    return False


# El orden decide quien gana cuando un titular toca varios temas.
# demanda va ANTES que produccion porque 'b/d' aparece en los dos y
# 'oil demand growth 1 M B/D' es demanda, no produccion.
ORDEN_TEMAS = ["interrupcion", "liberacion_reservas", "geopolitica", "opep",
               "inventarios", "nueva_capacidad", "demanda",
               "exportaciones", "importaciones", "produccion", "macro"]


def _detectar_tema(texto):
    """Devuelve el primer tema que case, por ORDEN_TEMAS."""
    for tema in ORDEN_TEMAS:
        if _contiene(texto, TEMAS[tema]):
            return tema
    # Una frase geopolitica reconocible basta como tema, aunque no
    # aparezca ninguna de las palabras clave de geopolitica.
    if _contiene(texto, GEO_ALCISTA) or _contiene(texto, GEO_BAJISTA):
        return "geopolitica"
    return None


def _detectar_direccion(texto):
    if _contiene(texto, PLANO):
        return "plano"
    sube = _contiene(texto, SUBE)
    baja = _contiene(texto, BAJA)
    if sube and not baja:
        return "sube"
    if baja and not sube:
        return "baja"
    if sube and baja:
        return "mixta"
    return "nada"


def clasificar(titular):
    """
    Clasifica un titular.

    Devuelve un diccionario:
        tema      - de que habla
        direccion - sube / baja / plano / mixta / nada
        signo     - +1 alcista, -1 bajista, 0 neutro
        motivo    - por que, para poder auditarlo despues
    """
    t = _limpiar(titular)
    tema = _detectar_tema(t)

    if tema is None:
        return {"tema": None, "direccion": None, "signo": 0,
                "motivo": "sin tema reconocido"}

    # La geopolitica se resuelve por frase, no por direccion
    if tema == "geopolitica":
        if _contiene(t, GEO_ALCISTA):
            return {"tema": tema, "direccion": "tension_sube", "signo": +1,
                    "motivo": "tension geopolitica al alza"}
        if _contiene(t, GEO_BAJISTA):
            return {"tema": tema, "direccion": "tension_baja", "signo": -1,
                    "motivo": "tension geopolitica a la baja"}
        return {"tema": tema, "direccion": "nada", "signo": 0,
                "motivo": "geopolitica sin direccion clara"}

    direccion = _detectar_direccion(t)

    # Estos dos temas llevan el signo dentro del propio hecho: que ocurran
    # ya dice hacia donde empuja el precio, con cifra o sin ella.
    SIGNO_PROPIO = ("interrupcion", "liberacion_reservas")

    if direccion == "plano" and tema not in SIGNO_PROPIO:
        return {"tema": tema, "direccion": "plano", "signo": 0,
                "motivo": "sin cambio en la disponibilidad"}

    if direccion == "mixta" and tema not in SIGNO_PROPIO:
        return {"tema": tema, "direccion": "mixta", "signo": 0,
                "motivo": "senales contradictorias en el mismo titular"}

    signo = EFECTO.get((tema, direccion), 0)
    return {"tema": tema, "direccion": direccion, "signo": signo,
            "motivo": "%s %s" % (tema, direccion)}


# ---------------------------------------------------------------------------
# AUTOCOMPROBACION
# Casos del paper de CrudeBERT donde el sentimiento generico se equivoca,
# mas los titulares reales de esta semana.
# ---------------------------------------------------------------------------

CASOS = [
    ("Major Explosion, Fire at Oil Refinery in Southeast Philadelphia", +1),
    ("CASUALTIES FEARED AT OIL ACCIDENT NEAR IRANS BORDER",             +1),
    ("Apache announces large petroleum discovery in Philadelphia",      -1),
    ("Turkey finds oil near Syria, Iraq border",                        -1),
    ("China February Crude Imports -16.0% On Year",                     -1),
    ("China's crude oil imports up 78.30% in February 2019",            +1),
    ("Iran's Feb Oil Exports +20.9% On Mo at 1.56M B/D",                -1),
    ("Kazakhstan to Cut Oil Output by 20,000 Bpd",                      +1),
    ("Russia Energy Agency: Sees Oil Output Flat In 2005",               0),
    ("EIA Chief expects Global Oil Demand Growth 1 M B/D",              +1),
    # Esta semana, Brent
    ("Iran rejects US proposal as inadequate",                          +1),
    ("Trump says war nearly over",                                      -1),
    ("Ukraine strikes Russian oil facilities in Krasnodar",             +1),
    ("G7 releases 100 million barrels from reserves",                   -1),
    ("API crude inventories fall 2.09 million barrels",                 +1),
    # Anadidos el 12 oct tras verlos fallar en titulares reales
    ("Third oil supertanker struck a naval mine in Strait of Hormuz",   +1),
    ("Iran offers to facilitate dialogue between Saudi and Houthis",    -1),
    ("Renewed Houthi attacks raise risk of Brent above $120",           +1),
]


if __name__ == "__main__":
    aciertos = 0
    print()
    print("%-62s %4s %4s" % ("TITULAR", "ESP", "OBT"))
    print("-" * 74)
    for titular, esperado in CASOS:
        r = clasificar(titular)
        ok = (r["signo"] == esperado)
        aciertos += ok
        print("%-62s %4d %4d %s  [%s]" % (
            titular[:62], esperado, r["signo"],
            "ok" if ok else "XX", r["motivo"]))
    print("-" * 74)
    print("%d de %d correctos" % (aciertos, len(CASOS)))
    print()
