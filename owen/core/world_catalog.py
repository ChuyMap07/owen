"""Buscador mundial: qué fuentes hay de un tema en una zona y si dos se pueden cruzar (puro, sin QGIS ni red).

El catálogo (`resources/catalogo_mundial.json`) describe fuentes; no lleva datos. Cada una dice qué mide, de qué fechas,
con qué detalle, su licencia y si pide cuenta. `source` = la baja `download_world_data`; `phrase` = Owen ya la baja con
otra herramienta y se pide así en el chat; sin ninguna de las dos sólo se da su página.
"""
import json
import re
import time
from pathlib import Path

from .i18n import tr
from .text import normalize

FILE = Path(__file__).resolve().parents[1] / "resources" / "catalogo_mundial.json"
LAST = {"ids": [], "zone": "", "at": 0}        # última búsqueda, para «descarga la 2» y «compara la 1 y la 3»

# tema → (nombre, palabras es/en/pt/fr sin acentos)
TOPICS = {
    "poblacion": ("población", r"poblacion|habitantes|gente|personas|demograf\w*|population|people|inhabitants|populacao|"
                               r"pessoas|habitants"),
    "bosque": ("bosque", r"bosques?|arbolado|arboles|deforestacion|forestal\w*|forests?|trees?|deforestation|florestas?|"
                         r"arvores|desmatamento|forets?|arbres"),
    "cobertura": ("cobertura del suelo", r"coberturas?(?: del? suelo)?|usos? del? suelo|vegetacion|mancha urbana|land ?cover|"
                                        r"land ?use|vegetation|uso do solo|vegetacao|occupation du sol"),
    "agua": ("agua", r"agua|rios?|lagos?|lagunas?|presas?|cuencas?|hidrolog\w*|hidrograf\w*|water|rivers?|lakes?|"
                     r"watersheds?|bacias?|eau|rivieres?|lacs?"),
    "relieve": ("relieve", r"relieve|elevacion(?:es)?|altitud|altura del terreno|mde|dem|batimetria|curvas de nivel|"
                           r"elevation|terrain|relief|bathymetry|altimetria"),
    "clima": ("clima", r"clima\w*|lluvias?|precipitacion(?:es)?|temperaturas?|viento|radiacion solar|climate|weather|"
                       r"rain(?:fall)?|temperature|precipitation|chuvas?|pluie|vent"),
    "calles": ("calles", r"calles?|vialidades|carreteras?|caminos?|streets?|roads?|ruas?|estradas?|rues?|routes?"),
    "edificios": ("edificios", r"edificios?|edificaciones|construcciones|casas|buildings?|footprints?|predios|batiments?"),
    "lugares": ("lugares y negocios", r"lugares|negocios|comercios|tiendas|escuelas|hospitales|farmacias|servicios|equipamiento|"
                                      r"places|business(?:es)?|shops|schools|hospitals|negocios|lojas|escolas|commerces|lieux"),
    "limites": ("límites administrativos", r"limites|municipios|estados|provincias|departamentos|colonias|division(?:es)? "
                                           r"(?:politica|administrativa)s?|boundar(?:y|ies)|provinces|limites|communes"),
    "imagenes": ("imágenes de satélite", r"imagen(?:es)?|satelites?|satelitales?|satellite|imagery|images?|imagens"),
    "luz": ("luz nocturna", r"luz|luces|luz nocturna|night ?lights?|nighttime|luzes|luz noturna|lumieres?"),
    "geologia": ("geología", r"geolog\w*|rocas|fallas|yacimientos|mineral\w*|rocks|faults|geologie"),
    "suelos": ("suelos", r"suelos|edafolog\w*|soils?|solos|sols"),
    "sismos": ("sismos", r"sismos?|sismicidad|temblores|terremotos?|earthquakes?|seism\w*|sismos"),
    "riesgos": ("riesgos", r"riesgos?|peligros?|desastres?|inundaciones|ciclones|huracanes|hazards?|floods?|disasters?|"
                           r"riscos?|risques?"),
    "incendios": ("incendios", r"incendios?|fuegos?|focos de calor|fires?|wildfires?|queimadas?|incendies?|feux"),
    "biodiversidad": ("biodiversidad", r"biodiversidad|especies|fauna|flora|aves|areas (?:naturales )?protegidas|species|birds|"
                                       r"biodiversity|protected areas|biodiversidade|especes|aires protegees"),
}
KINDS = {"censo": "conteo oficial", "registro": "registro", "estimacion": "estimación", "clasificacion": "clasificación de imágenes",
         "imagen": "imagen", "modelo": "modelo", "mapa": "mapa", "observacion": "observaciones"}
