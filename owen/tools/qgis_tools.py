"""Herramientas QGIS tipadas. Se ejecutan SIEMPRE en el hilo principal de QGIS."""

import re

from qgis.core import (
    QgsCoordinateTransform,
    QgsExpression,
    QgsFeatureRequest,
    QgsProject,
    QgsRuleBasedRenderer,
    QgsSymbol,
    QgsVectorLayer,
)
from qgis.PyQt.QtGui import QColor

from ..core.text import normalize, parse_color, rank_candidates, similarity
from .registry import RISK_EDIT, RISK_READ, RISK_VIEW, Param, ToolError, ToolRegistry

MAX_SCAN_FEATURES = 100000   # por capa, para búsquedas de valores
MAX_DISTINCT = 50



def _flag(name):
    """Compatibilidad de enums entre versiones de QGIS."""
    try:
        from qgis.core import Qgis
        return getattr(Qgis.FeatureRequestFlag, name)
    except (ImportError, AttributeError):
        return getattr(QgsFeatureRequest, name)


def own_layers(project=None):
    """Capas del proyecto sin las que Owen guarda aparte para sus mapas (ubicación, contexto, relieve, resaltado): no
    están en el panel, así que no se mencionan ni se confunden con las de la persona."""
    return [l for l in (project or QgsProject.instance()).mapLayers().values() if not l.customProperty("owen_ubicacion")]


def _is_vector(layer):
    return isinstance(layer, QgsVectorLayer)


def _is_text(field):
    return not field.isNumeric() and not field.isDateOrTime()


def _layer_type(layer):
    if _is_vector(layer):
        try:
            from qgis.core import QgsWkbTypes
            return "vector/" + QgsWkbTypes.displayString(layer.wkbType())
        except Exception:  # noqa: BLE001
            return "vector"
    from qgis.core import QgsRasterLayer
    return "raster" if isinstance(layer, QgsRasterLayer) else "otro"


def _rank_layers(layers, request, active, root):
    """Con muchas capas el modelo sólo ve las primeras: van primero las que nombra la petición, luego la activa y
    las visibles (el resto conserva su orden)."""
    from ..core.text import layer_score
    words = normalize(request or "").split()
    phrases = words + [" ".join(words[i:i + n]) for n in (2, 3) for i in range(len(words) - n + 1)]

    def rank(item):
        i, layer = item
        named = bool(phrases) and any(layer_score(ph, layer.name()) >= 0.85 for ph in phrases)
        node = root.findLayer(layer.id())
        visible = bool(node is not None and node.isVisible())
        return (0 if named else 1 if layer is active else 2 if visible else 3, i)
    return [l for _, l in sorted(enumerate(layers), key=rank)]


