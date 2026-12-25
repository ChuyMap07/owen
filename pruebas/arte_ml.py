"""Mapas como los de John Nelson dichos en el chat: estilos dibujados, lugar resaltado, papel, globo y polos, barras por año.
Sin QGIS: python3 pruebas/arte_ml.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ["OWEN_STRICT_RULES"] = "1"
from owen.core import map_style as S
from owen.core.text import normalize
from owen.providers.rules import parse_intent
from owen.providers.priority import translate
from owen.core.understand import fix_words

ok = bad = 0


def check(name, got, want=True):
    global ok, bad
    if got == want:
        ok += 1
    else:
        bad += 1
        print("MAL", name, "\n   salió:   ", got, "\n   esperaba:", want)


CTX = ("Capas:\n- estados [id=a] vector/Polygon, campos: NOMGEO:String, POBTOT:Integer\n- ríos [id=b] vector/LineString, campos: "
       "nombre:String\n- sismos [id=c] vector/Point, campos: magnitud:Double, fecha:DateTime\n- MDE_Jalisco [id=d] raster, 1 banda\n")
LAY = CTX + "Layouts:\n- layout 'Mapa de estados': 1 página(s), 279.4 x 215.9 mm, 0 guías\n"

NEW = [
    ("haz un mapa como los de John Nelson", {"style": "john nelson"}),
    ("hazme un mapa al estilo de Jhon Nelson de los ríos", {"style": "john nelson", "layer": "ríos"}),
    ("haz un mapa en acuarela de los estados", {"style": "acuarela", "layer": "estados"}),
    ("mapa de los estados estilo acuarela", {"style": "acuarela", "layer": "estados"}),
    ("haz un mapa de los estados con bloques de lego", {"style": "bloques", "layer": "estados"}),
    ("quiero un mapa tipo Tierra Media de esta zona", {"style": "fantasia"}),
    ("haz un mapa de fantasía titulado «Las tierras del norte»", {"style": "fantasia", "title": "Las tierras del norte"}),
    ("crea un mapa a plumilla de los ríos", {"style": "plumilla", "layer": "ríos"}),
    ("haz un mapa dibujado a mano de los estados", {"style": "boceto", "layer": "estados"}),
    ("haz un mapa a lápiz de los ríos", {"style": "boceto", "layer": "ríos"}),
    ("haz un mapa de perfiles apilados tipo Joy Division", {"style": "crestas"}),
    ("haz un mapa con curvas iluminadas de Tanaka", {"style": "iluminado"}),
    ("haz un mapa hecho de puras palabras con los estados", {"style": "tipografico", "layer": "estados"}),
    ("quiero un mapa tipográfico de los ríos", {"style": "tipografico", "layer": "ríos"}),
    ("haz un mapa estilo cartel de parque nacional", {"style": "cartel"}),
    ("haz un mapa del relieve submarino", {"style": "marino"}),
    ("haz un mapa con relieve dramático", {"style": "dramatico"}),
    ("haz un mapa dramático con relieve oblicuo", {"style": "dramatico", "oblique": True}),
    ("haz un mapa de los estados con papel doblado", {"texture": "doblado", "layer": "estados"}),
    ("haz un mapa antiguo de los estados en papel arrugado", {"style": "atlas", "texture": "arrugado", "layer": "estados"}),
    ("haz un mapa de los sismos desde el polo sur con barras por año",
     {"view": "polo sur", "timeline": "sí", "layer": "sismos"}),
    ("haz un mapa brillante de los sismos en un globo con tamaño según magnitud",
     {"style": "brillo", "view": "globo", "size_by": "magnitud", "layer": "sismos"}),
    ("haz un mapa de los estados donde Jalisco flote y lo demás en gris",
     {"focus": "Jalisco", "focus_effect": "gris", "layer": "estados"}),
    ("haz un mapa de los estados resaltando Nuevo León con el resto borroso",
     {"focus": "Nuevo León", "focus_effect": "desenfoque", "layer": "estados"}),
    ("haz un mapa de los estados donde Colima se vea hundido", {"focus": "Colima", "focus_effect": "hundido", "layer": "estados"}),
    ("make a watercolor map of the estados", {"style": "acuarela", "layer": "estados"}),
    ("make a map like John Nelson", {"style": "john nelson"}),
    ("create a Middle Earth map", {"style": "fantasia"}),
    ("make a hand-drawn map on folded paper", {"style": "boceto", "texture": "doblado"}),
    ("make a map of sismos from the south pole with a timeline", {"view": "polo sur", "timeline": "sí", "layer": "sismos"}),
    ("faça um mapa em aquarela", {"style": "acuarela"}),
    ("faça um mapa estilo Terra Média", {"style": "fantasia"}),
    ("fais une carte à l'aquarelle", {"style": "acuarela"}),
    ("fais une carte style Terre du Milieu", {"style": "fantasia"}),
    # con las simbologías de Simbología avanzada (2.80.0)
    ("haz un mapa de los estados en punto de cruz", {"symbols": "cruz:estados", "layer": "estados"}),
    ("haz un mapa de los estados como grabado en madera", {"symbols": "madera:estados", "style": "atlas", "layer": "estados"}),
    ("haz un mapa de los estados con la orilla despegada", {"focus_effect": "despegado", "layer": "estados"}),
    ("haz un mapa donde Jalisco tenga la orilla despegada", {"focus": "Jalisco", "focus_effect": "despegado"}),
    ("haz un mapa de los sismos con esferas de vidrio", {"symbols": "orbe:sismos", "layer": "sismos"}),
    ("make a cross stitch map of estados", {"symbols": "cruz:estados", "layer": "estados"}),
    ("faça um mapa de estados em ponto cruz", {"symbols": "cruz:estados", "layer": "estados"}),
    ("fais une carte de estados en point de croix", {"symbols": "cruz:estados", "layer": "estados"}),
]
EDIT = [
    ("pon los estados en punto de cruz en el mapa", {"symbols": "cruz:estados"}),
    ("quita el punto de cruz del layout", {"symbols": "no"}),
    ("ponle estilo acuarela al layout", {"style": "acuarela"}),
    ("pasa el layout a estilo tierra media", {"style": "fantasia"}),
    ("ahora hazlo como los de John Nelson", {"style": "john nelson"}),
    ("que Jalisco flote en el mapa", {"focus": "Jalisco", "focus_effect": "elevado"}),
    ("resalta Jalisco en el mapa y pon lo demás en gris", {"focus": "Jalisco", "focus_effect": "gris"}),
    ("desenfoca lo demás en el mapa", {"focus_effect": "desenfoque"}),
    ("ponle textura de papel doblado al layout", {"texture": "doblado"}),
    ("quita la textura del layout", {"texture": "no"}),
    ("agrega barras por año al layout", {"timeline": "sí"}),
    ("quita las barras por año del layout", {"timeline": "no"}),
    ("pon el mapa del layout en un globo", {"view": "globo"}),
    ("resalta Jalisco en el mapa", {"focus": "Jalisco"}),
]
# Hablan de otra cosa aunque lleven palabras parecidas
OTHER = ["aplica punto de cruz a los estados", "resalta los ríos", "dibuja a mano un polígono en el mapa", "crea un buffer de 500 m a los ríos",
         "haz un croquis de localización de los estados", "extrae las crestas del MDE", "corta los ríos con los estados",
         "¿qué es un mapa en acuarela?", "haz una gráfica de barras por año de los sismos", "calcula el sombreado del MDE_Jalisco",
         "cambia el tamaño de la letra del título", "haz un perfil topográfico del MDE_Jalisco", "agrega el campo globo a los estados"]


def args_of(text, context, tool):
    kind, data = parse_intent(text, context) or (None, {})
    steps = data.get("steps") if kind == "plan" else None
    out = steps[0]["args"] if steps and len(steps) == 1 and steps[0]["tool"] == tool else None
    if out and normalize(out.get("title") or "") in ("estados", "rios", "sismos"):
        out.pop("title")                    # el nombre de la capa como título está bien
    return out


for text, want in NEW:
    fixed = fix_words(text, ["estados", "ríos", "sismos", "MDE_Jalisco"])
    fixed = fixed[0] if isinstance(fixed, tuple) else fixed
    got = args_of(text, CTX, "design_map")
    if got is None:
        es = translate(text, CTX)
        got = args_of(es, CTX, "design_map") if es else None
    check(text, got, want)
    again = args_of(fixed, CTX, "design_map")
    if args_of(text, CTX, "design_map"):
        check("corrector: %s → %s" % (text, fixed), again, want)
for text, want in EDIT:
    got = args_of(text, LAY, "edit_layout_page")
    if got:
        got.pop("layout", None)
    check(text, got, want)
for text in OTHER:
    for context in (CTX, LAY):
        kind, data = parse_intent(text, context) or (None, {})
        steps = data.get("steps", []) if isinstance(data, dict) else []
        check("otra cosa: " + text, [s["args"] for s in steps if s["tool"] in ("design_map", "edit_layout_page")], [])

for text in ("haz un mapa de los estados en papel doblado", "haz un mapa de los ríos en un globo", "haz un mapa de los estados en acuarela"):
    check("sin capas tampoco baja datos: " + text, bool(args_of(text, "", "design_map")))
for style in S.STYLES:                  # ida y vuelta: lo que se escribe en español se entiende igual
    from owen.providers.layout_rules import spanish_design
    a = {"style": style, "texture": "doblado", "focus": "Nuevo León", "focus_effect": "elevado", "timeline": "fecha", "size_by": "magnitud"}
    check("ida y vuelta " + style, args_of(spanish_design(a), CTX, "design_map"), a)
for key, values in (("view", S.VIEWS), ("texture", S.TEXTURES), ("focus_effect", S.EFFECTS)):
    for v in values:
        if v == "resaltar":
            continue
        a = {"style": "atlas", key: v, **({"focus": "Colima"} if key == "focus_effect" else {})}
        check("ida y vuelta %s %s" % (key, v), args_of(spanish_design(a), CTX, "design_map"), a)
check("John Nelson según los datos", (S.nelson_style({"point"}, False), S.nelson_style({"polygon"}, False), S.nelson_style(set(), True)),
      ("brillo", "acuarela", "dramatico"))
print("%d / %d" % (ok, ok + bad))
sys.exit(1 if bad else 0)
