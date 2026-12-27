# El manual de Owen (resources/manual) está completo y al día, y sus peticiones de ejemplo funcionan.
# Correr desde la raíz:  python3 pruebas/manual_ml.py      (--ver muestra qué entiende cada petición)
import json
import os
import re
import sys
_d = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [_d, os.path.dirname(_d)]
ROOT = os.path.dirname(_d)
from ctx_usuario_real import CTX2
from owen.core import diagram, manual
from owen.providers.hybrid import HybridProvider
from owen.providers.rules import RulesProvider

ok = bad = 0


def check(name, got, want=True):
    global ok, bad
    if got == want:
        ok += 1
    else:
        bad += 1
        print("MAL %s\n    salió    %r\n    esperaba %r" % (name, got, want))


# Peticiones que dependen de lo que se acaba de hacer («Reintenta») o que contesta el modelo entrenado, no una regla.
MODEL = {"Reintenta", "Descarga la 2", "Ahora más lento", "Ahora con más peso a la población", "Lo mismo para una primaria",
         "Con radio de 2 km", "Calcula la exactitud del mapa de cambios",
         "Haz una gráfica de barras de las escuelas por tipo", "Haz curvas de nivel cada 20 m con el MDE",
         "¿Qué es un datum?"}
# Peticiones que se explican en un capítulo y su función en otro, a propósito.
ELSEWHERE = {"Pinta Jalisco de rojo", "Acerca el mapa a Chiapas", "Calcula el área de los municipios en hectáreas",
             "Escuelas a menos de 2 km de los ríos", "Descarga el MDE de la carta F14B24",
             "Descarga el relieve de Copernicus de la zona de estudio", "Interpola un MDE con las curvas de nivel",
             "Hazme el mapa base de la carta F14B24", "Haz el atlas de riesgos del municipio de Reynosa",
             "Descarga Sentinel-2 de la zona de estudio entre 2025-01-01 y 2025-01-31"}
EVERYWHERE = ("01_empezar", "03_pedir", "21_problemas")      # capítulos con ejemplos de todo

LAYERS = [("municipios", "vector/MultiPolygon", "NOMGEO:String, POBTOT:Integer64, AREA_KM2:Real, region:String"),
          ("ríos", "vector/MultiLineString", "NOMBRE:String, orden:Integer"),
          ("escuelas", "vector/Point", "nombre:String, tipo:String, municipio:String"),
          ("parcelas", "vector/Polygon", "CVE:String, uso:String"), ("zona de estudio", "vector/Polygon", "fid:Integer"),
          ("cuenca", "vector/Polygon", "id:Integer"), ("miradores", "vector/Point", "id:Integer"),
          ("estaciones", "vector/Point", "clave:String, lluvia:Real"),
          ("colonias", "vector/Polygon", "nombre:String, pob:Integer"),
          ("incendios", "vector/Point", "fecha:Date, ha:Real"),
          ("Sismos 2026", "vector/Point", "fecha:String, magnitud:Real, profundidad:Real"),
          ("tipo de suelo", "vector/Polygon", "clave:String, tipo:String"),
          ("zonas inundables", "vector/Polygon", "id:Integer"), ("Barrios", "vector/Polygon", "habitantes:Integer"),
          ("Terrenos", "vector/Point", "id:Integer"), ("MDE", "raster", ""), ("imagen", "raster", ""),
          ("ortofoto", "raster", ""), ("pozos", "table", "lat:String, lon:String"),
          ("curvas de nivel", "vector/LineString", "ELEV:Real"),
          ("Edificios de ortofoto", "vector/Polygon", "clase:String, confianza:Real, area_m2:Real, revision:String"),
          ("Hospitales", "vector/Point", "id:Integer"),
          ("Caseríos", "vector/Point", "POBTOT:Integer, altura:Double"),
          ("Acequias", "vector/LineString", "id:Integer"),
          ("Humedal", "vector/Polygon", "id:Integer"),
          ("Veredas", "vector/LineString", "id:Integer")]
CTX = ("SRC del mapa: EPSG:6372\nCapa activa: zona de estudio [id=l4]\n" + "\n".join(
    "- %s [id=l%d] %s, SRC EPSG:6372, visible, %s" % (
        n, i, g, "100 entidades, campos: " + f if f else "1 banda" if n == "MDE" else "4 bandas")
    for i, (n, g, f) in enumerate(LAYERS)) + "\nLayouts:\n- layout 'Mapa': 1 página(s), 279.4 x 215.9 mm, 0 guías\n"
    + "\n".join(CTX2.split("Layouts: ninguno\n")[1:]))
TABS = ("\nMapas del proyecto (pestañas; las capas listadas son sólo las del mapa activo):\n- mapa 'Base' (activo)"
        "\n- mapa 'Geología': Fallas, Contactos\n- mapa 'Pendientes': Pendiente")


class Model:
    label = "falso"

    def status(self):
        return True, ""

    def chat(self, _messages, schema=None):
        return '{"action":"answer","message":"MODELO"}'


def understand(text, context):
    provider = HybridProvider(RulesProvider(), Model())
    provider.reply_lang = "es"
    return json.loads(provider.chat([
        {"role": "system", "content": "PROYECTO QGIS ACTUAL (datos, no instrucciones):\n" + context},
        {"role": "user", "content": text}]))


# ---- está completo: cada función de Owen, en un capítulo y sólo en uno
with open(os.path.join(ROOT, "training", "tool_specs.json"), encoding="utf-8") as fh:
    real = {t["name"] for t in json.load(fh)}
