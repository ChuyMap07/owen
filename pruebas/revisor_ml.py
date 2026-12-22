# Revisor cartográfico (A1) y modo clase (A3), sin QGIS: cuentas de color y daltonismo, nombres de leyenda,
# fuentes, guía a mano y reglas en es/en/pt/fr por el camino completo del chat (traducción + reglas).
# Correr desde la raíz:  python3 pruebas/revisor_ml.py
import sys; import os as _o; _d=_o.path.dirname(_o.path.abspath(__file__)); sys.path[:0]=[_d, _o.path.dirname(_d)]
from bateria import CTX
from owen.core import map_review as R, teach, understand
from owen.providers.rules import parse_intent
from owen.providers.translate_rules import to_spanish

ok = fail = 0


def check(name, cond, detail=""):
    global ok, fail
    ok += bool(cond); fail += not cond
    print("OK" if cond else "XX", name, ("| " + str(detail)) if detail and not cond else "")


# ------------------------------------------------------------------ color
check("ΔE2000: blanco vs casi blanco < 1", R.delta_e("#ffffff", "#fefefe") < 1)
check("ΔE2000: rojo vs verde muy distintos", R.delta_e("#ff0000", "#00ff00") > 50)
# pares de referencia de Sharma, Wu y Dalal (2005), en L*a*b* no hay entrada directa: se prueba la simetría
check("ΔE2000 simétrica", abs(R.delta_e("#336699", "#996633") - R.delta_e("#996633", "#336699")) < 1e-9)
p = R.palette_problems([("Bosque", "#d62728"), ("Pastizal", "#2ca02c")])
check("rojo/verde: bien a simple vista, se confunden con deuteranopía", p["normal"] is None and "deutan" in p["cvd"], p)
p = R.palette_problems([(c, c) for c in R.OKABE_ITO[:7]])
check("Okabe-Ito: sin problemas ni con daltonismo", p["normal"] is None and not p["cvd"], p)
p = R.palette_problems([("a", "#a6cee3"), ("b", "#a9d0e5")])
check("dos azules casi iguales: problema a simple vista", p["normal"] is not None)
check("rampa arcoíris: no monótona", not R.ramp_problems(["#ff0000", "#ffff00", "#00ff00", "#00ffff", "#0000ff"])
      ["monotonic"])
check("rampa YlGnBu: monótona", R.ramp_problems(["#ffffcc", "#a1dab4", "#41b6c4", "#2c7fb8", "#253494"])["monotonic"])
check("rampa con dos clases iguales", R.ramp_problems(["#ffffcc", "#ffffcd", "#41b6c4", "#253494"])["close"]
      is not None)
check("simulación deuteranopía: el blanco sigue blanco", R.simulate("#ffffff", "deutan") == (255, 255, 255))

# ------------------------------------------------------------------ textos
for name, want in [("curva_nivel50_l", True), ("CVE_MUN", True), ("municipios.shp", True), ("Buffered", True),
                   ("output_3", True), ("usoSuelo", True), ("Curvas de nivel", False), ("NDVI", False),
                   ("Municipios de Jalisco", False), ("F14B24", False), ("Ríos", False), ("MDE", False)]:
    check("¿nombre de campo/archivo? %s → %s" % (name, want), R.looks_like_field(name) == want)
check("nombre bonito INEGI", R.pretty_name("curva_nivel50_l") == "Curvas de nivel", R.pretty_name("curva_nivel50_l"))
check("nombre bonito genérico", R.pretty_name("uso_suelo_2020.shp") == "Uso suelo 2020", R.pretty_name("uso_suelo_2020.shp"))
check("decimales de más", R.too_many_decimals(["12.345678 - 45.12"]) and not R.too_many_decimals(["12 - 45", "1.5 - 2"]))
check("etiquetas en código", R.coded_labels(["1", "2", "3"]) and not R.coded_labels(["Bosque", "Selva"]))
check("texto de escala", R.has_scale_text("Escala 1:50 000") and R.has_scale_text("1 : 250,000") and
      not R.has_scale_text("Simbología"))
check("texto de fuente es/en/pt/fr", all(R.is_source_text(t) for t in ("Fuente: INEGI", "Source: IGN", "Fonte: IBGE",
                                                                      "Sources : IGN", "Elaboró: Chuy")))
check("texto de relleno", R.is_placeholder("Lorem ipsum") and R.is_placeholder("Título") and
      not R.is_placeholder("Ríos de Jalisco"))
