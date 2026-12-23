"""Revisión del proyecto (como Map Analyzer de ArcGIS Pro), calidad de datos y esquema, abrir algoritmos ya
llenados, sugerir la siguiente herramienta, guardar el flujo como modelo de Processing y empaquetar el proyecto."""

import os
import re

from .registry import Param, ToolError

RISK_READ, RISK_VIEW, RISK_EDIT = "read", "view", "edit"

_DIALOGS = []   # para que Python no cierre las ventanas abiertas


def _e(owner, scoped, name):
    """Enum compatible con QGIS 3 (Clase.Valor) y QGIS 4 (Clase.Grupo.Valor)."""
    v = getattr(owner, name, None)
    return v if v is not None else getattr(getattr(owner, scoped), name)


def _ftype(name):
    """Tipo de campo: QVariant en QGIS 3, QMetaType en QGIS 4."""
    try:
        from qgis.PyQt.QtCore import QVariant
        return {"string": QVariant.String, "long": QVariant.LongLong, "double": QVariant.Double,
                "date": QVariant.Date}[name]
    except (ImportError, AttributeError):
        from qgis.PyQt.QtCore import QMetaType
        return {"string": QMetaType.Type.QString, "long": QMetaType.Type.LongLong,
                "double": QMetaType.Type.Double, "date": QMetaType.Type.QDate}[name]


def _cap(name):
    from qgis.core import Qgis, QgsVectorDataProvider
    v = getattr(QgsVectorDataProvider, name, None)
    return v if v is not None else getattr(Qgis.VectorProviderCapability, name)


def _slug(text):
    t = re.sub(r"[^\w\-]+", "_", text or "", flags=re.UNICODE).strip("_")
    return t[:60] or "capa"


