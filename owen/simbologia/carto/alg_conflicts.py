"""Conflictos gráficos."""

from qgis.core import (
    QgsCoordinateTransform, QgsGeometry, QgsProcessing, QgsProcessingParameterField, QgsProcessingParameterMultipleLayers,
    QgsProcessingParameterVectorLayer, QgsProject, QgsProperty, QgsVectorLayer, QgsWkbTypes,
)

from ..compat import geometry_kind, is_null
from .alg_base import UNITS, Algorithm, make_fields, write
from .buildings import Barrier, Building, resolve_buildings
from .displacement import AUTO, ELASTIC, SOLID, Field, Road, propagate, resolve_roads, road_parts
from .footprint import Footprints, map_units_per_mm, to_map_units
from .geometry import as_multi
from .graphic_conflicts import detect
from ..i18n import tr

COPY = (tr("\n\nArcGIS cambia la capa original; aquí se crea una capa nueva con la misma simbología y la original no se toca."))


class _Conflicts(Algorithm):
    GROUP_ID, GROUP = "conflictos", tr("Conflictos gráficos")
    USES_SYMBOLS = True

    def postProcessAlgorithm(self, context, _feedback):  # noqa: N802
        output = getattr(self, "_output", None)
        if output is not None:
            self.style_output(self.apply_style(output, context))
        return {}

    def style_output(self, layer):
        """Ajustes a la simbología copiada."""

    def _project(self, parameters, context, feedback, layer):
        crs = self.calculation_crs(parameters, context, layer)
        if crs.isGeographic():
            raise ValueError(tr("El sistema de cálculo está en grados: usa un proyecto en metros o elige otro SRC de cálculo."))
        return crs, context.project() or QgsProject.instance()


def _hierarchy(value, required=False):
    """Jerarquía entera, o ``None`` si está vacía."""
    if is_null(value):
        if required:
            raise ValueError(tr("Hay caminos sin jerarquía: llena el campo (1 = más importante, 0 = no se mueve)."))
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(tr("La jerarquía «{value}» no es un número entero.").format(value=value)) from None
    if number < 0:
        raise ValueError(tr("La jerarquía no puede ser negativa."))
    return number


class DetectGraphicConflict(_Conflicts):
    ID, TITLE = "detectar_conflictos", tr("Detectar conflictos gráficos")
    TAGS = ("detect graphic conflict", "conflicto", "encimar", "traslape", tr("símbolos"))
    HELP = (tr("Marca con polígonos los lugares donde se enciman los símbolos de dos capas, o de una capa consigo misma, a la "
            "escala de referencia. Compara lo que se dibuja, no la geometría: corre la herramienta cuando la simbología "
            "ya esté terminada.\n\nCon una distancia mayor que cero también marca los símbolos que quedan demasiado cerca. "
            "La tolerancia de unión evita marcar las líneas de una misma capa donde se conectan; conviene que sea al "
            "menos la mitad del ancho de la línea.\n\nCada polígono guarda el identificador de las dos entidades."))

    def initAlgorithm(self, _config=None):  # noqa: N802
        kinds = [QgsProcessing.TypeVectorAnyGeometry]
        self.add(QgsProcessingParameterVectorLayer("INPUT", tr("Capa"), kinds))
        self.add(QgsProcessingParameterVectorLayer("CONFLICT", tr("Capa con la que puede haber conflicto (vacío = la misma)"), kinds, None, True))
        self.add_scale()
        self.add_number("DISTANCE", tr("Distancia mínima entre símbolos"), 0.0)
        self.add_options("DISTANCE_UNITS", tr("Unidades de la distancia"), UNITS)
        self.add_number("ALLOWANCE", tr("Tolerancia de unión de líneas"), 1.0)
        self.add_options("ALLOWANCE_UNITS", tr("Unidades de la tolerancia"), UNITS)
        self.add_calculation_crs()
        self.add_sink("OUTPUT", tr("Conflictos"), QgsProcessing.TypeVectorPolygon)

    def run_tool(self, parameters, context, feedback):
        layer = self.layer(parameters, "INPUT", context)
        other = self.parameterAsVectorLayer(parameters, "CONFLICT", context) or layer
        crs = self.calculation_crs(parameters, context, layer)
        self.warn_degrees(crs, feedback)
        scale = self.parameterAsDouble(parameters, "SCALE", context)

        def size(name):
            unit = self.option(parameters, name + "_UNITS", UNITS, context)
            return to_map_units(self.parameterAsDouble(parameters, name, context), unit, scale, crs)

        found = detect(layer, other, crs, scale, size("DISTANCE"), size("ALLOWANCE"), context.project(), feedback)
        first, second = f"FID_{layer.name()}", f"FID_{other.name()}"
        fields = make_fields((first, "LongLong"), (second + ("_1" if first == second else ""), "LongLong"))
        sink, output = self.sink(parameters, "OUTPUT", context, fields, QgsWkbTypes.MultiPolygon, crs)
        for fid, other_id, geometry in found:
            write(sink, geometry, [fid, other_id])
        feedback.pushInfo(tr("{found} conflictos a 1:{scale:g}.").format(found=len(found), scale=scale))
        return {"OUTPUT": output}