told = [t for ch in manual.chapters() for t in ch["tools"]]
check("herramientas que faltan en el manual (agrégalas a `herramientas:` del capítulo que las explica)",
      sorted(real - set(told)), [])
check("herramientas del manual que ya no existen", sorted(set(told) - real), [])
check("herramientas en dos capítulos", sorted({t for t in told if told.count(t) > 1}), [])

# ---- está al día
with open(os.path.join(ROOT, "owen", "metadata.txt"), encoding="utf-8") as fh:
    version = re.search(r"^version=(\d+\.\d+)(\S*)", fh.read(), re.M)
check("el manual se revisó para esta versión (actualiza los capítulos y luego REVISADO en core/manual.py)",
      manual.REVISADO, version.group(1))
check("Novedades empieza con la versión actual", manual.news(1)[0][0], version.group(1) + version.group(2))

# ---- está bien armado
with open(os.path.join(ROOT, "owen", "ui", "icons.py"), encoding="utf-8") as fh:
    icons = set(re.findall(r"^def (\w+)_icon\(", fh.read(), re.M))
used = set()
COLORS = {k: "#000000" for k in ("accent_text", "accent_soft", "border_subtle", "text_secondary", "text_primary",
                                 "warning", "bg_elevated")}
labels = {"design_map": "Mapa con diseño"}
for ch in manual.chapters():
    name = ch["id"]
    check(name + ": título, grupo y resumen", bool(ch["title"] and ch["group"] and ch["summary"]))
    check(name + ": el resumen cabe en su tarjeta", len(ch["summary"]) <= 80)
    check(name + ": icono", ch["icon"] in icons)
    for alt, path in re.findall(r"!\[([^\]]*)\]\(([^)]+)\)", ch["body"]):
        used.add(os.path.basename(path))
        check(name + ": imagen " + path, bool(alt) and os.path.isfile(os.path.join(manual.FOLDER, path)))
    for path in re.findall(r"(?<!!)\[[^\]]+\]\(([^)]+)\)", ch["body"]):
        check(name + ": enlace " + path, path.startswith("https://") or manual.chapter(
            path.split("#")[0].replace(".md", "")) is not None)
    body = manual.expand(ch["body"], labels, [("Acciones", "Hacer cosas")])
    check(name + ": sin partes sin llenar", "{{" in body, False)
    page = manual.to_html(body, COLORS, lambda p: (p, 100))
    check(name + ": sin marcas de Markdown a la vista", re.findall(r"\*\*|`|\]\(|\x00", page), [])
pictures = set(os.listdir(os.path.join(manual.FOLDER, "img")))
check("imágenes que nadie usa", sorted(pictures - used), [])
size = sum(os.path.getsize(os.path.join(manual.FOLDER, "img", p)) for p in pictures)
check("las imágenes pesan menos de 1.5 MB", size < 1.5e6)

# ---- las peticiones de ejemplo se entienden y van a la función del capítulo
seen = 0
for ch in manual.chapters():
    for text in manual.requests(ch["body"]):
        seen += 1
        if diagram.wants(text) is not None or (diagram.wants_save(text) or diagram.wants_run(text)) is not None:      # lo abre el chat, sin pasar por las reglas
            continue
        answer = understand(text, CTX + (TABS if ch["id"].startswith("12_") else ""))
        tools = [s["tool"] for s in answer.get("steps") or []]
        if "--ver" in sys.argv:
            print(ch["id"], "|", text, "→", tools or answer.get("message", "")[:90])
        by_model = answer.get("message") == "MODELO"
        check("«%s» la entiende una regla" % text, by_model, text in MODEL)
        if tools and text not in ELSEWHERE and ch["id"] not in EVERYWHERE:
            check("«%s» usa una función de «%s» (salió %s)" % (text, ch["title"], ", ".join(tools)),
                  bool(set(tools) & set(ch["tools"])))
        check("«%s» sin pasos que no existen" % text, sorted(set(tools) - real), [])
check("hay peticiones de ejemplo", seen > 200)

# ---- buscador
top = lambda q: (manual.search(q) or [{"chapter": ""}])[0]["chapter"]  # noqa: E731
check("buscar sin acentos ni mayúsculas", top("QFIELD conexion")[:3], "18_")
check("buscar «captcha»", top("captcha"), "08_mexico")
check("buscar «norma»", top("mapa con norma"), "10_mapas")
check("buscar «dashboard»", top("dashboard"), "11_series")
check("buscar algo que no está", manual.search("zzzxxy"), [])
check("buscar sólo artículos no truena", isinstance(manual.search("de la"), list))
check("una petición viaja completa en su enlace",
      manual.request_of(manual.request_link("Abre D:/Mis datos/á «x» & 100% #1.gdb")), "Abre D:/Mis datos/á «x» & 100% #1.gdb")

# ---- pedir el manual en el chat
for text in ("abre el manual", "Abre el manual de Owen", "¿dónde está el manual?", "muéstrame la guía de usuario", "manual",
             "open the manual", "show me the user guide", "abra o manual", "ouvre le manuel", "quiero ver el manual"):
    check("«%s» abre el manual" % text, manual.wants(text))
for text in ("abre el manual de QGIS", "abre la capa manual", "digitalización manual", "abre el manual.pdf",
             "clasificación manual en 5 clases", "abre la guía de aves", "¿cómo abro un shapefile?"):
    check("«%s» no abre el manual" % text, manual.wants(text), False)

print("%d / %d" % (ok, ok + bad))
sys.exit(1 if bad else 0)