def register(qtools):
    reg = qtools.registry

    # ================================================================ revisar el proyecto (Map Analyzer)
    @reg.tool("analyze_project",
              "Revisa el proyecto como el Map Analyzer de ArcGIS Pro: capas rotas, SRC mezclados o en grados, capas "
              "pesadas sin índice espacial o sin pirámides, capas temporales sin guardar, etiquetas y escalas de "
              "visibilidad que hacen lento el mapa, y rutas absolutas. Devuelve problemas con su arreglo.",
              [], risk=RISK_READ)
    def analyze_project():
        from qgis.core import QgsProject, QgsRasterLayer, QgsVectorLayer
        proj = QgsProject.instance()
        pcrs = proj.crs()
        issues = []

        def add(level, layer, problem, fix, tool=None):
            issues.append({"nivel": level, "capa": layer, "problema": problem, "arreglo": fix,
                           "herramienta": tool})
        from .qgis_tools import own_layers
        layers = own_layers(proj)
        root = proj.layerTreeRoot()
        visible = [l for l in layers if root.findLayer(l.id()) is not None and root.findLayer(l.id()).isVisible()]
        crs_set = {}
        for lyr in layers:
            name = lyr.name()
            if not lyr.isValid():
                add("error", name, "La fuente de datos no se encuentra (capa rota).",
                    "Clic derecho › Cambiar fuente de datos, o quita la capa.")
                continue
            crs = lyr.crs()
            if crs.isValid():
                crs_set.setdefault(crs.authid() or crs.description(), []).append(name)
            else:
                add("error", name, "La capa no tiene SRC definido.", "Asígnale el SRC correcto (Establecer SRC).",
                    "set_layer_crs")
            prov = lyr.providerType() if hasattr(lyr, "providerType") else ""
            if prov == "memory":
                add("aviso", name, "Es una capa temporal: se pierde al cerrar QGIS.",
                    "Guárdala (clic derecho › Hacer permanente, o exporta a GeoPackage).", "export_layer")
            if isinstance(lyr, QgsVectorLayer):
                n = lyr.featureCount()
                src = lyr.source().split("|")[0]
                if n > 50000 and src.lower().endswith(".shp") and not os.path.exists(os.path.splitext(src)[0] +
                                                                                      ".qix"):
                    add("aviso", name, "%d entidades en un shapefile sin índice espacial: dibuja lento." % n,
                        "Crea el índice (Propiedades › Fuente › Crear índice espacial) o pásala a GeoPackage.")
                if n > 200000 and lyr in visible and not lyr.hasScaleBasedVisibility():
                    add("aviso", name, "%d entidades visibles a cualquier escala." % n,
                        "Activa la visibilidad dependiente de la escala (Propiedades › Representación).")
                if lyr.labelsEnabled() and n > 20000 and not lyr.hasScaleBasedVisibility():
                    add("aviso", name, "Etiquetas en %d entidades: hacen lento el mapa y se encimarán." % n,
                        "Limita las etiquetas por escala o etiqueta solo lo importante.")
                if lyr.subsetString():
                    add("info", name, "Tiene un filtro activo: «%s»." % lyr.subsetString()[:80],
                        "Si no lo esperabas, quítalo (clic derecho › Filtrar).", "clear_layer_filter")
                if crs.isValid() and crs.isGeographic() and n and lyr.isSpatial():
                    add("info", name, "Está en grados (%s): las áreas y distancias de geoprocesos salen en grados."
                        % crs.authid(), "Para medir, reproyéctala a metros (UTM o EPSG:6372).", "reproject_layer")
            elif isinstance(lyr, QgsRasterLayer):
                dp = lyr.dataProvider()
                w, h = lyr.width(), lyr.height()
                try:
                    pyramids = dp.hasPyramids()
                except Exception:  # noqa: BLE001
                    pyramids = True
                if w * h > 25_000_000 and not pyramids:
                    add("aviso", name, "Ráster grande (%d × %d px) sin pirámides: dibuja lento al alejarse." % (w, h),
                        "Crea pirámides (Propiedades › Pirámides, o Ráster › Miscelánea › Construir vistas "
                        "generales).", "run_processing")
                try:
                    nodata = dp.sourceHasNoDataValue(1)
                except Exception:  # noqa: BLE001
                    nodata = True
                if not nodata and lyr.bandCount() == 1:
                    add("info", name, "La banda no tiene valor NoData: los bordes pueden verse negros o blancos.",
                        "Define NoData en Propiedades › Transparencia.")
            if isinstance(lyr, QgsVectorLayer) and lyr.featureCount() == 0:
                add("info", name, "La capa está vacía.", "Revisa el filtro o el resultado que la creó.")
        if len(crs_set) > 1:
            detail = "; ".join("%s: %s" % (k, ", ".join(v[:3]) + ("…" if len(v) > 3 else ""))
                               for k, v in crs_set.items())
            add("aviso", "(proyecto)", "Hay capas en %d SRC distintos (%s). Se ven juntas, pero los geoprocesos entre "
                "ellas pueden fallar o salir corridos." % (len(crs_set), detail),
                "Reproyecta las capas que vas a cruzar al mismo SRC.", "reproject_layer")
        if pcrs.isValid() and pcrs.isGeographic():
            add("info", "(proyecto)", "El proyecto está en %s (grados): las medidas en el mapa son aproximadas y el "
                "mapa se ve estirado." % pcrs.authid(), "Usa un SRC proyectado para el proyecto (p. ej. EPSG:6372).",
                "set_project_crs")
        if len(visible) > 30:
            add("aviso", "(proyecto)", "%d capas visibles a la vez." % len(visible),
                "Agrúpalas y apaga las que no necesites, o usa visibilidad por escala.")
        try:
            absolute = proj.readBoolEntry("Paths", "/Absolute", False)[0]
        except Exception:  # noqa: BLE001
            absolute = False
        if absolute:
            add("info", "(proyecto)", "El proyecto guarda rutas absolutas: si mueves la carpeta, las capas se rompen.",
                "Proyecto › Propiedades › General › Guardar rutas: Relativas (o empaqueta el proyecto).",
                "package_project")
        if not proj.fileName():
            add("aviso", "(proyecto)", "El proyecto no está guardado.", "Guárdalo (Ctrl+S).", "save_project")
        order = {"error": 0, "aviso": 1, "info": 2}
        issues.sort(key=lambda i: order[i["nivel"]])
        n_err = sum(1 for i in issues if i["nivel"] == "error")
        n_av = sum(1 for i in issues if i["nivel"] == "aviso")
        if not issues:
            msg = "Revisé %d capas: no encontré problemas." % len(layers)
        else:
            lines = ["%s %s — %s Arreglo: %s" % ({"error": "✕", "aviso": "⚠", "info": "ℹ"}[i["nivel"]], i["capa"],
                                                i["problema"], i["arreglo"]) for i in issues[:15]]
            msg = ("Revisé %d capas: %d error(es), %d aviso(s) y %d nota(s).\n" % (
                len(layers), n_err, n_av, len(issues) - n_err - n_av)) + "\n".join(lines)
        return {"message": msg, "issues": issues[:40]}

    # ================================================================ calidad de datos
    @reg.tool("verify_result", "Comprueba SRC, extensión y una muestra de geometrías o de la primera banda. "
              "Sin argumentos revisa el último resultado de Owen.",
              [Param("layer", "string", "id de la capa o capa activa", required=False)], risk=RISK_READ)
    def verify_result(layer=None):
        from ..core.result_review import inspect
        target = qtools.resolve_layer(layer or "último resultado")
        return inspect(target)

    @reg.tool("check_data_quality",
              "Revisa la calidad de una capa vectorial: geometrías inválidas, vacías o nulas, geometrías "
              "duplicadas, polígonos diminutos (astillas), traslapes entre polígonos, valores nulos por campo y "
              "claves repetidas. No cambia nada; dice cómo arreglar cada problema.",
              [Param("layer", "string", "capa vectorial"),
               Param("key_field", "string", "campo que debería ser único (clave)", required=False)],
              risk=RISK_READ, aliases={"capa": "layer", "field": "key_field", "clave": "key_field"})
    def check_data_quality(layer, key_field=None):
        from qgis.core import QgsFeatureRequest, QgsGeometry, QgsSpatialIndex, QgsWkbTypes
        lyr = qtools.resolve_layer(layer, vector=True)
        n = lyr.featureCount()
        limit = 20000
        poly = "polygon" in QgsWkbTypes.displayString(lyr.wkbType()).lower()
        invalid, empty, dup, tiny = [], [], [], []
        nulls = {f.name(): 0 for f in lyr.fields()}
        keys = {}
        seen = {}
        index = QgsSpatialIndex() if poly else None
        geoms = {}
        areas = []
        for i, f in enumerate(lyr.getFeatures(QgsFeatureRequest().setLimit(limit))):
            g = f.geometry()
            for fld, v in zip(lyr.fields(), f.attributes()):
                if v is None or (hasattr(v, "isNull") and v.isNull()) or v == "":
                    nulls[fld.name()] += 1
            if key_field:
                kv = f[key_field]
                keys.setdefault(kv, []).append(f.id())
            if g is None or g.isNull() or g.isEmpty():
                empty.append(f.id())
                continue
            if not g.isGeosValid():
                invalid.append(f.id())
            wkb = bytes(g.asWkb())
            h = hash(wkb)
            if h in seen and seen[h][1] == wkb:
                dup.append(f.id())
            else:
                seen[h] = (f.id(), wkb)
            if poly:
                a = g.area()
                areas.append(a)
                geoms[f.id()] = g
                index.addFeature(f)
        if poly and areas:
            med = sorted(areas)[len(areas) // 2]
            tiny = [fid for fid, g in geoms.items() if med > 0 and g.area() < med * 0.0005]
        overlaps = 0
        if poly and len(geoms) <= 8000:
            checked = set()
            for fid, g in geoms.items():
                for other in index.intersects(g.boundingBox()):
                    if other == fid or (other, fid) in checked:
                        continue
                    checked.add((fid, other))
                    og = geoms.get(other)
                    if og is None:
                        continue
                    try:
                        inter = g.intersection(og)
                        if inter is not None and not inter.isEmpty() and inter.area() > 0 and \
                                inter.area() > 1e-6 * min(g.area(), og.area()):
                            overlaps += 1
                    except Exception:  # noqa: BLE001
                        pass
        rep_keys = {k: v for k, v in keys.items() if k is not None and len(v) > 1}
        problems = []
        if invalid:
            problems.append("%d geometría(s) inválida(s) (ids %s). Arreglo: «Reparar geometrías»."
                            % (len(invalid), ", ".join(map(str, invalid[:8]))))
        if empty:
            problems.append("%d entidad(es) sin geometría. Arreglo: bórralas o captura su geometría." % len(empty))
        if dup:
            problems.append("%d geometría(s) duplicada(s). Arreglo: «Eliminar geometrías duplicadas»." % len(dup))
        if overlaps:
            problems.append("%d par(es) de polígonos que se enciman. Revisa la topología (Verificador de topología)."
                            % overlaps)
        if tiny:
            problems.append("%d polígono(s) diminuto(s) (posibles astillas). Arreglo: «Eliminar polígonos "
                            "seleccionados» uniéndolos al vecino, o fíltralos por área." % len(tiny))
        if rep_keys:
            problems.append("%d valor(es) de «%s» repetido(s) (debería ser único): %s." % (
                len(rep_keys), key_field, ", ".join(str(k) for k in list(rep_keys)[:6])))
        empty_fields = [k for k, v in nulls.items() if v and v >= min(n, limit)]
        some_nulls = {k: v for k, v in nulls.items() if v and k not in empty_fields}
        if empty_fields:
            problems.append("Campos completamente vacíos: %s." % ", ".join(empty_fields[:8]))
        if some_nulls:
            problems.append("Valores nulos: %s." % ", ".join("%s %d" % (k, v) for k, v in
                                                            sorted(some_nulls.items(), key=lambda x: -x[1])[:8]))
        scope = "" if n <= limit else " (revisé las primeras %d de %d)" % (limit, n)
        msg = ("Calidad de '%s'%s: " % (lyr.name(), scope)) + (
            "sin problemas." if not problems else "\n- " + "\n- ".join(problems))
        if invalid or dup or overlaps:
            msg += "\nOwen puede corregirlo en una capa nueva: «corrige la topología de %s»." % lyr.name()
        _ = QgsGeometry
        return {"message": msg, "invalid": invalid[:100], "empty": empty[:100], "duplicates": dup[:100],
                "overlaps": overlaps, "tiny": tiny[:100], "null_counts": nulls,
                "repeated_keys": {str(k): v[:10] for k, v in list(rep_keys.items())[:20]}}

    @reg.tool("edit_fields",
              "Cambia el esquema (campos) de una capa vectorial editable: agrega campos, renombra o borra. "
              "Tipos: texto, entero, decimal, fecha. Borrar un campo no se puede deshacer.",
              [Param("layer", "string", "capa vectorial"),
               Param("add", "array", "campos nuevos [{\"name\": \"\", \"type\": \"texto|entero|decimal|fecha\"}]",
                     required=False),
               Param("rename", "object", "{\"nombre_actual\": \"nombre_nuevo\"}", required=False),
               Param("delete", "array", "nombres de campos a borrar", required=False)],
              risk=RISK_EDIT, aliases={"capa": "layer", "agregar": "add", "renombrar": "rename", "borrar": "delete",
                                       "remove": "delete", "new_fields": "add"})
    def edit_fields(layer, add=None, rename=None, delete=None):
        from qgis.core import QgsField
        lyr = qtools.resolve_layer(layer, vector=True)
        caps = lyr.dataProvider().capabilities()
        types = {"texto": "string", "string": "string", "text": "string", "entero": "long", "integer": "long",
                 "int": "long", "decimal": "double", "double": "double", "real": "double", "float": "double",
                 "numero": "double", "fecha": "date", "date": "date"}
        done = []
        names = [f.name() for f in lyr.fields()]
        if add:
            if not caps & _cap("AddAttributes"):
                raise ToolError("'%s' no permite agregar campos (formato de solo lectura)." % lyr.name())
            new = []
            for spec in add:
                if isinstance(spec, str):
                    spec = {"name": spec, "type": "texto"}
                nm = str(spec.get("name", "")).strip()
                if not nm:
                    continue
                if nm in names:
                    raise ToolError("Ya existe el campo '%s' en '%s'." % (nm, lyr.name()))
                t = _ftype(types.get(str(spec.get("type", "texto")).lower().strip(), "string"))
                new.append(QgsField(nm, t))
            if new:
                lyr.dataProvider().addAttributes(new)
                done.append("agregué %s" % ", ".join(f.name() for f in new))
        if rename:
            if not caps & _cap("RenameAttributes"):
                raise ToolError("'%s' no permite renombrar campos." % lyr.name())
            mapping = {}
            for old, newname in dict(rename).items():
                idx = lyr.fields().indexOf(old)
                if idx < 0:
                    raise ToolError("'%s' no tiene el campo '%s'. Campos: %s" % (lyr.name(), old, ", ".join(names)))
                mapping[idx] = newname
            lyr.dataProvider().renameAttributes(mapping)
            back = {i: lyr.fields().at(i).name() for i in mapping}
            done.append("renombré %s" % ", ".join("%s → %s" % (k, v) for k, v in dict(rename).items()))
            qtools._push_undo("renombrar campos de '%s'" % lyr.name(),
                              lambda back=back, lyr=lyr: (lyr.dataProvider().renameAttributes(
                                  {i: lyr.fields().at(i).name() for i in back}), lyr.updateFields()))
        if delete:
            if not caps & _cap("DeleteAttributes"):
                raise ToolError("'%s' no permite borrar campos." % lyr.name())
            idx = [lyr.fields().indexOf(n) for n in delete]
            missing = [n for n, i in zip(delete, idx) if i < 0]
            if missing:
                raise ToolError("'%s' no tiene: %s." % (lyr.name(), ", ".join(missing)))
            lyr.dataProvider().deleteAttributes(idx)
            done.append("borré %s" % ", ".join(delete))
        lyr.updateFields()
        if not done:
            raise ToolError("No indicaste qué cambiar (add, rename o delete).")
        return {"message": "En '%s' %s." % (lyr.name(), "; ".join(done)),
                "fields": [f.name() for f in lyr.fields()]}

    # ================================================================ algoritmos
    @reg.tool("open_algorithm",
              "Abre la ventana de un algoritmo de Processing con los parámetros ya llenados, para que el usuario "
              "los revise y lo ejecute él (como «abrir herramienta» de ArcGIS Pro).",
              [Param("algorithm", "string", "id del algoritmo, p. ej. native:buffer"),
               Param("parameters", "object", "parámetros a prellenar {NOMBRE: valor}", required=False)],
              risk=RISK_VIEW, aliases={"alg": "algorithm", "id": "algorithm", "params": "parameters"})
    def open_algorithm(algorithm, parameters=None):
        from qgis.core import QgsApplication
        reg_p = QgsApplication.processingRegistry()
        alg = reg_p.algorithmById(algorithm) or reg_p.algorithmById(algorithm.replace("qgis:", "native:"))
        if alg is None:
            raise ToolError("No existe el algoritmo '%s'. Usa search_algorithms." % algorithm)
        params = {}
        defs = {p.name().upper(): p for p in alg.parameterDefinitions()}
        for k, v in dict(parameters or {}).items():
            d = defs.get(str(k).upper())
            if d is None:
                continue
            if isinstance(v, str) and any(t in d.type().lower() for t in ("layer", "source", "vector", "raster")):
                try:
                    v = qtools.resolve_layer(v)
                except ToolError:
                    pass
            params[d.name()] = v
        import processing
        try:
            dlg = processing.createAlgorithmDialog(alg.id(), params)
        except Exception as exc:  # noqa: BLE001
            raise ToolError("No pude abrir la ventana de %s: %s" % (alg.displayName(), exc))
        if dlg is None:
            raise ToolError("QGIS no devolvió la ventana de %s." % alg.displayName())
        dlg.show()
        _DIALOGS.append(dlg)
        del _DIALOGS[:-5]
        return {"message": "Abrí «%s»%s. Revisa los parámetros y pulsa Ejecutar." % (
            alg.displayName(), " con %d parámetro(s) llenos" % len(params) if params else "")}

    @reg.tool("suggest_next_tools",
              "Sugiere qué hacer después con la capa que se acaba de crear (siguiente herramienta habitual).",
              [], risk=RISK_READ)
    def suggest_next_tools():
        from ..core.next_tools import suggest
        from . import background
        steps = [(("run_processing", {"algorithm": e["alg"]}, [str(v) for v in e["results"].values()
                                                                 if isinstance(v, str)]))
                 for e in background.FLOW[-3:]]
        names = []
        from qgis.core import QgsProject
        for tool, args, ids in steps:
            created = [QgsProject.instance().mapLayer(i).name() for i in ids if QgsProject.instance().mapLayer(i)]
            names.append((tool, args, created))
        sug = suggest(names, k=4)
        return {"message": ("Siguiente: " + " · ".join(sug)) if sug else "Aún no hay un resultado reciente.",
                "suggestions": sug}

    # ================================================================ guardar como modelo
    @reg.tool("save_as_model",
              "Guarda como modelo de Processing (.model3) los geoprocesos que Owen ejecutó en esta conversación, "
              "encadenados: las capas de partida quedan como entradas del modelo. Aparece en la caja de "
              "herramientas › Modelos, para repetir el flujo con otras capas.",
              [Param("name", "string", "nombre del modelo"),
               Param("last", "integer", "cuántos geoprocesos recientes incluir (por defecto todos)", required=False),
               Param("group", "string", "grupo en la caja de herramientas", required=False, default="Owen")],
              risk=RISK_EDIT, aliases={"nombre": "name", "pasos": "last", "steps": "last", "grupo": "group"})
    def save_as_model(name, last=None, group="Owen"):
        from . import background
        flow = list(background.FLOW)
        if last:
            flow = flow[-int(last):]
        if not flow:
            raise ToolError("Todavía no ejecuté geoprocesos en esta conversación: no hay flujo que guardar.")
        path, n_in, n_child = _build_model(flow, name, group)
        return {"message": "Guardé el modelo «%s» con %d paso(s) y %d entrada(s) en la caja de herramientas › "
                           "Modelos › %s (%s)." % (name, n_child, n_in, group, path), "path": path}

    # ================================================================ empaquetar
    @reg.tool("package_project",
              "Empaqueta el proyecto para compartirlo: copia todas las capas a un GeoPackage (los rásteres a "
              "GeoTIFF) junto al proyecto con rutas relativas, y lo comprime en un .zip. No cambia el proyecto "
              "abierto.",
              [Param("folder", "string", "carpeta donde dejar el paquete", required=False),
               Param("name", "string", "nombre del paquete", required=False),
               Param("zip", "boolean", "comprimir en .zip", required=False, default=True)],
              risk=RISK_EDIT, aliases={"carpeta": "folder", "path": "folder", "nombre": "name", "comprimir": "zip"})
    def package_project(folder=None, name=None, zip=True):  # noqa: A002 - nombre del parámetro público
        return _package(folder, name, zip)

    # ---------------------------------------------------------------- auxiliares
    def _build_model(flow, name, group):
        from qgis.core import (QgsApplication, QgsProcessingModelAlgorithm, QgsProcessingModelChildAlgorithm,
                               QgsProcessingModelChildParameterSource, QgsProcessingModelOutput,
                               QgsProcessingModelParameter, QgsProcessingParameterFeatureSource,
                               QgsProcessingParameterMapLayer, QgsProcessingParameterRasterLayer)
        from qgis.PyQt.QtCore import QPointF
        reg_p = QgsApplication.processingRegistry()
        model = QgsProcessingModelAlgorithm(name, group)
        produced = {}      # id de capa de salida -> (childId, nombre de salida)
        inputs = {}        # id de capa de entrada -> nombre del parámetro del modelo
        steps = [(st, reg_p.algorithmById(st["alg"])) for st in flow]
        steps = [(st, a) for st, a in steps if a is not None]
        if not steps:
            raise ToolError("No pude reconstruir ningún paso del flujo.")
        for i, (step, alg) in enumerate(steps):
            child = QgsProcessingModelChildAlgorithm(alg.id())
            child.generateChildId(model)
            child.setDescription(alg.displayName())
            child.setPosition(QPointF(320, 120 + i * 130))
            defs = {p.name(): p for p in alg.parameterDefinitions()}
            dests = [p.name() for p in alg.destinationParameterDefinitions()]
            for pname, value in step["params"].items():
                if pname in dests or pname not in defs:
                    continue
                d = defs[pname]
                vals = value if isinstance(value, list) else [value]
                sources = []
                for v in vals:
                    lid = v.get("layer") if isinstance(v, dict) else (v if isinstance(v, str) else None)
                    if lid in produced:
                        cid, out = produced[lid]
                        sources.append(QgsProcessingModelChildParameterSource.fromChildOutput(cid, out))
                    elif isinstance(v, dict) or (isinstance(v, str) and _is_layer_id(v)):
                        if lid not in inputs:
                            pn = "capa_%d" % (len(inputs) + 1)
                            label = (v.get("name") if isinstance(v, dict) else None) or pn
                            ptype = d.type().lower()
                            if "raster" in ptype:
                                pdef = QgsProcessingParameterRasterLayer(pn, label)
                            elif "source" in ptype or "vector" in ptype:
                                pdef = QgsProcessingParameterFeatureSource(pn, label)
                            else:
                                pdef = QgsProcessingParameterMapLayer(pn, label)
                            mp = QgsProcessingModelParameter(pn)
                            mp.setPosition(QPointF(60, 120 + len(inputs) * 110))
                            model.addModelParameter(pdef, mp)
                            inputs[lid] = pn
                        sources.append(QgsProcessingModelChildParameterSource.fromModelParameter(inputs[lid]))
                    else:
                        sources.append(QgsProcessingModelChildParameterSource.fromStaticValue(v))
                child.addParameterSources(pname, sources)
            if i == len(steps) - 1:       # las salidas del último paso son las del modelo
                outs = {}
                for dname in dests:
                    out = QgsProcessingModelOutput("Resultado" if len(dests) == 1 else "Resultado %s" % dname)
                    out.setChildId(child.childId())
                    out.setChildOutputName(dname)
                    outs[out.name()] = out
                child.setModelOutputs(outs)
            model.addChildAlgorithm(child)
            for out_name, out_val in step["results"].items():
                if isinstance(out_val, str) and out_name in dests:
                    produced[out_val] = (child.childId(), out_name)
        model.updateDestinationParameters()
        folder = os.path.join(QgsApplication.qgisSettingsDirPath(), "processing", "models")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, _slug(name) + ".model3")
        if not model.toFile(path):
            raise ToolError("No pude guardar el modelo en %s." % path)
        try:
            prov = reg_p.providerById("model")
            if prov is not None:
                prov.refreshAlgorithms()
        except Exception:  # noqa: BLE001
            pass
        return path, len(inputs), len(steps)

    reg.build_model = _build_model          # el diagrama (ui/diagram.py) guarda como modelo las cajas que se elijan

    def _is_layer_id(v):
        from qgis.core import QgsProject
        return QgsProject.instance().mapLayer(v) is not None

    def _package(folder, name, do_zip):
        import shutil
        import tempfile
        import zipfile
        from qgis.core import (QgsCoordinateTransformContext, QgsProject, QgsRasterFileWriter, QgsRasterLayer,
                               QgsRasterPipe, QgsVectorFileWriter, QgsVectorLayer)
        proj = QgsProject.instance()
        title = name or proj.baseName() or "proyecto"
        base_dir = folder or (proj.homePath() or os.path.expanduser("~"))
        if not os.path.isdir(base_dir):
            raise ToolError("No existe la carpeta '%s'." % base_dir)
        out_dir = os.path.join(base_dir, _slug(title) + "_paquete")
        k = 2
        while os.path.exists(out_dir) or os.path.exists(out_dir + ".zip"):
            out_dir = os.path.join(base_dir, "%s_paquete_%d" % (_slug(title), k))
            k += 1
        os.makedirs(os.path.join(out_dir, "datos"))
        gpkg = os.path.join(out_dir, "datos", "datos.gpkg")
        # 1) copia temporal del proyecto (sin cambiar el abierto)
        tmp = os.path.join(tempfile.mkdtemp(prefix="owen_pkg_"), "copia.qgz")
        orig_name, was_dirty = proj.fileName(), proj.isDirty()
        if not proj.write(tmp):
            raise ToolError("No pude copiar el proyecto.")
        from ..core import maps
        maps.finish_save()           # con las capas de todos los mapas, no sólo del activo
        proj.setFileName(orig_name)
        proj.setDirty(was_dirty)
        copy = QgsProject()
        if not copy.read(tmp):
            raise ToolError("No pude leer la copia del proyecto.")
        ctx = QgsCoordinateTransformContext()
        used, done, skipped = set(), 0, []
        first = True
        for lyr in list(copy.mapLayers().values()):
            # los datos se leen de la capa ORIGINAL (las capas temporales no se guardan en el archivo del proyecto)
            orig = maps.any_layer(lyr.id()) or lyr
            lname = _slug(lyr.name())
            while lname in used:
                lname += "_"
            used.add(lname)
            if isinstance(lyr, QgsVectorLayer) and orig.isValid():
                opts = QgsVectorFileWriter.SaveVectorOptions()
                opts.driverName = "GPKG"
                opts.layerName = lname
                opts.actionOnExistingFile = _e(QgsVectorFileWriter, "ActionOnExistingFile",
                                               "CreateOrOverwriteFile" if first else "CreateOrOverwriteLayer")
                res = QgsVectorFileWriter.writeAsVectorFormatV3(orig, gpkg, ctx, opts)
                if res[0] != _e(QgsVectorFileWriter, "WriterError", "NoError"):
                    skipped.append("%s (%s)" % (lyr.name(), res[1]))
                    continue
                first = False
                lyr.setDataSource("%s|layername=%s" % (gpkg, lname), lyr.name(), "ogr")
                done += 1
            elif isinstance(lyr, QgsRasterLayer) and orig.isValid():
                prov = orig.providerType()
                src = orig.source()
                if prov == "gdal" and os.path.isfile(src):
                    dst = os.path.join(out_dir, "datos", "%s.tif" % lname)
                    pipe = QgsRasterPipe()
                    pipe.set(orig.dataProvider().clone())
                    w = QgsRasterFileWriter(dst)
                    (getattr(w, "setCreationOptions", None) or w.setCreateOptions)(["COMPRESS=DEFLATE", "TILED=YES"])
                    err = w.writeRaster(pipe, orig.width(), orig.height(), orig.extent(), orig.crs(), ctx)
                    if err != _e(QgsRasterFileWriter, "WriterError", "NoError"):
                        skipped.append("%s (no se pudo copiar)" % lyr.name())
                        continue
                    lyr.setDataSource(dst, lyr.name(), "gdal")
                    done += 1
                else:
                    skipped.append("%s (servicio web: se deja en línea)" % lyr.name())
            else:
                skipped.append("%s (capa rota)" % lyr.name())
        copy.writeEntryBool("Paths", "/Absolute", False)
        qgz = os.path.join(out_dir, _slug(title) + ".qgz")
        if not copy.write(qgz):
            raise ToolError("No pude escribir el proyecto empaquetado.")
        shutil.rmtree(os.path.dirname(tmp), ignore_errors=True)
        final = out_dir
        if do_zip:
            final = out_dir + ".zip"
            with zipfile.ZipFile(final, "w", zipfile.ZIP_DEFLATED) as z:
                for r, _d, files in os.walk(out_dir):
                    for f in files:
                        full = os.path.join(r, f)
                        z.write(full, os.path.relpath(full, os.path.dirname(out_dir)))
            shutil.rmtree(out_dir, ignore_errors=True)
        msg = "Empaqueté el proyecto con %d capa(s) en %s." % (done, final)
        if skipped:
            msg += " No incluí: %s." % "; ".join(skipped[:8])
        return {"message": msg, "path": final}

    return reg