class QgisTools:
    """Implementa las herramientas y guarda el historial para deshacer."""

    def __init__(self, iface):
        self.iface = iface
        self._undo = []  # [(descripción, función de restauración)]
        self.result_ids = set()  # capas creadas por Owen (resultados)
        self.result_order = []   # los mismos ids, del más viejo al más nuevo
        self.loaded_order = []   # todo lo que una herramienta agregó al mapa (también lo descargado)
        from .view_tools import CanvasTracker
        self.canvases = CanvasTracker(iface)
        self.project.cleared.connect(self._clear_project)
        self.project.layersAdded.connect(self._note_loaded)
        from ..core import geo_style
        self.project.layersAdded.connect(geo_style.follow)
        self.registry = ToolRegistry()
        from ..core import settings
        from ..core.worklog import Worklog
        self.worklog = Worklog(settings.data_dir)
        self.registry.on_done = self._log_operation
        self.registry.quiet = self._quiet
        self._prompts = []
        self._register()
        from . import site_study_tools, site_tools
        site_tools.register(self)
        site_study_tools.register(self)
        from . import route_tools, scene3d_tools, symbology_tools
        route_tools.register(self)
        scene3d_tools.register(self)
        from . import basin_tools
        basin_tools.register(self)
        from . import carbon_tools
        carbon_tools.register(self)
        symbology_tools.register(self)
        from . import (analysis_tools, assist_tools, code_tool, data_tools, geo_tools, geoai_tools, layer_tools,
                       layout_tools, processing_tools, raster_tools, style_tools, symbol_tools, view_tools,
                       workflow_tools, geocode_tools, chart_tools, db_tools, app_tools, coords_tools,
                       topology_tools, hydro_tools, terrain_tools, rs_tools, work_tools, notes_tools, source_tools, smn_tools, climate_tools, sgm_tools, palette_tools, country_tools, review_tools, teach_tools, marco_tools, cem_tools, censo_tools, poblacion_tools, usv_tools, conabio_tools, ssn_tools, normed_layout_tools, animation_tools, practice_tools, lab_tools, cad_tools, map_tabs_tools, report_tools, general_tools)
        for module in (layout_tools, style_tools, layer_tools, processing_tools, view_tools, analysis_tools,
                       data_tools, raster_tools, geo_tools, geoai_tools, symbol_tools, code_tool, assist_tools,
                       workflow_tools, geocode_tools, chart_tools, db_tools, app_tools, coords_tools, topology_tools,
                       hydro_tools, terrain_tools, rs_tools, work_tools, notes_tools, source_tools, smn_tools, climate_tools, sgm_tools, palette_tools, country_tools, review_tools, teach_tools, marco_tools, cem_tools, censo_tools, poblacion_tools, usv_tools, conabio_tools, ssn_tools, normed_layout_tools, animation_tools, practice_tools, lab_tools, cad_tools, map_tabs_tools, report_tools, general_tools):
            module.register(self)

        @self.registry.tool("describe_tools",
                            "Muestra los parámetros completos de herramientas que no aparecen detalladas.",
                            [Param("names", "array", "nombres de herramientas")])
        def describe_tools(names):
            out = {}
            for n in names:
                try:
                    out[n] = self.registry.get(n).describe()
                except ToolError as exc:
                    out[n] = str(exc)
            return out

    # ---------------------------------------------------------------- helpers
    def _quiet(self, on):
        """«Seleccionar transformación» detenía a Owen a media tarea: mientras trabaja, QGIS usa la mejor sin preguntar.
        El ajuste de la persona se le devuelve al terminar."""
        from qgis.core import QgsSettings
        s = QgsSettings()
        if on:
            keys = [p + "projections/promptWhenMultipleTransformsExist" for p in ("app/", "/", "qgis/")]
            self._prompts = [k for k in keys if str(s.value(k, "")).lower() == "true"]
        for k in self._prompts:
            s.setValue(k, not on)
        if not on:
            self._prompts = []

    def _note_loaded(self, layers):
        if self.registry._depth:         # las que agrega el usuario a mano no cuentan
            self.loaded_order.extend(lyr.id() for lyr in layers)

    def _clear_project(self):
        self._undo.clear()
        self.result_ids.clear()
        self.result_order.clear()
        self.loaded_order.clear()
        self.worklog.forget_session()

    def project_key(self):
        from ..core.memory import project_key
        return project_key(self.project.fileName())

    def _log_operation(self, tool, args, result):
        """Cada operación terminada queda en la bitácora del proyecto, con los nombres de las capas."""
        from ..core.worklog import entry
        names = {lid: layer.name() for lid, layer in self.project.mapLayers().items()}
        self.worklog.add(entry(tool, args, result, names), self.project_key())

    @property
    def project(self):
        return QgsProject.instance()

    LAST_REFS = ("ultimo resultado", "el ultimo resultado", "resultado anterior", "el resultado anterior",
                 "el resultado", "resultado", "la capa resultante", "capa resultante", "ultima capa creada")
    ACTIVE_REFS = ("activa", "capa activa", "la capa activa", "mi capa", "esta capa", "la capa", "capa actual",
                   "la capa seleccionada", "capa de este lienzo", "la capa de este lienzo", "este lienzo")

    def resolve_layer(self, ref, vector=False):
        if normalize(ref) in self.ACTIVE_REFS:
            active = self.iface.activeLayer()
            if active is None:
                raise ToolError("No hay una capa activa: selecciónala en el panel de capas o dime su nombre.")
            if vector and not _is_vector(active):
                raise ToolError("La capa activa '%s' no es vectorial." % active.name())
            return active
        layers = own_layers(self.project)
        if vector:
            layers = [l for l in layers if _is_vector(l)]
        if normalize(ref) in self.LAST_REFS or normalize(ref) in ("mde interpolado", "el mde interpolado"):
            dem_only = normalize(ref).endswith("mde interpolado")
            for lid in reversed(self.result_order):
                last = self.project.mapLayer(lid)
                if last is not None and last in layers and (
                        not dem_only or re.match(r"(?:TIN|IDW) ", last.name())):
                    return last
            raise ToolError("Todavía no he creado ninguna capa en esta sesión; dime su nombre.")
        by_id = self.project.mapLayer(ref)
        if by_id is not None and by_id in layers:
            return by_id
        exact = [l for l in layers if normalize(l.name()) == normalize(ref)]
        if len(exact) == 1:
            return exact[0]
        if len(exact) > 1:
            ids = [l.id() for l in exact]
            newest = [lid for order in (self.result_order, self.loaded_order) for lid in reversed(order) if lid in ids]
            if newest:      # varios resultados con el mismo nombre: el más reciente
                return self.project.mapLayer(newest[0])
            raise ToolError("Varias capas se llaman '%s': %s. Usa el id."
                            % (ref, ", ".join("%s (%s)" % (l.name(), l.id()) for l in exact)))
        from ..core.text import best_layer
        name, _score = best_layer(ref, [l.name() for l in layers])
        if name is not None:
            same = [l for l in layers if l.name() == name]
            if len(same) == 1:
                return same[0]
        ranked = rank_candidates(ref, [l.name() for l in layers], threshold=0.7, limit=5)
        if len(ranked) == 1 or (ranked and ranked[0][1] - ranked[1][1] >= 0.15):
            return next(l for l in layers if l.name() == ranked[0][0])
        hint = (" ¿Quisiste decir: %s?" % ", ".join(n for n, _ in ranked)) if ranked else ""
        elsewhere = self._in_other_map(ref)
        if elsewhere:
            hint = " " + elsewhere
        raise ToolError("No encontré la capa%s '%s'.%s" % (" vectorial" if vector else "", ref, hint))

    @staticmethod
    def _in_other_map(ref):
        """La capa existe, pero en otro mapa (pestaña) del proyecto: se dice cuál, en vez de «no la encontré»."""
        from ..core import maps
        want = normalize(ref)
        for item in maps.items():
            if item["active"]:
                continue
            for layer in maps.layers_of(item["id"]):
                if normalize(layer.name()) == want:
                    return ("Está en el mapa '%s'. Dime «abre el mapa %s» para trabajar ahí." % (item["name"], item["name"]))
        return ""

    def layer_with_field(self, layer, name):
        """La capa que tiene el campo pedido: la misma, o una capa nueva de Owen que sí lo tiene (p. ej. el
        conteo que acaba de crear count_points_in_polygons cuando el plan dice la capa original)."""
        want = normalize(str(name or ""))
        if not want or want in [normalize(n) for n in layer.fields().names()]:
            return layer, None
        if not re.fullmatch(r"[\w ]+", str(name)):
            return layer, None      # es una expresión, no un nombre de campo
        from qgis.core import QgsVectorLayer
        others = [l for l in own_layers()
                  if isinstance(l, QgsVectorLayer) and l.id() != layer.id()
                  and want in [normalize(n) for n in l.fields().names()]]
        recent = [l for l in others if l.id() in self.result_ids]
        pick = recent[-1] if recent else (others[0] if len(others) == 1 else None)
        if pick is None:
            return layer, None
        return pick, ("'%s' no tiene el campo '%s'; usé '%s', que sí lo tiene." % (layer.name(), name, pick.name()))

    def _field(self, layer, name):
        names = layer.fields().names()
        if name in names:
            return name
        for n in names:
            if normalize(n) == normalize(name):
                return n
        # «elevación» → ELEV, «población» → POB: un solo campo que empiece igual (al menos 3 letras)
        want = normalize(name)
        close = [n for n in names if len(normalize(n)) >= 3 and len(want) >= 3 and
                 (want.startswith(normalize(n)) or normalize(n).startswith(want[:5]))]
        if len(close) == 1:
            return close[0]
        synonyms = {"nombre": ("nom", "name", "nombre"), "nombres": ("nom", "name"), "name": ("nom", "name"),
                    "clave": ("cve", "clave", "code", "cod"), "codigo": ("cve", "cod", "code", "clave"),
                    "poblacion": ("pob", "pop", "habitantes"), "habitantes": ("pob", "pop"),
                    "superficie": ("area", "sup"), "area": ("area", "sup")}
        if want in synonyms:
            hits = [n for n in names if normalize(n).startswith(synonyms[want])]
            if len(hits) == 1:
                return hits[0]
        heights = ("elev", "cota", "altura", "altitud", "z", "elevacion", "height")
        if want in heights + ("elevaciones", "alturas", "cotas"):
            tall = [n for n in names if normalize(n).startswith(heights)]
            if len(tall) == 1:
                return tall[0]
        raise ToolError("La capa '%s' no tiene el campo '%s'. Campos: %s"
                        % (layer.name(), name, ", ".join(names[:40])))

    def _text_values(self, layer, field, limit=2000):
        idx = layer.fields().indexOf(field)
        if idx < 0 or not _is_text(layer.fields()[idx]):
            return []
        return [v for v in layer.uniqueValues(idx, limit) if isinstance(v, str)]

    def _real_value(self, layer, field, value):
        """«primaria» → «Primaria»: el valor como está escrito en los datos, si sólo cambian mayúsculas o acentos."""
        if not isinstance(value, str):
            return value
        options = self._text_values(layer, field)
        if value in options:
            return value
        same = [v for v in options if normalize(v) == normalize(value)]
        return same[0] if len(same) == 1 else value

    def repair_expression(self, layer, expression):
        """La expresión con los campos y los valores como están en la capa («PH» → «ph», «primaria» → «Primaria»).
        Avisa si compara un texto con «mayor que», que no falla pero no significa nada."""
        text = str(expression)
        probe = QgsExpression(text)
        if probe.hasParserError():
            return text
        names = layer.fields().names()
        used = [c for c in probe.referencedColumns() if c != QgsFeatureRequest.ALL_ATTRIBUTES]
        for col in used:
            if col in names:
                continue
            same = [f for f in names if normalize(f) == normalize(col)]
            if len(same) != 1:
                continue
            # fuera de las comillas simples: ahí van los valores
            parts = re.split(r"('(?:[^']|'')*')", text)
            for i in range(0, len(parts), 2):
                parts[i] = re.sub(r'"%s"|(?<![\w"])%s(?![\w"(])' % (re.escape(col), re.escape(col)),
                                  lambda _m, name=same[0]: QgsExpression.quotedColumnRef(name), parts[i])
            text = "".join(parts)
        for m in reversed(list(re.finditer(r"""(?:"(?P<q>[^"]+)"|(?<![\w"])(?P<c>[A-Za-z_]\w*))\s*(?P<op><>|!=|>=|<=|=|>|<|\bNOT\s+IN\b|\bIN\b)"""
                                           r"""\s*(?P<v>\((?:[^()']|'(?:[^']|'')*')*\)|'(?:[^']|'')*'|-?\d+(?:\.\d+)?\b)""", text, re.I))):
            col = m.group("q") or m.group("c")
            if col not in names:
                continue
            options = self._text_values(layer, col)
            if not options:
                continue
            literals = [v.replace("''", "'") for v in re.findall(r"'((?:[^']|'')*)'", m.group("v"))]
            words = not any(re.match(r"\s*-?[\d.,]+\s*$", v) for v in options)       # «120» guardado como texto sí se compara
            if m.group("op") in (">", "<", ">=", "<=") and words and (
                    not literals or any(normalize(v) in map(normalize, options) for v in literals)):
                raise ToolError("El campo '%s' es texto (%s): se compara con =, no con %s. Revisa qué campo tiene el número."
                                % (col, ", ".join(sorted(options)[:6]), m.group("op")))
            fixed = m.group("v")
            for v in literals:
                real = self._real_value(layer, col, v)
                if real != v:
                    fixed = fixed.replace("'%s'" % v.replace("'", "''"), "'%s'" % real.replace("'", "''"))
            text = text[:m.start("v")] + fixed + text[m.end("v"):]
        return text

    def build_expression(self, layer, field=None, values=None, expression=None):
        if expression:
            expression = self.repair_expression(layer, expression)
            expr = QgsExpression(expression)
            if expr.hasParserError():
                raise ToolError("Expresión inválida: %s" % expr.parserErrorString())
            missing = [c for c in expr.referencedColumns()
                       if c not in layer.fields().names() and c != QgsFeatureRequest.ALL_ATTRIBUTES]
            if missing:
                raise ToolError("La expresión usa campos inexistentes: %s" % ", ".join(missing))
            return expression
        if not field or not values:
            raise ToolError("Indica 'expression' o bien 'field' y 'values'.")
        field = self._field(layer, field)
        values = [self._real_value(layer, field, v) for v in values]
        col = QgsExpression.quotedColumnRef(field)
        vals = ", ".join(QgsExpression.quotedValue(v) for v in values)
        return "%s IN (%s)" % (col, vals) if len(values) > 1 else "%s = %s" % (col, vals)

    def _feature_ids(self, layer, expression, limit=None):
        req = QgsFeatureRequest().setFilterExpression(expression)
        req.setFlags(_flag("NoGeometry"))
        req.setNoAttributes()
        ids = []
        for f in layer.getFeatures(req):
            ids.append(f.id())
            if limit and len(ids) >= limit:
                break
        return ids

    def _refresh(self, layer):
        layer.triggerRepaint()
        try:
            self.iface.layerTreeView().refreshLayerSymbology(layer.id())
        except Exception:  # noqa: BLE001
            pass

    def active_canvas(self):
        return self.canvases.active()

    def _canvas_extent_for(self, layer, rect):
        canvas = self.active_canvas()
        xform = QgsCoordinateTransform(layer.crs(), canvas.mapSettings().destinationCrs(), self.project)
        rect = xform.transformBoundingBox(rect)
        if rect.width() == 0 and rect.height() == 0:
            rect.grow(max(canvas.extent().width() / 50.0, 1e-6))
        else:
            rect.scale(1.1)
        from ..core.glide import gliding
        with gliding(canvas):
            canvas.setExtent(rect)
            canvas.refresh()

    # ---------------------------------------------------------- contexto
    def project_context(self, max_layers=30, max_fields=25, request=None):
        lines = []
        canvas = self.active_canvas()
        lines.append("SRC del mapa: %s" % canvas.mapSettings().destinationCrs().authid())
        from .view_tools import views_context
        views = views_context(self.canvases)
        if views and len(self.canvases.canvases()) > 1:
            lines.append(views)
        active = self.iface.activeLayer()
        if active:
            lines.append("Capa activa: %s [id=%s]" % (active.name(), active.id()))
        layers = own_layers(self.project)
        if not layers:
            lines.append("El proyecto no tiene capas.")
        root = self.project.layerTreeRoot()
        if len(layers) > max_layers:
            layers = _rank_layers(layers, request, active, root)
        for layer in layers[:max_layers]:
            node = root.findLayer(layer.id())
            vis = "visible" if node is not None and node.isVisible() else "oculta"
            desc = "- %s [id=%s] %s, SRC %s, %s" % (layer.name(), layer.id(), _layer_type(layer),
                                                   layer.crs().authid() or "?", vis)
            if _is_vector(layer):
                fields = ["%s:%s" % (f.name(), f.typeName()) for f in layer.fields()]
                more = " (+%d)" % (len(fields) - max_fields) if len(fields) > max_fields else ""
                desc += ", %s entidades, campos: %s%s" % (layer.featureCount(),
                                                          ", ".join(fields[:max_fields]), more)
                if layer.selectedFeatureCount():
                    desc += ", %d seleccionadas" % layer.selectedFeatureCount()
                if layer.subsetString():
                    desc += ", filtro: %s" % layer.subsetString()
            else:
                try:
                    bands = layer.bandCount()
                    desc += ", %d banda%s" % (bands, "" if bands == 1 else "s")
                except Exception:  # noqa: BLE001 - capas sin bandas (teselas vectoriales, malla…)
                    pass
            lines.append(desc)
        if len(layers) > max_layers:
            lines.append("... y %d capas más (usa list_layers)." % (len(layers) - max_layers))
        from ..core import maps
        line = maps.context_line()
        if line:
            lines.append(line)
        from . import scene_view
        line = scene_view.context_line()
        if line:
            lines.append(line)
        try:
            from .layout_tools import layouts_context
            layouts = layouts_context()
            lines.append("Layouts:\n" + layouts if layouts else "Layouts: ninguno")
        except Exception:  # noqa: BLE001
            pass
        try:   # lo descargado de INEGI: Owen sabe qué cartas hay para cargarlas (load_inegi_layers)
            from ..core import inegi, settings
            line = inegi.context_line(inegi.downloaded(settings.download_dir()))
            if line:
                lines.append(line)
            from ..core import smn
            line = smn.context_line(settings.download_dir())
            if line:
                lines.append(line)
            from ..core import sgm
            line = sgm.context_line(settings.download_dir())
            if line:
                lines.append(line)
            from ..core import countries
            line = countries.context_line(countries.downloaded(settings.download_dir()))
            if line:
                lines.append(line)
            from ..core import cem, marco
            line = marco.context_line(marco.downloaded(settings.download_dir()))
            if line:
                lines.append(line)
            line = cem.context_line(cem.downloaded(settings.download_dir()))
            if line:
                lines.append(line)
            from ..core import censo
            line = censo.context_line(censo.downloaded(settings.download_dir()))
            if line:
                lines.append(line)
            from ..core import usv
            line = usv.context_line(usv.downloaded(settings.download_dir()))
            if line:
                lines.append(line)
            from ..core import conabio
            line = conabio.context_line(conabio.downloaded(settings.download_dir()))
            if line:
                lines.append(line)
            from ..core import procedures
            line = procedures.context_line(procedures.library())
            if line:
                lines.append(line)
            from ..core import ssn
            line = ssn.context_line(ssn.downloaded(settings.download_dir()))
            if line:
                lines.append(line)
        except Exception:  # noqa: BLE001
            pass
        return "\n".join(lines)

    def values_context(self, max_rows=20000, max_values=60):
        """Líneas «VALORES [id] campo: a | b» con los valores de texto de las capas locales. Sólo las leen las reglas
        (providers/value_rules.py): el modelo no las recibe, porque no caben en su ventana."""
        import time
        cache = self.__dict__.setdefault("_values_cache", {})
        lines, start = [], time.time()
        for layer in own_layers(self.project):
            if not _is_vector(layer) or layer.providerType() not in ("ogr", "memory", "delimitedtext", "spatialite"):
                continue
            count = layer.featureCount()
            if not 0 < count <= max_rows:
                continue
            key = (count, tuple(layer.fields().names()), layer.subsetString())
            old = cache.get(layer.id())
            if not old or old[0] != key or start - old[1] > 60:
                if time.time() - start > 0.6:          # sin hacer esperar: las demás capas, en la siguiente petición
                    break
                found = []
                for i, field in enumerate(layer.fields()):
                    if not _is_text(field):
                        continue
                    values = layer.uniqueValues(i, max_values + 1)
                    texts = [re.sub(r"[|\s]+", " ", str(v)).strip() for v in values if isinstance(v, str)]
                    texts = sorted({t for t in texts if 0 < len(t) <= 60})
                    codes = not any(re.search(r"[^\W\d_]{4,}", t) for t in texts) and any(re.search(r"\d", t) for t in texts)
                    if texts and len(values) <= max_values and not codes:        # claves como «US01» no se dicen en una petición
                        found.append((field.name(), texts))
                old = cache[layer.id()] = (key, start, found)
            lines += ["VALORES [%s] %s: %s" % (layer.id(), name, " | ".join(vals)) for name, vals in old[2]]
        return "\n".join(lines)

    # ---------------------------------------------------------- herramientas
    def _register(self):
        reg = self.registry
        target = [
            Param("layer", "string", "nombre o id de la capa vectorial"),
            Param("field", "string", "campo a comparar", required=False),
            Param("values", "array", "valores exactos del campo", required=False),
            Param("expression", "string", "expresión QGIS alternativa a field/values", required=False),
        ]

        @reg.tool("list_layers", "Lista las capas del proyecto con tipo, SRC y visibilidad.")
        def list_layers():
            root = self.project.layerTreeRoot()
            out = []
            for l in own_layers(self.project):
                node = root.findLayer(l.id())
                item = {"name": l.name(), "id": l.id(), "type": _layer_type(l),
                        "crs": l.crs().authid(), "visible": bool(node is not None and node.isVisible()),
                        "source_provider": l.providerType()}
                if _is_vector(l):
                    item["features"] = l.featureCount()
                out.append(item)
            return {"layers": out}

        @reg.tool("inspect_layer", "Campos, tipos, número de entidades, extensión y SRC de una capa.",
                  [Param("layer", "string", "nombre o id de la capa")])
        def inspect_layer(layer):
            lyr = self.resolve_layer(layer)
            ext = lyr.extent()
            info = {"name": lyr.name(), "id": lyr.id(), "type": _layer_type(lyr),
                    "crs": lyr.crs().authid(), "crs_units_geographic": lyr.crs().isGeographic(),
                    "extent": [round(ext.xMinimum(), 6), round(ext.yMinimum(), 6),
                               round(ext.xMaximum(), 6), round(ext.yMaximum(), 6)]}
            if _is_vector(lyr):
                info["features"] = lyr.featureCount()
                info["fields"] = [{"name": f.name(), "type": f.typeName()} for f in lyr.fields()]
                info["filter"] = lyr.subsetString()
            else:
                info["bands"] = getattr(lyr, "bandCount", lambda: None)()
            return info

        @reg.tool("sample_distinct_values", "Valores distintos de un campo (máx. 50), opcionalmente filtrados por texto.",
                  [Param("layer", "string", "nombre o id de la capa vectorial"),
                   Param("field", "string", "nombre del campo"),
                   Param("contains", "string", "texto a buscar (sin importar acentos)", required=False),
                   Param("limit", "integer", "máximo de valores", required=False, default=20)])
        def sample_distinct_values(layer, field, contains=None, limit=20):
            lyr = self.resolve_layer(layer, vector=True)
            field = self._field(lyr, field)
            idx = lyr.fields().indexOf(field)
            limit = max(1, min(limit or 20, MAX_DISTINCT))
            values = sorted(lyr.uniqueValues(idx, -1), key=lambda v: str(v))
            if contains:
                values = [v for v in values if normalize(contains) in normalize(v)]
            return {"field": field, "total_distinct": len(values),
                    "values": [None if v is None else str(v) for v in values[:limit]]}

        @reg.tool("find_features",
                  "Busca un texto (nombre de lugar, categoría…) en los campos de texto de las capas vectoriales, "
                  "tolerando acentos, mayúsculas y errores leves. Devuelve capa, campo, valor exacto y puntuación.",
                  [Param("text", "string", "texto a buscar, p. ej. 'Mexico'"),
                   Param("layer", "string", "limitar a esta capa", required=False),
                   Param("field", "string", "limitar a este campo", required=False)])
        def find_features(text, layer=None, field=None):
            layers = [self.resolve_layer(layer, vector=True)] if layer else [
                l for l in own_layers(self.project) if _is_vector(l)]
            found = {}
            truncated = []
            for lyr in layers:
                fields = [self._field(lyr, field)] if field else [
                    f.name() for f in lyr.fields() if f.typeName().lower() in
                    ("string", "text", "varchar", "char", "nvarchar", "character varying", "str")]
                if not fields:
                    continue
                req = QgsFeatureRequest()
                req.setFlags(_flag("NoGeometry"))
                req.setSubsetOfAttributes(fields, lyr.fields())
                for n, feat in enumerate(lyr.getFeatures(req)):
                    if n >= MAX_SCAN_FEATURES:
                        truncated.append(lyr.name())
                        break
                    for fname in fields:
                        val = feat[fname]
                        if not isinstance(val, str) or not val.strip():
                            continue
                        key = (lyr.id(), fname, val)
                        if key in found:
                            found[key]["count"] += 1
                            continue
                        score = similarity(text, val)
                        if score >= 0.75:
                            found[key] = {"layer": lyr.name(), "layer_id": lyr.id(), "field": fname,
                                          "value": val, "score": round(score, 3), "count": 1}
            matches = sorted(found.values(), key=lambda m: (-m["score"], m["layer"], m["field"]))[:10]
            result = {"query": text, "matches": matches}
            if truncated:
                result["warning"] = "Búsqueda parcial (primeras %d entidades) en: %s" % (
                    MAX_SCAN_FEATURES, ", ".join(truncated))
            return result

        @reg.tool("zoom_to_features", "Acerca el mapa a las entidades que cumplen el filtro.", target, risk=RISK_VIEW)
        def zoom_to_features(layer, field=None, values=None, expression=None):
            lyr = self.resolve_layer(layer, vector=True)
            expr = self.build_expression(lyr, field, values, expression)
            req = QgsFeatureRequest().setFilterExpression(expr)
            req.setNoAttributes()
            rect, n = None, 0
            for f in lyr.getFeatures(req):
                if not f.hasGeometry():
                    continue
                bb = f.geometry().boundingBox()
                if rect is None:
                    rect = bb
                else:
                    rect.combineExtentWith(bb)
                n += 1
            if not n:
                raise ToolError("Ninguna entidad de '%s' cumple %s." % (lyr.name(), expr))
            self._canvas_extent_for(lyr, rect)
            return {"message": "Mapa centrado en %d entidad(es) de '%s'." % (n, lyr.name()),
                    "features": n, "expression": expr}

        @reg.tool("select_features", "Selecciona (resalta) las entidades que cumplen el filtro.", target, risk=RISK_VIEW)
        def select_features(layer, field=None, values=None, expression=None):
            lyr = self.resolve_layer(layer, vector=True)
            expr = self.build_expression(lyr, field, values, expression)
            ids = self._feature_ids(lyr, expr)
            lyr.selectByIds(ids)
            return {"message": "%d entidad(es) seleccionadas en '%s'." % (len(ids), lyr.name()),
                    "selected": len(ids), "expression": expr}

        @reg.tool("color_features",
                  "Pinta de un color las entidades que cumplen el filtro, conservando el estilo del resto. Reversible.",
                  target + [Param("color", "string", "nombre de color en español o hex (#rrggbb)"),
                            Param("opacity", "number", "0 a 1", required=False, default=1.0)],
                  risk=RISK_EDIT)
        def color_features(layer, color, field=None, values=None, expression=None, opacity=1.0):
            lyr = self.resolve_layer(layer, vector=True)
            hexcolor = parse_color(color)
            if not hexcolor:
                raise ToolError("No reconozco el color '%s'. Usa un nombre (verde, rojo…) o #rrggbb." % color)
            expr = self.build_expression(lyr, field, values, expression)
            count = len(self._feature_ids(lyr, expr))
            if not count:
                raise ToolError("Ninguna entidad de '%s' cumple %s; no cambié el estilo." % (lyr.name(), expr))
            previous = lyr.renderer().clone()
            renderer = QgsRuleBasedRenderer.convertFromRenderer(lyr.renderer(), lyr)
            if renderer is None:
                raise ToolError("No puedo convertir el estilo actual de '%s' a reglas." % lyr.name())
            sym = QgsSymbol.defaultSymbol(lyr.geometryType())
            qcolor = QColor(hexcolor)
            sym.setColor(qcolor)
            sym.setOpacity(max(0.0, min(1.0, float(opacity))))
            label = "%s (%s)" % (", ".join(map(str, values)) if values else expr, color)
            # Al final: se dibuja encima del estilo existente.
            renderer.rootRule().appendChild(QgsRuleBasedRenderer.Rule(sym, 0, 0, expr, label))
            lyr.setRenderer(renderer)
            self._refresh(lyr)
            self._push_undo("estilo de '%s'" % lyr.name(),
                            lambda: (lyr.setRenderer(previous.clone()), self._refresh(lyr)))
            return {"message": "Pinté %d entidad(es) de '%s' con %s." % (count, lyr.name(), hexcolor),
                    "features": count, "expression": expr, "color": hexcolor}

        @reg.tool("set_layer_color", "Pinta TODA la capa de un color (todas sus entidades). Úsala sólo si piden la capa completa; "
                  "para un lugar/entidad usa color_features.",
                  [Param("layer", "string", "nombre o id de la capa vectorial"),
                   Param("color", "string", "nombre de color o hex"),
                   Param("opacity", "number", "0 a 1", required=False, default=1.0)], risk=RISK_EDIT)
        def set_layer_color(layer, color, opacity=1.0):
            from qgis.core import QgsSingleSymbolRenderer
            lyr = self.resolve_layer(layer, vector=True)
            hexcolor = parse_color(color)
            if not hexcolor:
                raise ToolError("No reconozco el color '%s'." % color)
            previous = lyr.renderer().clone()
            sym = QgsSymbol.defaultSymbol(lyr.geometryType())
            sym.setColor(QColor(hexcolor))
            sym.setOpacity(max(0.0, min(1.0, float(opacity))))
            lyr.setRenderer(QgsSingleSymbolRenderer(sym))
            lyr.setCustomProperty("owen_color", hexcolor)     # color pedido: design_map lo respeta
            self._refresh(lyr)
            self._push_undo("estilo de '%s'" % lyr.name(),
                            lambda: (lyr.setRenderer(previous.clone()), self._refresh(lyr)))
            return {"message": "Capa '%s' ahora en %s." % (lyr.name(), hexcolor)}

        @reg.tool("set_layer_filter",
                  "Filtra la capa para mostrar sólo las entidades que cumplen el filtro (no borra datos). "
                  "Para quitarlo usa clear_layer_filter.",
                  target, risk=RISK_EDIT)
        def set_layer_filter(layer, field=None, values=None, expression=None):
            lyr = self.resolve_layer(layer, vector=True)
            expr = self.build_expression(lyr, field, values, expression)
            previous = lyr.subsetString()
            if not lyr.setSubsetString(expr):
                raise ToolError("El proveedor de '%s' rechazó el filtro %s." % (lyr.name(), expr))
            self._push_undo("filtro de '%s'" % lyr.name(), lambda: lyr.setSubsetString(previous))
            return {"message": "Filtro aplicado a '%s': %d entidades visibles." % (lyr.name(), lyr.featureCount()),
                    "expression": expr}

        @reg.tool("clear_layer_filter", "Quita el filtro de una capa.",
                  [Param("layer", "string", "nombre o id de la capa vectorial")], risk=RISK_EDIT)
        def clear_layer_filter(layer):
            lyr = self.resolve_layer(layer, vector=True)
            previous = lyr.subsetString()
            lyr.setSubsetString("")
            self._push_undo("filtro de '%s'" % lyr.name(), lambda: lyr.setSubsetString(previous))
            return {"message": "Filtro quitado de '%s'." % lyr.name()}

        @reg.tool("set_layer_visibility", "Muestra u oculta una capa en el mapa.",
                  [Param("layer", "string", "nombre o id de la capa"),
                   Param("visible", "boolean", "true para mostrar")], risk=RISK_VIEW)
        def set_layer_visibility(layer, visible):
            lyr = self.resolve_layer(layer)
            node = self.project.layerTreeRoot().findLayer(lyr.id())
            if node is None:
                raise ToolError("La capa '%s' no está en el árbol de capas." % lyr.name())
            before = node.itemVisibilityChecked()
            node.setItemVisibilityChecked(bool(visible))
            lid = lyr.id()

            def back():
                again = self.project.layerTreeRoot().findLayer(lid)
                if again is not None:
                    again.setItemVisibilityChecked(before)
            if before != bool(visible):
                self._push_undo("visibilidad de '%s'" % lyr.name(), back)
            return {"message": "Capa '%s' %s." % (lyr.name(), "visible" if visible else "oculta")}

        @reg.tool("extract_to_new_layer",
                  "Crea una capa NUEVA (temporal) sólo con las entidades que cumplen el filtro. "
                  "La capa original no cambia.",
                  target + [Param("output_name", "string", "nombre de la capa nueva", required=False),
                            Param("only_selected", "boolean", "sólo las entidades seleccionadas (sin filtro)",
                                  required=False, default=False)],
                  risk=RISK_EDIT, aliases={"seleccionadas": "only_selected", "selected": "only_selected"})
        def extract_to_new_layer(layer, field=None, values=None, expression=None, output_name=None,
                                 only_selected=False):
            lyr = self.resolve_layer(layer, vector=True)
            if only_selected and not (field or values or expression):
                ids = lyr.selectedFeatureIds()
                if not ids:
                    raise ToolError("'%s' no tiene entidades seleccionadas; selecciónalas y vuelve a pedirlo."
                                    % lyr.name())
                out = lyr.materialize(QgsFeatureRequest().setFilterFids(ids))
                expr = "la selección"
            else:
                expr = self.build_expression(lyr, field, values, expression)
                out = lyr.materialize(QgsFeatureRequest().setFilterExpression(expr))
            if out is None or not out.featureCount():
                raise ToolError("Ninguna entidad de '%s' cumple %s; no creé la capa." % (lyr.name(), expr))
            out.setName(output_name or "%s (%s)" % (", ".join(map(str, values)) if values else
                                                    ("selección" if only_selected else "extracto"), lyr.name()))
            try:
                out.setRenderer(lyr.renderer().clone())
            except Exception:  # noqa: BLE001
                pass
            self.project.addMapLayer(out)
            self.mark_result(out)
            lid = out.id()
            self._push_undo("capa '%s'" % out.name(), lambda: self.project.removeMapLayer(lid))
            return {"message": "Creé la capa temporal '%s' con %d entidad(es); '%s' se mantiene igual."
                               % (out.name(), out.featureCount(), lyr.name()), "layer_id": lid}

        @reg.tool("undo_last_change", "Deshace el último cambio de estilo, filtro o capa creada por el asistente.",
                  risk=RISK_EDIT)
        def undo_last_change():
            if not self._undo:
                raise ToolError("No hay cambios del asistente que deshacer.")
            desc, restore = self._undo.pop()
            restore()
            return {"message": "Restaurado: %s." % desc}

    def mark_result(self, layer):
        self.result_ids.add(layer.id())
        self.result_order.append(layer.id())

    def _push_undo(self, desc, restore):
        from ..core import maps
        home = maps.active_id()

        def back():
            maps.focus(home)          # el cambio se hizo en ese mapa: sus capas sólo están en el proyecto con él activo
            restore()

        self._undo.append((desc, back if home else restore))
        del self._undo[:-30]
