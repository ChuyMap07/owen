"""`gold_targets`: la roca que más se parece a la de los sitios con oro ya conocidos, sólo con la carta geológica 1:50 000 del SGM.

Es una opción aparte de `mineral_targets`: no usa satélite, así que también sirve donde las plantas tapan la roca. El modelo y sus límites están en
`core/gold_sites.py`. Todo queda en `<descargas>/Prospeccion/<zona>_oro` con un LEEME."""

import csv
import json
import os
import shutil
from datetime import datetime

from qgis.core import QgsRasterLayer, QgsVectorLayer

from ..core import alteration
from ..core import gold_sites as gold
from ..core import prospecting as pros
from ..core.i18n import tr
from . import background, rkit
from .registry import RISK_EDIT, Param, ToolError

MARGIN = 5000                  # metros alrededor de la zona: lo que hay justo afuera también cuenta
MIN_ZONE_HA = 25.0             # el resultado está promediado en cuadros de 900 m: más detalle sería inventado
GAP = 500.0
MIN_ROCK = 0.03


def _units(layers, epsg, box):
    """([WKB], [clase de roca], [número de unidad]) de las cartas."""
    from .prospecting_tools import _read, _text
    shapes, kinds, numbers, names = [], [], [], {}
    for layer in layers:
        for wkb, f in _read(layer, epsg, box, MARGIN):
            key = _text(f, "clave", "unidad", "code")
            desc = _text(f, "descripcion", "litologia", "roca", "nombre", "description", "lithology", "name")
            shapes.append(wkb)
            kinds.append(gold.kind(key, desc))
            numbers.append(names.setdefault(key or desc, len(names) + 1))
    return shapes, kinds, numbers


def _altered(layers, epsg, box):
    """([WKB de las zonas de alteración], cuántas cartas se vectorizaron antes de que se leyeran). `layers`: las `unidades` de cada carta."""
    from .prospecting_tools import _read
    shapes, old = [], 0
    for layer in layers:
        lyr = QgsVectorLayer(layer.source().split("|")[0] + "|layername=alteracion", "alteracion", "ogr")
        if lyr.isValid():
            shapes += [wkb for wkb, _f in _read(lyr, epsg, box, MARGIN)]
        else:
            old += 1
    return shapes, old