ACCESS = {"libre": "sin cuenta", "cuenta": "pide cuenta gratuita", "clave": "pide clave gratuita"}
ADVICE = {
    "poblacion": "Para una cifra oficial usa el censo. Para saber cuánta gente hay dentro de una zona cualquiera usa una cuadrícula.",
    "cobertura": "Para medir cambios usa la misma fuente en los dos años.",
    "bosque": "Para saber cuándo se perdió arbolado usa el cambio forestal. Para saber qué hay hoy usa la cobertura por año.",
    "agua": "Para dibujar ríos usa un mapa. Para saber qué tan seguido hay agua usa el agua superficial.",
    "relieve": "Para pendientes y cuencas usa el modelo con los cuadros más pequeños que cubra tu zona.",
    "clima": "Para un sitio usa una estación cercana. Para un mapa continuo usa una cuadrícula.",
    "edificios": "Para tu zona compara el trazo con una imagen antes de contar edificios.",
    "limites": "Usa los límites de la misma institución que publicó tus datos, para que las claves coincidan.",
    "luz": "Compara siempre el mismo mes de cada año.",
}
_CATALOG = []


def catalog():
    if not _CATALOG:
        _CATALOG.extend(json.loads(FILE.read_text(encoding="utf-8")))
    return _CATALOG


def entry(key):
    return next((e for e in catalog() if e["id"] == key or e.get("source") == key), None)


def topics_in(text):
    """Temas que nombra el texto, en el orden en que aparecen («suelo» suelto no es un tema)."""
    n = normalize(text)
    hits = []
    for key, (_name, rx) in TOPICS.items():
        m = re.search(r"\b(?:%s)\b" % rx, n)
        if m:
            hits.append((m.start(), -len(m.group(0)), key))
    out = [k for _a, _b, k in sorted(hits)]
    if "cobertura" in out and "suelos" in out and not re.search(r"\bsuelos\b", n):
        out.remove("suelos")
    return out


def period(e):
    a, b = e["start"], e["end"]
    if a and b:
        return str(a) if a == b else "%d–%d" % (a, b)
    return tr("desde %d") % a if a else tr("fecha variable")


def find(topic, iso=None, year=None):
    """Fuentes de un tema que cubren el país `iso` (None = no se sabe), las más útiles primero.

    → [(fuente, cubre_el_año)]. Sin país se quedan las mundiales y las de México, donde vive casi todo lo que baja Owen.
    """
    rows = []
    for pos, e in enumerate(catalog()):
        if topic not in e["topics"] or (e["cover"] and iso not in e["cover"]):
            continue
        fits = not year or ((e["start"] or 0) <= year <= (e["end"] or 9999))
        score = (6 if fits else 0) + (3 if e["access"] == "libre" else 0) + (3 if "source" in e else 2 if "phrase" in e else 0)
        score += (2 if e["cover"] else 0) + (2 if e["topics"][0] == topic else 0)
        rows.append((-score, pos, e, fits))
    return [(e, fits) for _s, _p, e, fits in sorted(rows, key=lambda r: r[:2])]


def line(i, e, fits=True):
    text = "%d. **%s**: %s. %s, %s, %s, %s." % (
        i, tr(e["name"]), tr(e["what"]), tr(KINDS[e["kind"]]).capitalize(), period(e), tr(e["detail"]), tr(ACCESS[e["access"]]))
    if not fits:
        text += " " + tr("No cubre el año que pediste.")
    return text


def listing(topic, zone, rows, limit=6):
    """Respuesta del chat: la lista numerada, un consejo y cómo seguir. Deja la búsqueda en LAST."""
    LAST.update(ids=[e["id"] for e, _f in rows[:limit]], zone=zone or "", at=time.monotonic())
    name = tr(TOPICS[topic][0])
    out = [(tr("Fuentes de %s para %s:") % (name, zone)) if zone else tr("Fuentes de %s:") % name]
    out += [line(i, e, fits) for i, (e, fits) in enumerate(rows[:limit], 1)]
    if len(rows) > limit:
        out.append(tr("Hay %d más en Fuentes de datos › Buscador mundial.") % (len(rows) - limit))
    out.append("")
    if topic in ADVICE:
        out.append(tr(ADVICE[topic]))
    ready = [i for i, (e, _f) in enumerate(rows[:limit], 1) if e.get("source")]
    if ready:
        out.append(tr("Para bajar una escribe, por ejemplo, «descarga la %d».") % ready[0])
    if len(rows) > 1:
        out.append(tr("Para ver si dos se pueden cruzar escribe «compara la 1 y la 2»."))
    return "\n".join(out)