class ResolveRoadConflicts(_Conflicts):
    ID, TITLE = "resolver_caminos", tr("Resolver conflictos de caminos")
    TAGS = ("resolve road conflicts", "caminos", "carreteras", "separar", "desplazar")
    HELP = (tr("Separa los caminos casi paralelos cuyos símbolos se enciman a la escala de referencia. Se mueve el menos "
            "importante hasta dejar 0.3 mm libres; si los dos tienen la misma jerarquía, se mueven ambos hasta quedar "
            "orilla con orilla. Un extremo suelto que casi toca otro camino se recorta para dejar 0.5 mm. Los cruces "
            "siguen conectados.\n\nJerarquía: 1 es el más importante; 0 no se mueve. Las capas fijas (por ejemplo, vías "
            "de tren) tampoco se mueven, pero apartan a los caminos.\n\nLa capa de desplazamiento sirve para «Propagar "
            "desplazamiento».\n\nSin hacer: agrandar las glorietas y separar un camino de sí mismo.") + COPY)

    def initAlgorithm(self, _config=None):  # noqa: N802
        self.add(QgsProcessingParameterVectorLayer("INPUT", tr("Caminos"), [QgsProcessing.TypeVectorLine]))
        self.add(QgsProcessingParameterField("HIERARCHY", tr("Campo de jerarquía"), None, "INPUT", QgsProcessingParameterField.Numeric))
        self.add(QgsProcessingParameterMultipleLayers("FIXED", tr("Capas fijas"), QgsProcessing.TypeVectorLine, None, True))
        self.add_scale()
        self.add_calculation_crs()
        self.add_sink("OUTPUT", tr("Caminos separados"), QgsProcessing.TypeVectorLine)
        self.add_sink("DISPLACEMENT", tr("Desplazamiento"), QgsProcessing.TypeVectorPolygon, optional=True)

    def run_tool(self, parameters, context, feedback):
        layer = self.layer(parameters, "INPUT", context)
        crs, project = self._project(parameters, context, feedback, layer)
        scale = self.parameterAsDouble(parameters, "SCALE", context)
        field = layer.fields().lookupField(self.parameterAsString(parameters, "HIERARCHY", context))
        fixed = [other for other in self.parameterAsLayerList(parameters, "FIXED", context) or []
                 if isinstance(other, QgsVectorLayer) and other.id() != layer.id()]
        roads, owners, sources = [], [], list(layer.getFeatures())
        for source_layer, locked in [(layer, False)] + [(other, True) for other in fixed]:
            with Footprints(source_layer, scale, crs, project) as symbols:
                for number, source in enumerate(sources if not locked else source_layer.getFeatures()):
                    feature = symbols.project(source)
                    half = symbols.half_width(feature) if feature is not None else None
                    if half is None:
                        continue  # sin geometría o sin símbolo: no ocupa lugar
                    rank = 0 if locked else _hierarchy(source[field], required=True)
                    for part in road_parts(feature.geometry()):
                        roads.append(Road(part, rank, half))
                        owners.append(None if locked else number)
        result = resolve_roads(roads, map_units_per_mm(scale, crs), feedback)

        parts = {}
        for owner, road, line in zip(owners, roads, result.lines):
            if owner is not None:
                parts.setdefault(owner, []).append((line is not None, line or road.line))
        back = QgsCoordinateTransform(crs, layer.crs(), project)
        sink, output = self.sink(parameters, "OUTPUT", context, layer.fields(), QgsWkbTypes.multiType(
            QgsWkbTypes.flatType(layer.wkbType())), layer.crs())
        changed = 0
        for number, source in enumerate(sources):
            geometry = QgsGeometry(source.geometry())
            if any(moved for moved, _line in parts.get(number, [])):
                changed += 1
                geometry = as_multi([line for _moved, line in parts[number]])
                geometry.transform(back)
            elif not geometry.isEmpty():
                geometry = QgsGeometry(geometry)
                geometry.convertToMultiType()
            write(sink, geometry, source.attributes())
        results = {"OUTPUT": output}
        fields = make_fields(("FID_camino", "LongLong"), ("dx", "Double"), ("dy", "Double"), ("distancia", "Double"))
        sink, moves = self.sink(parameters, "DISPLACEMENT", context, fields, QgsWkbTypes.Polygon, crs, optional=True)
        if sink is not None:
            for number, shape, dx, dy in result.moves:
                write(sink, shape, [sources[owners[number]].id(), dx, dy, (dx * dx + dy * dy) ** 0.5])
            results["DISPLACEMENT"] = moves
        feedback.pushInfo(tr("{changed} caminos modificados.").format(changed=changed))
        left = sorted({sources[owners[number]].id() for number in result.remaining if owners[number] is not None})
        if left:
            shown = ", ".join(map(str, left[:20])) + ("…" if len(left) > 20 else "")
            feedback.pushWarning(tr("No hubo lugar para separar del todo {left} caminos (FID {shown}). Quita caminos menores o usa "
                                    "símbolos más angostos.").format(left=len(left), shown=shown))
        self.keep_style(layer)
        self._output = output
        return results