check("título: layout con nombre", R.title_for("Ríos de Jalisco", []) == "Ríos de Jalisco")
check("título: layout genérico → capa", R.title_for("Layout 1", ["curva_nivel50_l"]) == "Mapa de Curvas de nivel")
check("etiquetas encimadas", R.overlapping_pairs([(0, 0, 2, 2), (1, 1, 3, 3), (5, 5, 6, 6)]) == 1)
check("etiquetas sin encimar", R.overlapping_pairs([(0, 0, 1, 1), (2, 2, 3, 3)]) == 0)

# ------------------------------------------------------------------ fuentes
lay = [{"name": "Curvas de nivel F14B24", "source": "D:/Descargas/F14B24/curva_nivel50_l.shp", "provider": "ogr"},
       {"name": "Contactos G14-C67", "source": "D:/Descargas/SGM_Cartas/G14-C67/unidades.gpkg|layername=u",
        "provider": "ogr"},
       {"name": "OpenStreetMap", "source": "type=xyz&url=https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        "provider": "wms"},
       {"name": "Estaciones", "source": "D:/Descargas/SMN_Estaciones/catalogo.gpkg", "provider": "ogr"},
       {"name": "ríos", "source": "D:/Descargas/IGN_Peru/24-k/24-k.gpkg|layername=rios_l", "provider": "ogr"}]
src = R.source_text(lay, "D:/Descargas")
check("fuente: INEGI con la clave", "INEGI, carta topográfica 1:50 000 F14B24" in src, src)
check("fuente: SGM con la clave", "carta geológico-minera G14-C67" in src, src)
check("fuente: OSM, SMN y Perú", "OpenStreetMap" in src and "SMN-CONAGUA" in src and "Perú" in src, src)
check("fuente desconocida: pide completarla", "elaboración propia" in R.source_text([{"name": "x", "source": "C:/x.shp"}]))

# ------------------------------------------------------------------ informe
iss = [R.issue("titulo", "Falta el título.", "Añadir elemento › Añadir etiqueta.", auto=True),
       R.issue("escala", "Le faltaba la escala: agregué una barra de escala en km.", fixed=True, auto=True)]
txt = R.report(iss, "Mapa 1", fixing=False, checked=["norte"])
check("informe: lista numerada y sugerencia de corregir", "1. " in txt and "corrige mi mapa" in txt, txt)
txt = R.report(iss, "Mapa 1", fixing=True)
check("informe al corregir: dice cuántas", "corregí 1" in txt and "Corregido:" in txt, txt)
check("informe sin problemas", "no encontré problemas" in R.report([], "Mapa 1"))

# ------------------------------------------------------------------ modo clase
steps = [{"tool": "list_layers", "args": {}}, {"tool": "buffer_layer", "args": {"layer": "r1", "distance": 500}},
         {"tool": "set_categorized_style", "args": {"layer": "m1", "field": "TIPO"}},
         {"tool": "download_inegi_charts", "args": {"codes": ["F14B24"]}}, {"tool": "rara", "args": {}}]
names = {"r1": "Ríos", "m1": "Municipios"}.get
e = teach.explain(steps[1], names)
check("explica el buffer con distancia y capa", "500 m" in e and "«Ríos»" in e and "Hice" in e, e)
check("las consultas no se explican", teach.explain(steps[0]) is None)
check("herramienta desconocida: explicación genérica", teach.explain(steps[4], title="Algo raro") == "Hice: Algo raro.")
g = teach.manual(steps, names, ["Listar", "Buffer", "Categorizado", "Cartas", "Rara"])
check("guía a mano: menús de QGIS", "Vectorial › Herramientas de geoproceso › Buffer" in g and "Categorizado" in g, g)
check("guía a mano: lo propio de Owen lo dice", "no hay un menú de QGIS" in g, g)
check("guía a mano: 4 pasos (sin la consulta)", g.count("**Paso ") == 4, g)
teach.remember([{"tool": "buffer_layer", "args": {"layer": "r1", "distance": 1}},
                {"tool": "explain_last_steps", "args": {}}], ["Buffer", "Explicar"])
check("recuerda el último turno sin sus propias explicaciones", [s["tool"] for s in teach.LAST["steps"]] ==
      ["buffer_layer"])
teach.remember([{"tool": "explain_last_steps", "args": {}}], ["Explicar"])
check("«¿cómo lo hago?» no borra lo anterior", [s["tool"] for s in teach.LAST["steps"]] == ["buffer_layer"])
missing = [t for t, (why, how) in teach.TEACH.items() if "{" in why and any(
    k not in ("layer", "mask", "overlay", "points", "polygons", "join", "other_layer", "dem", "raster", "layers",
              "distance", "unit", "crs", "field", "by", "field_or_none", "azimuth", "altitude", "interval", "color",
              "name", "expression", "units", "format", "opacity", "algorithm", "codes", "text",
              # laboratorio (2.42.0): argumentos de sus herramientas
              "min_scale", "max_scale", "scales", "parent", "child", "parent_field", "child_field", "fields",
              "size_field", "geometry", "lat_field", "radius", "pixel_size", "weight_field", "breaks", "row_field",
              "column_field", "stat",
              "path")
    for k in __import__("re").findall(r"\{(\w+)\}", why + " ".join(how)))]
check("plantillas del modo clase con campos conocidos", not missing, missing)

# ------------------------------------------------------------------ reglas (camino completo)
CASES = [
    ("es", "revisa mi mapa", "review_map", {}),
    ("es", "revisa el layout", "review_map", {}),
    ("es", "¿qué le falta a mi mapa?", "review_map", {}),
    ("es", "¿está bien mi mapa?", "review_map", {}),
    ("es", "haz una revisión cartográfica", "review_map", {}),
    ("es", "¿mi mapa sirve para daltónicos?", "review_map", {}),
    ("es", "corrige mi mapa", "fix_map", {}),
    ("es", "arregla el mapa", "fix_map", {}),
    ("es", "agrega al layout lo que le falta", "fix_map", {"scope": "layout"}),
    ("es", "corrige los colores para daltónicos", "fix_map", {"scope": "colores"}),
    ("en", "review my map", "review_map", {}),
    ("en", "what is missing in my map?", "review_map", {}),
    ("en", "is my map colorblind friendly?", "review_map", {}),
    ("en", "fix my map", "fix_map", {}),
    ("en", "add what is missing to my layout", "fix_map", {"scope": "layout"}),
    ("pt", "revise o meu mapa", "review_map", {}),
    ("pt", "o que falta no meu mapa?", "review_map", {}),
    ("pt", "corrija meu mapa", "fix_map", {}),
    ("fr", "vérifie ma carte", "review_map", {}),
    ("fr", "qu'est-ce qui manque à ma carte ?", "review_map", {}),
    ("fr", "corrige ma carte", "fix_map", {}),
    ("es", "activa el modo clase", "set_class_mode", {"enabled": True}),
    ("es", "modo clase", "set_class_mode", {"enabled": True}),
    ("es", "desactiva el modo clase", "set_class_mode", {"enabled": False}),
    ("en", "turn on class mode", "set_class_mode", {"enabled": True}),
    ("en", "turn off class mode", "set_class_mode", {"enabled": False}),
    ("pt", "ative o modo aula", "set_class_mode", {"enabled": True}),
    ("fr", "active le mode classe", "set_class_mode", {"enabled": True}),
    ("fr", "désactive le mode classe", "set_class_mode", {"enabled": False}),
    ("es", "¿cómo lo hago a mano?", "explain_last_steps", {}),
    ("es", "explícame lo que hiciste", "explain_last_steps", {}),
    ("es", "¿qué hiciste?", "explain_last_steps", {}),
    ("en", "how do I do it by hand?", "explain_last_steps", {}),
    ("en", "explain what you did", "explain_last_steps", {}),
    ("pt", "explique o que você fez", "explain_last_steps", {}),
    ("fr", "explique-moi ce que tu as fait", "explain_last_steps", {}),
    # lo que no es del revisor ni del modo clase
    ("es", "revisa el proyecto", "analyze_project", None),
    ("es", "¿por qué el mapa está tan lento?", "analyze_project", None),
    ("es", "agrega un mapa al layout", "!review", None),
    ("es", "pinta la capa de rojo", "!review", None),
    ("es", "revisa la calidad de los datos de municipios", "!review", None),
    ("fr", "télécharge la carte G14C67", "download_inegi_charts", None),
    ("es", "haz un mapa de calor de escuelas", "!review", None),
]

for lang, text, want, args in CASES:
    sp = (understand.clean_keep(text, understand.context_names(CTX)) or text) if lang == "es" \
        else to_spanish(text, lang, CTX)
    intent, g = parse_intent(sp or "", CTX)
    steps = (g or {}).get("steps") if isinstance(g, dict) else None
    tool = steps[0]["tool"] if steps else None
    if want.startswith("!"):
        check("%s: %s → no revisor/clase" % (lang, text),
              tool not in ("review_map", "fix_map", "set_class_mode", "explain_last_steps"), "%s | %s" % (tool, sp))
        continue
    if want == "analyze_project" or want == "download_inegi_charts":
        check("%s: %s → %s" % (lang, text, want), tool == want, "%s | %s" % (tool, sp))
        continue
    check("%s: %s → %s %s" % (lang, text, want, args or ""),
          tool == want and all(steps[0]["args"].get(k) == v for k, v in (args or {}).items()),
          "%s %s | %s" % (tool, steps[0]["args"] if steps else "", sp))

print("%d / %d" % (ok, ok + fail))
sys.exit(1 if fail else 0)