def _search(zone, shapes, geology, count, folder, step, altered=None):
    """El cálculo, en otro hilo. `altered`: zonas de alteración, sólo si se pidió usarlas."""
    import numpy as np
    from osgeo import gdal
    from .change_tools import _inside_mask, _tif
    from .prospecting_tools import _burn, _distance, _grid, _zones
    _name, bbox, epsg, geojson, _size = zone
    mask = os.path.join(folder, "zona.geojson")
    with open(mask, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {}, "geometry": json.loads(geojson)}]}, fh)
    grid = _grid(bbox, epsg, gold.CELL)
    box, width, height = grid
    pad = int(MARGIN / gold.CELL)
    wide = ((box[0] - MARGIN, box[1] - MARGIN, box[2] + MARGIN, box[3] + MARGIN), width + 2 * pad, height + 2 * pad)
    core = np.s_[pad:pad + height, pad:pad + width]
    step(tr("Leo las rocas y las fallas de la carta…"), 0.2)
    wkbs, kinds, numbers = shapes
    index = _burn(wkbs, wide, epsg, values=range(1, len(wkbs) + 1)).ReadAsArray()
    rock = np.array([0] + kinds, "uint8")[index]
    unit = np.array([0] + numbers, "int32")[index]
    touch = gold.contacts(unit, rock)
    step(tr("Mido la distancia a intrusivos, contactos y fallas…"), 0.4)
    bodies = [w for w, k in zip(wkbs, kinds) if k == gold.INTRUSIVE]
    to_body, to_fault = _distance(bodies, wide, epsg), _distance(geology["fallas"], wide, epsg)
    parts = {k: v[core] for k, v in gold.features(rock, touch, to_body, to_fault).items()}
    inside = _inside_mask(grid, epsg, mask)
    mapped = (rock[core] > gold.NOTHING) & inside
    ok = gold.visible(rock)[core] & inside
    if not mapped.any():
        raise pros.ProspectError("Las cartas geológicas que tienes no cubren esta zona. Pide «descarga la carta geológica» con la clave 1:50 000 y repite.")
    if ok[inside].mean() < MIN_ROCK:
        raise pros.ProspectError("En esta zona la carta casi sólo marca relleno (aluvión y conglomerados). Este cálculo se basa en la roca, así que aquí no "
                                 "puede ordenar nada.")
    raw = gold.score(parts)
    to_altered = _distance(altered, wide, epsg)[core] if altered else None
    if altered:
        parts["alteracion"] = alteration.nearness(to_altered)
        raw = raw + alteration.term(parts["alteracion"])
    if to_body is None and to_fault is None and not touch.any() and not altered:
        raise pros.ProspectError("La carta de esta zona no tiene intrusivos, fallas ni contactos entre rocas. Sin eso no hay nada que comparar.")
    step(tr("Ordeno la zona y propongo los puntos…"), 0.7)
    place = pros.rank(raw, ok)
    cls = pros.levels(place, np.ones(ok.shape, "float32"), ok, ok)
    edge = _distance(bodies, grid, epsg, border=True)
    paths = {"parecido": os.path.join(folder, "parecido_a_sitios_con_oro.tif"), "medidas": os.path.join(folder, "medidas.tif"),
             "zonas": os.path.join(folder, "zonas_y_puntos.gpkg")}
    _tif(paths["parecido"], [np.where(ok, np.maximum(place * 100, 0.1), -1).astype("float32")], grid, epsg, gdal.GDT_Float32, nodata=-1, names=["Lugar 0-100"])
    _tif(paths["medidas"], [np.where(ok, parts[k], -1).astype("float32") for k in parts], grid, epsg, gdal.GDT_Float32, nodata=-1, names=list(parts))
    known = [(int((box[3] - y) // gold.CELL), int((x - box[0]) // gold.CELL)) for x, y in geology["conocidos"]]
    zones, points, left = _zones(paths["zonas"], cls, place, {"contactos": pros.rank(parts["contactos"], ok), "falla_m": None if to_fault is None else to_fault[core],
                                                              "intrusivo_m": edge, "alteracion_m": to_altered}, grid, epsg, count, MIN_ZONE_HA, GAP)
    covered = (rock[core] == gold.COVER) & inside
    return {"paths": paths, "zones": zones, "points": points, "left": left, "epsg": epsg, "known": pros.check_known(place, ok, known),
            "cover": float(covered.sum()) / max(1, int(mapped.sum())), "unmapped": 1 - float(mapped.sum()) / max(1, int(inside.sum())),
            "altered": bool(altered), "bodies": to_body is not None, "faults": to_fault is not None}


def register(qtools, sources, vector, add, style_zones, style_points):
    @qtools.registry.tool(
        "gold_targets",
        "Oro: ordena la roca de una zona según se parece a la de los sitios con oro que ya marca el SGM (cercanía a intrusivos y fallas, y dónde se juntan "
        "contactos entre rocas). Usa sólo la carta geológica 1:50 000, sin satélite; con una clave la baja si falta. Úsala cuando pidan comparar con sitios, "
        "minas o yacimientos conocidos de oro. No es una probabilidad ni confirma que haya oro.",
        [Param("area", "string", "capa de polígonos (respeta la selección), «vista» o un lugar", required=False),
         Param("codes", "array", "una clave de carta 1:50 000, p. ej. [\"G14-C67\"]", required=False),
         Param("points", "integer", "cuántos puntos de muestreo proponer", required=False, default=15),
         Param("faults", "string", "capa de líneas propia con fallas o fracturas", required=False),
         Param("geology", "string", "capa de polígonos propia con las rocas", required=False),
         Param("known", "string", "capa con minas o yacimientos conocidos, para comprobar el resultado", required=False),
         Param("alteration", "boolean", "sumar las zonas de alteración que dibuja la carta; sólo si lo piden", required=False, default=False)],
        risk=RISK_EDIT, aliases={"zona": "area", "zone": "area", "layer": "area", "puntos": "points", "fallas": "faults", "geologia": "geology",
                                 "conocidos": "known", "minas": "known", "yacimientos": "known", "clave": "codes", "carta": "codes", "alteracion": "alteration"})
    def gold_targets(area=None, codes=None, points=15, faults=None, geology=None, known=None, alteration=False):
        from .change_tools import _zone
        from .prospecting_tools import _evidence, _folder, _grid
        from .source_tools import _in_thread
        points = int(points or 15)
        if not 1 <= points <= 200:
            raise ToolError("Pide entre 1 y 200 puntos de muestreo.")
        if isinstance(codes, str):
            codes = [codes]
        codes = [str(c).upper().replace("-", "").replace(" ", "") for c in codes or []] or None
        own = {}
        if faults:
            own["fallas"] = vector(faults, ("LineString",), "fallas")
        if geology:
            own["unidades"] = vector(geology, ("Polygon",), "geología")
        if known:
            own["conocidos"] = vector(known, ("Point", "Polygon"), "yacimientos conocidos")
        zone = _zone(qtools, area, codes, None)
        try:
            box = _grid(zone[1], zone[2], gold.CELL)[0]
        except pros.ProspectError as exc:
            raise ToolError(str(exc))
        charts, used, notes = sources(box, zone[2], codes, only_50k=True)
        layers = list(own.items()) + [(k, lyr) for k, lyr in charts if k not in own]
        shapes = _units([lyr for k, lyr in layers if k == "unidades"], zone[2], box)
        if not shapes[0]:
            raise ToolError("\n".join(["Para esto hace falta la carta geológica 1:50 000 del SGM. Pide «descarga la carta geológica» con su clave y repite."] + notes))
        found = _evidence([(k, lyr) for k, lyr in layers if k != "unidades"], zone[2], box)
        altered, use = None, str(alteration).lower() in ("true", "1", "si", "sí", "yes")
        if use:
            altered, old = _altered([lyr for k, lyr in charts if k == "unidades"], zone[2], box)
            if old:
                notes.append("%d carta(s) se vectorizaron antes de que Owen leyera las zonas de alteración: vuelve a descargarlas para que cuenten." % old)
            if not altered:
                notes.append("Pediste usar las zonas de alteración, pero no hay ninguna en las cartas de esta zona. El resultado es el mismo que sin ellas.")
        folder = _folder(zone[0] + ("_oro_alteracion" if altered else "_oro"))
        now = {"text": "", "pct": 3.0}

        def step(text, frac):                            # lo llama el otro hilo: sólo anota; el aviso sale del hilo de QGIS
            now.update(text=text, pct=100.0 * frac)

        def tick(last=[None]):
            if now["text"] != last[0]:
                last[0] = now["text"]
                background._notify(now["pct"], now["text"])
        try:
            r = _in_thread(lambda: _search(zone, shapes, found, points, folder, step, altered), tick=tick)
        except (pros.ProspectError, RuntimeError, OSError, ValueError) as exc:
            shutil.rmtree(folder, ignore_errors=True)      # carpeta recién creada por esta misma llamada
            if isinstance(exc, pros.ProspectError):
                raise ToolError(str(exc))
            raise ToolError("No pude calcular el parecido con los sitios de oro. %s" % str(exc)[:160])
        title = tr("%s con alteración") % zone[0] if altered else zone[0]
        lyr = QgsRasterLayer(r["paths"]["parecido"], tr("Parecido a sitios con oro %s") % title)
        rkit.ramp(lyr, [(20, "#f7f7f7", "20"), (50, "#fff3c4", "50"), (80, "#f6c945", "80"), (95, "#b8780a", tr("95 o más"))])
        layers = [lyr]
        if r["zones"]:
            layers = [style_points(r["paths"]["zonas"], tr("Puntos para revisar oro %s") % title),
                      style_zones(r["paths"]["zonas"], tr("Zonas parecidas a sitios con oro %s") % title)] + layers
        names = add(layers, "gold_targets")
        lines = _message(zone[0], r, used if "unidades" not in own else [], notes)
        if r["points"]:
            with open(os.path.join(folder, "puntos_muestreo.csv"), "w", encoding="utf-8-sig", newline="") as fh:
                w = csv.DictWriter(fh, ["punto", "zona", "nivel", "puntaje", "latitud", "longitud", "x", "y", "por_que", "visitado"])
                w.writeheader()
                w.writerows(r["points"])
        with open(os.path.join(folder, "LEEME_Owen.txt"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(_readme(r, used) + ["- " + n for n in notes]) + "\n")
        return {"message": "\n".join(lines), "layers": names, "folder": folder, "zones": len(r["zones"]), "points": len(r["points"]), "known": r["known"],
                "cover": round(r["cover"], 3)}


def _message(name, r, used, notes):
    t = gold.TESTED
    lines = []
    if r["zones"]:
        lines.append("Ordené la roca de «%s» según se parece a la de los sitios con oro que ya marca el SGM. Zonas para revisar: %d. Empieza por éstas:" % (name, len(r["zones"])))
        for z in r["zones"][:5]:
            lines.append(tr("- Zona %d (%s): %s.") % (z["prioridad"], rkit.fmt_ha(z["area_ha"]), z["por_que"] or tr("señales moderadas que coinciden")))
        lines.append("Propongo %d puntos de muestreo, con sus coordenadas en puntos_muestreo.csv." % len(r["points"]))
    else:
        lines.append("En «%s» no se forma ninguna zona de %d hectáreas o más. Dejé el mapa del parecido para que lo revises." % (name, MIN_ZONE_HA))
    lines.append("No es una probabilidad ni confirma que haya oro: sólo dice dónde revisar primero.")
    if r["altered"]:
        a = alteration.TESTED
        lines.append("Sumé las zonas de alteración que dibuja la carta. En %d cartas de prueba, el 20 %% mejor calificado juntó el %d %% de los sitios con oro; sin ellas, el %d %%." % (
            a["charts"], a["with"], a["without"]))
        lines.append("Cuidado: el SGM suele dibujar esas zonas alrededor de minas que ya conoce, así que parte del acierto es volver a encontrarlas. Contando sólo las zonas "
                     "de 3 km² o más fue el %d %%." % a["big"])
    else:
        lines.append("Qué tanto acierta: en %d cartas que no conocía, el 20 %% mejor calificado juntó en promedio el %d %% de los sitios con oro. En %d de ellas no acertó "
                     "más que el azar." % (t["charts"], t["best20"], t["failed"]))
    if r["cover"] >= 0.01:
        notes.append("El %d %% de la zona está tapado por aluvión u otro relleno y no lo califiqué. Ahí puede haber oro sin que este mapa lo vea." % max(1, round(100 * r["cover"])))
    if r["unmapped"] >= 0.03:
        notes.append("El %d %% de la zona no tiene carta geológica descargada (o es agua) y quedó sin calificar." % round(100 * r["unmapped"]))
    k = r["known"]
    if k:
        notes.append("Comprobación: de %d vetas o yacimientos conocidos a la vista, %d (%d %%) caen en el 20 %% de la zona con más puntaje; al azar serían %d %%." % (
            k["total"], k["hits"], k["percent"], k["chance"]))
        if k["percent"] < 40:
            notes.append("El mapa casi no reconoce lo que ya se conoce aquí: tómalo con mucha reserva.")
    if not r["bodies"] and not r["faults"]:
        notes.append("En la geología de la zona no hay fallas ni intrusivos cerca, así que no contaron.")
    elif not r["bodies"]:
        notes.append("En la geología de la zona no hay intrusivos cerca, así que no contaron.")
    elif not r["faults"]:
        notes.append("En la geología de la zona no hay fallas cerca, así que no contaron.")
    if used:
        notes.append("Usé la geología del SGM de %s." % ", ".join(used))
    if r["left"]:
        notes.append("Había otras %d zonas con menos puntaje. No las dibujé, pero están en el mapa." % r["left"])
    return lines + notes


def _altered_readme(r):
    if not r["altered"]:
        return []
    a = alteration.TESTED
    return ["- alteracion: cercanía a una zona de alteración dibujada en la carta; baja a la tercera parte a los %d m. Peso %.2f, el mayor de todos." % (
                alteration.REACH, alteration.TERM["weight"]),
            "  Probado en %d cartas a más de 60 km de las 22 que dieron ese peso: el 20 %% mejor juntó el %d %% de %d sitios con oro (sin alteración, el %d %%)." % (
                a["charts"], a["with"], a["sites"], a["without"]),
            "  Esas cartas ya se habían usado para probar otras ideas, así que falta comprobarlo en cartas nuevas. En las %d que no traen zonas no cambió nada." % a["empty"],
            "  Contando sólo las zonas de 3 km² o más, la mejora baja al %d %%: las chicas suelen estar dibujadas alrededor de una mina ya conocida." % a["big"]]


def _readme(r, used):
    t = gold.TESTED
    return ["Roca parecida a la de los sitios con oro conocidos, hecho con Owen el %s" % datetime.now().strftime("%Y-%m-%d %H:%M"), "",
            "Geología: cartas geológico-mineras 1:50 000 del Servicio Geológico Mexicano%s." % (": " + ", ".join(used) if used else " o capas propias"),
            "Celdas de %d m promediadas en cuadros de %d m. EPSG:%d." % (gold.CELL, gold.CELL * gold.SMOOTH, r["epsg"]), "",
            "Qué mide (medidas.tif, de 0 a 1):",
            "- intrusivo: cercanía a un cuerpo intrusivo; baja a la tercera parte a los 2 km;",
            "- contactos: cuántos contactos entre rocas distintas hay en 3 km a la redonda;",
            "- falla: cercanía a una falla o fractura; baja a la tercera parte a 1 km.",
            "Pesos: " + ", ".join("%s %.2f" % (k, gold.WEIGHTS[k]) for k in gold.FEATURES) + ". Los tres cuentan casi igual.",
            *_altered_readme(r),
            "Se ajustaron con %d sitios marcados «Au» en %d cartas 1:50 000 de México, comparados con el resto de la roca de su misma carta." % (t["sites"], t["charts"]), "",
            "Qué tanto acierta, probado siempre en cartas a más de 60 km de las que usó para aprender:",
            "- el 20 %% mejor calificado juntó en promedio el %d %% de los sitios con oro (al azar sería 20 %%);" % t["best20"],
            "- en %d de las %d cartas no acertó más que el azar;" % (t["failed"], t["charts"]),
            "- en las minas grandes, las que hoy son tajos, no se vio una mejora clara. Reconoce mejor distritos de vetas y prospectos.", "",
            "Límites:",
            "- el puntaje es el lugar de cada celda dentro de esta zona, de 0 a 100. No es una probabilidad ni sirve para comparar dos zonas; en toda zona hay un «mejor lugar»;",
            "- donde el aluvión u otro relleno tapa la roca no califica nada, aunque haya mineral debajo (así es Peñasquito);",
            "- el SGM dibuja con más detalle donde ya hay minas: parte del acierto puede venir de ahí;",
            "- depende de que la carta esté bien vectorizada;",
            "- antes de muestrear revisa las concesiones y pide permiso al dueño del terreno.", ""]