STYLES = [(AUTO, tr("Automático")), (SOLID, tr("Sólido (se mueve sin deformarse)")), (ELASTIC, tr("Elástico (cada vértice se ajusta)"))]


class PropagateDisplacement(_Conflicts):
    ID, TITLE = "propagar_desplazamiento", tr("Propagar desplazamiento")
    TAGS = ("propagate displacement", "desplazar", "edificios", "caminos")
    HELP = (tr("Mueve lo que está junto a los caminos igual que se movieron ellos, para conservar su relación. Usa la capa de "
            "desplazamiento de «Resolver conflictos de caminos». El efecto se apaga con la distancia.\n\nEn automático, "
            "los puntos y las formas de ángulos rectos se mueven sin deformarse, y lo demás se ajusta vértice por vértice."
            "\n\nNo resuelve conflictos y puede crear otros: revisa con «Detectar conflictos gráficos». El alcance del "
            "efecto en ArcGIS no está publicado; aquí son diez veces el mayor desplazamiento.") + COPY)

    def initAlgorithm(self, _config=None):  # noqa: N802
        self.add(QgsProcessingParameterVectorLayer("INPUT", tr("Capa que se va a ajustar"), [QgsProcessing.TypeVectorAnyGeometry]))
        self.add(QgsProcessingParameterVectorLayer("DISPLACEMENT", tr("Capa de desplazamiento"), [QgsProcessing.TypeVectorPolygon]))
        self.add_options("STYLE", tr("Tipo de ajuste"), STYLES)
        self.add_number("REACH", tr("Alcance, en unidades de la capa de desplazamiento (0 = automático)"), 0.0, advanced=True)
        self.add_sink("OUTPUT", tr("Capa ajustada"))

    def run_tool(self, parameters, context, feedback):
        layer, moves = self.layer(parameters, "INPUT", context), self.layer(parameters, "DISPLACEMENT", context)
        columns = [moves.fields().lookupField(name) for name in ("dx", "dy")]
        if min(columns) < 0:
            raise ValueError(tr("La capa de desplazamiento no tiene los campos «dx» y «dy»: usa la que crea «Resolver "
                             "conflictos de caminos»."))
        field = Field([(QgsGeometry(f.geometry()), float(f[columns[0]]), float(f[columns[1]]))
                       for f in moves.getFeatures() if f.hasGeometry()],
                      self.parameterAsDouble(parameters, "REACH", context))
        project = context.project() or QgsProject.instance()
        go, back = (QgsCoordinateTransform(a, b, project) for a, b in ((layer.crs(), moves.crs()), (moves.crs(), layer.crs())))
        style, kind = self.option(parameters, "STYLE", STYLES, context), geometry_kind(layer)
        sink, output = self.sink(parameters, "OUTPUT", context, layer.fields(), layer.wkbType(), layer.crs())
        count, total = 0, max(1, layer.featureCount())
        for number, source in enumerate(layer.getFeatures()):
            if feedback.isCanceled():
                break
            feedback.setProgress(100 * number / total)
            geometry = QgsGeometry(source.geometry())
            if not geometry.isEmpty():
                before = QgsGeometry(geometry)
                before.transform(go)
                after = propagate(before, kind, field, style)
                if not after.equals(before):
                    count += 1
                    after.transform(back)
                    geometry = after
            write(sink, geometry, source.attributes())
        feedback.pushInfo(tr("{count} entidades ajustadas.").format(count=count))
        self.keep_style(layer)
        self._output = output
        return {"OUTPUT": output}