def warnings(a, b):
    """Lo que hay que saber antes de cruzar dos fuentes → [texto]. Vacío = no se ve ningún problema."""
    out = []
    kinds = {a["kind"], b["kind"]}
    if "censo" in kinds and "estimacion" in kinds:
        out.append(tr("Una es un conteo oficial y la otra una estimación: no las sumes ni las restes para medir crecimiento."))
    elif a["kind"] != b["kind"] and kinds & {"clasificacion", "estimacion", "modelo"}:
        out.append(tr("Miden de forma distinta (%s y %s): una diferencia entre ellas puede venir del método y no del lugar.")
                   % (tr(KINDS[a["kind"]]), tr(KINDS[b["kind"]])))
    elif a["kind"] == b["kind"] == "clasificacion" and a["id"] != b["id"]:
        out.append(tr("Son clasificaciones distintas, con clases que no coinciden: no sirven juntas para medir cambios."))
    if a["start"] and b["start"]:
        gap = max(a["start"], b["start"]) - min(a["end"] or 9999, b["end"] or 9999)
        if gap > 0:
            out.append(tr("Sus fechas no coinciden: hay al menos %d años entre una y otra.") % gap)
        elif a["start"] != b["start"] or a["end"] != b["end"]:
            lo, hi = max(a["start"], b["start"]), min(a["end"] or 9999, b["end"] or 9999)
            out.append((tr("Las dos cubren %d.") % lo) if lo == hi else (tr("Las dos existen desde %d. Usa el mismo año en ambas.") % lo)
                       if hi == 9999 else tr("Las dos cubren de %d a %d. Usa el mismo año en ambas.") % (lo, hi))
    if a["res"] and b["res"] and max(a["res"], b["res"]) >= 3 * min(a["res"], b["res"]):
        fine, coarse = (a, b) if a["res"] < b["res"] else (b, a)
        out.append(tr("«%s» es mucho más detallada que «%s»: pasa la primera al tamaño de la segunda, no al revés.")
                   % (tr(fine["name"]), tr(coarse["name"])))
    shared = [e for e in (a, b) if "ODbL" in e["license"]]
    if shared:
        out.append(tr("ODbL: si publicas una base de datos hecha con «%s», tiene que llevar la misma licencia. Un mapa impreso sólo "
                      "necesita el crédito.") % tr(shared[0]["name"]))
    limited = [e for e in (a, b) if "no comercial" in e["license"]]
    if limited:
        out.append(tr("«%s» no permite uso comercial.") % tr(limited[0]["name"]))
    return out


def comparison(rows):
    """Comparación de 2 a 4 fuentes: primero los avisos de cada pareja y luego la ficha de cada una."""
    out = ["**%s**" % tr("Antes de cruzarlas")]
    seen = []
    for i, a in enumerate(rows):
        for b in rows[i + 1:]:
            seen += [w for w in warnings(a, b) if w not in seen]
    out += ["- " + w for w in seen] or [tr("No veo problemas de fecha, detalle ni licencia.")]
    for e in rows:
        out += ["", "**%s**" % tr(e["name"]), "- " + tr("Mide: %s.") % tr(e["what"]),
                "- " + tr("Fechas: %s. Detalle: %s.") % (period(e), tr(e["detail"])),
                "- " + tr("Licencia: %s. Acceso: %s.") % (tr(e["license"]), tr(ACCESS[e["access"]])),
                "- " + tr("Cuidado: %s") % tr(e["note"])]
    return "\n".join(out)


def pick(value):
    """«2», «la 2» o parte del nombre → fuente del catálogo (los números son de la última búsqueda)."""
    text = normalize(str(value)).strip()
    m = re.fullmatch(r"(?:la |el |numero |opcion )*(\d{1,2})", text)
    if m:
        i = int(m[1])
        return entry(LAST["ids"][i - 1]) if 1 <= i <= len(LAST["ids"]) else None
    if entry(text.replace(" ", "_")):
        return entry(text.replace(" ", "_"))
    words = [w for w in re.findall(r"\w+", text) if len(w) > 2]
    hits = [e for e in catalog() if words and all(w in normalize(e["name"] + " " + e["id"]) for w in words)]
    return hits[0] if hits else None