class ResolveBuildingConflicts(_Conflicts):
    ID, TITLE = "resolver_edificios", tr("Resolver conflictos de edificios")
    TAGS = ("resolve building conflicts", "edificios", "construcciones", "ocultar", "separar")
    HELP = (tr("Acomoda edificios (polígonos o puntos) para que sus símbolos no se encimen a la escala de referencia: agranda "
            "los polígonos más pequeños que el mínimo, los separa entre sí y de las barreras, y marca los que no caben con "
            "oculto = 1. La capa de salida solo dibuja los visibles; no se borra ninguno.\n\nSeparación de la barrera: vacía, "
            "solo se corrigen los encimados; 0, los cercanos se pegan a su orilla; mayor que 0, se apartan esa distancia."
            "\n\nJerarquía opcional: 1 es el más importante, los números mayores se mueven y ocultan primero, y 0 siempre "
            "queda visible. Sin ella, manda el tamaño.\n\nEn capas de puntos el giro queda en el campo «angulo», y la salida "
            "lo usa para rotar el símbolo. Los edificios que ya están encima de una barrera no se sacan de ella.") + COPY)

    def initAlgorithm(self, _config=None):  # noqa: N802
        self.add(QgsProcessingParameterVectorLayer("INPUT", tr("Edificios"), [QgsProcessing.TypeVectorPoint, QgsProcessing.TypeVectorPolygon]))
        self.add(QgsProcessingParameterMultipleLayers("BARRIERS", tr("Barreras (caminos, ríos…)"), QgsProcessing.TypeVectorAnyGeometry))
        self.add_options("ORIENT", tr("Alinear los edificios pequeños con la barrera"), [(False, tr("No")), (True, tr("Sí"))])
        self.add_number("BARRIER_GAP", tr("Separación de la barrera (vacío = no aplicar)"), None, optional=True)
        self.add_number("BUILDING_GAP", tr("Separación entre edificios"), 0.2)
        self.add_number("MIN_SIZE", tr("Tamaño mínimo del edificio"), 0.0)
        self.add_options("SIZE_UNITS", tr("Unidades de las separaciones y del tamaño"), UNITS, 1)
        self.add(QgsProcessingParameterField("HIERARCHY", tr("Campo de jerarquía"), None, "INPUT",
                                             QgsProcessingParameterField.Numeric, False, True))
        self.add_scale()
        self.add_calculation_crs()
        self.add_sink("OUTPUT", tr("Edificios acomodados"))

    def run_tool(self, parameters, context, feedback):
        layer = self.layer(parameters, "INPUT", context)
        crs, project = self._project(parameters, context, feedback, layer)
        scale = self.parameterAsDouble(parameters, "SCALE", context)
        unit = self.option(parameters, "SIZE_UNITS", UNITS, context)

        def size(name):
            return to_map_units(self.parameterAsDouble(parameters, name, context), unit, scale, crs)

        barrier_gap = None if parameters.get("BARRIER_GAP") is None else size("BARRIER_GAP")
        orient = bool(self.parameterAsEnum(parameters, "ORIENT", context))
        barriers = []
        for other in self.parameterAsLayerList(parameters, "BARRIERS", context) or []:
            kind = geometry_kind(other) if isinstance(other, QgsVectorLayer) else None
            if kind not in ("line", "polygon"):
                raise ValueError(tr("La barrera «{name}» debe ser de líneas o polígonos.").format(name=other.name()))
            with Footprints(other, scale, crs, project) as symbols:
                for source in other.getFeatures():
                    feature = symbols.project(source)
                    if feature is None:
                        continue
                    if kind == "line":
                        half = symbols.half_width(feature)
                    else:
                        shape = symbols.shape(feature)
                        half = None if shape is None else max(
                            0.0, (shape.boundingBox().width() - feature.geometry().boundingBox().width()) / 2)
                    if half is not None:
                        barriers.append(Barrier(feature.geometry(), half, orient, barrier_gap))
        if not barriers:
            raise ValueError(tr("Las barreras no tienen entidades visibles."))

        name = self.parameterAsString(parameters, "HIERARCHY", context)
        column = layer.fields().lookupField(name) if name else -1
        is_point = geometry_kind(layer) == "point"
        sources, buildings = list(layer.getFeatures()), {}
        with Footprints(layer, scale, crs, project) as symbols:
            for number, source in enumerate(sources):
                feature = symbols.project(source)
                shape = symbols.shape(feature) if feature is not None else None
                if shape is None:
                    continue
                geometry = QgsGeometry(feature.geometry())
                if is_point and geometry.isMultipart():
                    if geometry.constGet().numGeometries() > 1:
                        raise ValueError(tr("La capa tiene multipuntos: conviértela antes a partes sencillas."))
                    geometry.convertToSingleType()
                rank = _hierarchy(source[column]) if column >= 0 else None
                buildings[number] = Building(geometry, shape, rank, is_point)
        left = resolve_buildings(list(buildings.values()), barriers, size("BUILDING_GAP"), size("MIN_SIZE"), feedback)

        fields = make_fields(("oculto", "Int"), ("angulo", "Double"), base=layer.fields())
        back = QgsCoordinateTransform(crs, layer.crs(), project)
        flat = QgsWkbTypes.flatType(layer.wkbType())
        sink, output = self.sink(parameters, "OUTPUT", context, fields, flat, layer.crs())
        for number, source in enumerate(sources):
            building = buildings.get(number)
            geometry, hidden, angle = source.geometry(), 0, 0.0
            if building is not None:
                geometry = QgsGeometry(building.geometry)
                geometry.transform(back)
                if QgsWkbTypes.isMultiType(flat):
                    geometry.convertToMultiType()
                hidden, angle = int(building.hidden), round(-building.angle % 360, 2)
            write(sink, geometry, source.attributes() + [hidden, angle])
        hidden = sum(building.hidden for building in buildings.values())
        feedback.pushInfo(tr("{hidden} de {sources} edificios quedaron ocultos.").format(hidden=hidden, sources=len(sources)))
        if left:
            feedback.pushWarning(tr("{left} edificios con jerarquía 0 siguen en conflicto: no caben y no se pueden ocultar.").format(left=left))
        self.keep_style(layer)
        self._is_point, self._output = is_point, output
        return {"OUTPUT": output}

    def style_output(self, layer):
        if layer is None:
            return
        layer.setSubsetString('"oculto" = 0')
        renderer = layer.renderer()
        if not self._is_point or renderer is None:
            return
        from qgis.core import QgsRenderContext

        for symbol in renderer.symbols(QgsRenderContext()):
            current = symbol.dataDefinedAngle()
            base = f"({current.asExpression()})" if current.isActive() else f"{symbol.angle()}"
            symbol.setDataDefinedAngle(QgsProperty.fromExpression(f'coalesce({base}, 0) + coalesce("angulo", 0)'))
