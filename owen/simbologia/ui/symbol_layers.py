"""Pestañas *Capas* y *Estructura* del formato de símbolo, con las secciones y los botones de ArcGIS Pro.

Las dos trabajan sobre copias de cada capa (``core.layer_edit``): ningún control guarda una capa, solo su posición.
"""

from collections import namedtuple

from qgis.PyQt.QtCore import QPointF, QSize, Qt, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QComboBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QCheckBox, QMenu, QPushButton, QToolButton, QVBoxLayout, QWidget,
)
from qgis.core import (
    Qgis, QgsEllipseSymbolLayer, QgsFillSymbol, QgsLineSymbolLayer, QgsMarkerSymbolLayer, QgsSimpleFillSymbolLayer, QgsSimpleLineSymbolLayer,
    QgsSimpleMarkerSymbolLayerBase, QgsSymbolLayerUtils, QgsTemplatedLineSymbolLayerBase, QgsUnitTypes,
)
from qgis.gui import QgsColorButton, QgsDoubleSpinBox

from ..core import layer_edit
from . import theme
from .class_view import Section
from .panel_effects import EFFECTS
from ..compat import replace_layer
from ..i18n import tr

CONTROL_WIDTH = 96
SWATCH = QSize(58, 28)

#: Un control: ``kind`` es número, color, opción, casilla, texto o símbolo; ``read(capa)`` y ``write(capa, valor)``.
Field = namedtuple("Field", "label kind read write options")


def number(label, read, write, unit=None, low=0.0, high=1000.0, decimals=2):
    """``unit=None`` usa la unidad de la capa."""
    return Field(label, "number", read, write, (unit, low, high, decimals))


def color(label, read, write):
    return Field(label, "color", read, write, None)


def choice(label, options, read, write):
    return Field(label, "choice", read, write, options)


CAPS = [(tr("Recto"), Qt.PenCapStyle.FlatCap), (tr("Redondeado"), Qt.PenCapStyle.RoundCap), (tr("Cuadrado"), Qt.PenCapStyle.SquareCap)]
JOINS = [(tr("Ángulo"), Qt.PenJoinStyle.MiterJoin), (tr("Redondeado"), Qt.PenJoinStyle.RoundJoin), (tr("Biselado"), Qt.PenJoinStyle.BevelJoin)]
PENS = [(tr("Continuo"), Qt.PenStyle.SolidLine), (tr("Guiones"), Qt.PenStyle.DashLine), (tr("Puntos"), Qt.PenStyle.DotLine),
        (tr("Guion y punto"), Qt.PenStyle.DashDotLine), (tr("Guion y 2 puntos"), Qt.PenStyle.DashDotDotLine), (tr("Sin línea"), Qt.PenStyle.NoPen)]
BRUSHES = [(tr("Sólido"), Qt.BrushStyle.SolidPattern), (tr("Horizontal"), Qt.BrushStyle.HorPattern), (tr("Vertical"), Qt.BrushStyle.VerPattern),
           (tr("Cruzado"), Qt.BrushStyle.CrossPattern), (tr("Diagonal /"), Qt.BrushStyle.BDiagPattern), (tr("Diagonal \\"), Qt.BrushStyle.FDiagPattern),
           (tr("Diagonal cruzado"), Qt.BrushStyle.DiagCrossPattern), (tr("Puntos densos"), Qt.BrushStyle.Dense2Pattern),
           (tr("Puntos medios"), Qt.BrushStyle.Dense4Pattern), (tr("Puntos ralos"), Qt.BrushStyle.Dense6Pattern), (tr("Sin relleno"), Qt.BrushStyle.NoBrush)]
SHAPES = {"circle": tr("Círculo"), "square": tr("Cuadrado"), "diamond": tr("Rombo"), "triangle": tr("Triángulo"), "equilateral_triangle": tr("Triángulo equilátero"),
          "pentagon": tr("Pentágono"), "hexagon": tr("Hexágono"), "octagon": tr("Octágono"), "star": tr("Estrella"), "regular_star": tr("Estrella regular"),
          "cross": tr("Cruz"), "cross_fill": tr("Cruz gruesa"), "cross2": tr("Equis"), "arrow": tr("Flecha"), "line": tr("Línea"), "rectangle": tr("Rectángulo"),
          "filled_arrowhead": tr("Punta de flecha"), "arrowhead": tr("Punta abierta"), "semi_circle": tr("Semicírculo"), "quarter_circle": tr("Cuarto de círculo"),
          "third_circle": tr("Tercio de círculo"), "right_half_triangle": tr("Medio triángulo derecho"), "left_half_triangle": tr("Medio triángulo izquierdo"), "diagonal_half_square": tr("Medio cuadrado diagonal"), "half_square": tr("Medio cuadrado")}
PLACEMENTS = [(tr("A lo largo de la línea"), "Interval"), (tr("En los vértices"), "Vertex"), (tr("Al inicio"), "FirstVertex"), (tr("Al final"), "LastVertex"),
              (tr("En el centro"), "CentralPoint"), (tr("En cada tramo"), "SegmentCenter")]


#: Partes de un símbolo: van con sangría debajo de él.
INDENTED = {tr("Color del contorno"), tr("Ancho del contorno"), tr("Ancho de línea")}


def dash_text(layer):
    return " ".join(f"{value:g}" for value in layer.customDashVector()) if layer.useCustomDashPattern() else ""


def set_dash(layer, text):
    """Plantilla «guion hueco guion hueco…»; vacía, línea continua. Lanza ``ValueError`` si no son números."""
    values = [float(part) for part in text.replace(",", ".").replace(";", " ").split()]
    if any(value < 0 for value in values) or (values and not any(values)):
        raise ValueError(tr("los largos deben ser positivos"))
    if len(values) % 2:
        values.append(values[-1])
    if values:
        layer.setCustomDashVector(values)
    layer.setUseCustomDashPattern(bool(values))


def _shapes(owner=QgsSimpleMarkerSymbolLayerBase):
    """``owner``: la clase que lee los nombres; el marcador elíptico tiene su propia lista de formas."""
    found = [(title, owner.decodeShape(name)) for name, title in SHAPES.items()]
    return sorted(((title, shape) for title, (shape, known) in found if known), key=lambda pair: pair[0])


def _placements():
    return [(title, getattr(Qgis.MarkerLinePlacement, name)) for title, name in PLACEMENTS]


def _placement(layer):
    """La primera colocación activa (QGIS admite varias a la vez)."""
    active = layer.placements()
    return next((value for _title, value in _placements() if active & value), None)


def _marker_enum(family, name):
    """``VerticalAnchorPoint`` y ``HorizontalAnchorPoint`` pasaron a ``Qgis`` en las versiones nuevas."""
    container = getattr(Qgis, family, None) or getattr(QgsMarkerSymbolLayer, family)
    return getattr(container, name) if hasattr(container, name) else getattr(QgsMarkerSymbolLayer, name)


def _anchors():
    rows = (("Top", tr("Superior")), ("VCenter", tr("Centro")), ("Bottom", tr("Inferior")))
    columns = (("Left", "izquierda"), ("HCenter", ""), ("Right", "derecha"))
    return [(f"{row} {column}".strip(), (_marker_enum("VerticalAnchorPoint", vertical), _marker_enum("HorizontalAnchorPoint", horizontal)))
            for vertical, row in rows for horizontal, column in columns]


def _set_anchor(layer, value):
    layer.setVerticalAnchorPoint(value[0])
    layer.setHorizontalAnchorPoint(value[1])


def _nested_layer(layer):
    """La única capa del símbolo de adentro (marcador en trama o en la línea); ``None`` si hay que editarlo aparte."""
    symbol = layer.subSymbol()
    if symbol is None or symbol.symbolLayerCount() != 1:
        return None
    inner = symbol.symbolLayer(0).clone()
    return inner if isinstance(inner, QgsMarkerSymbolLayer) and sections_for(inner) else None


def _inside(field, unit):
    """El mismo control, pero sobre la capa del símbolo de adentro."""
    def read(layer):
        symbol = layer.subSymbol()
        return field.read(symbol.symbolLayer(0))

    def write(layer, value):
        symbol = layer.subSymbol().clone()
        inner = symbol.symbolLayer(0).clone()
        field.write(inner, value)
        symbol.changeSymbolLayer(0, inner)
        layer.setSubSymbol(symbol)

    options = (field.options[0] or unit, *field.options[1:]) if field.kind == "number" and field.options[0] is None else field.options
    return Field(field.label, field.kind, read, write, options)


def _with_marker(layer, placement):
    """ArcGIS Pro muestra juntas las secciones del marcador y, al final, su ubicación en la línea o en el polígono."""
    place = (tr("Ubicación de marcador"), True, placement)
    whole = Field(tr("Símbolo"), "symbol", None, None, None)
    inner = _nested_layer(layer)
    if inner is None:
        return [(tr("Apariencia"), True, [whole, color(tr("Color"), lambda x: x.color(), lambda x, v: x.setColor(v))]), place]
    unit = QgsUnitTypes.toAbbreviatedString(inner.outputUnit())
    sections = [(title, opened, [_inside(field, unit) for field in fields]) for title, opened, fields in _marker_sections(inner)]
    sections[0][2].insert(0, whole)
    return [*sections, place]


def _arrow_sections():
    return [(tr("Apariencia"), True, [
        color(tr("Color"), lambda x: x.color(), lambda x, v: x.setColor(v)),
        number(tr("Ancho"), lambda x: x.arrowWidth(), lambda x, v: x.setArrowWidth(v)),
        number(tr("Ancho inicial"), lambda x: x.arrowStartWidth(), lambda x, v: x.setArrowStartWidth(v)),
        number(tr("Largo de la punta"), lambda x: x.headLength(), lambda x, v: x.setHeadLength(v)),
        number(tr("Ancho de la punta"), lambda x: x.headThickness(), lambda x, v: x.setHeadThickness(v))])]


def _line_sections(layer):
    if layer.layerType() == "ArrowLine":
        return _arrow_sections()
    # En ArcGIS Pro el desplazamiento positivo va a la izquierda de la línea; en QGIS, a la derecha.
    offset = number(tr("Desplazamiento"), lambda x: -x.offset(), lambda x, v: x.setOffset(-v), low=-1000.0)
    if isinstance(layer, QgsTemplatedLineSymbolLayerBase):
        placement = [
            choice(tr("Ubicación"), _placements(), _placement, lambda x, v: x.setPlacements(v)),
            number(tr("Separación"), lambda x: x.interval(), lambda x, v: x.setInterval(v), low=0.01),
            number(tr("Desplazar a lo largo de la línea"), lambda x: x.offsetAlongLine(), lambda x, v: x.setOffsetAlongLine(v)),
            number(tr("Desplazamiento perpendicular"), offset.read, offset.write, low=-1000.0),
            Field(tr("Ángulo a la línea"), "check", lambda x: x.rotateSymbols(), lambda x, v: x.setRotateSymbols(v), None)]
        if layer.layerType() == "MarkerLine":
            return _with_marker(layer, placement)
        return [(tr("Apariencia"), True, [Field(tr("Símbolo"), "symbol", None, None, None),
                                      color(tr("Color"), lambda x: x.color(), lambda x, v: x.setColor(v))]),
                (tr("Ubicación"), True, placement)]
    sections = [(tr("Apariencia"), True, [color(tr("Color"), lambda x: x.color(), lambda x, v: x.setColor(v)),
                                      number(tr("Ancho"), lambda x: x.width(), lambda x, v: x.setWidth(v))]),
                (tr("Efecto Desplazamiento"), False, [offset])]
    if isinstance(layer, QgsSimpleLineSymbolLayer):
        dashes = [choice(tr("Tipo de guión"), PENS, lambda x: x.penStyle(), lambda x, v: x.setPenStyle(v)),
                  Field(tr("Plantilla de guiones"), "text", dash_text, set_dash, tr("Largo del guion y del hueco, separados por espacios: 5 2"))]
        if hasattr(layer, "setDashPatternOffset"):
            dashes += [number(tr("Desplazar a lo largo de la línea"), lambda x: x.dashPatternOffset(), lambda x, v: x.setDashPatternOffset(v), low=-1000.0),
                       Field(tr("Ajustar en los finales de la línea"), "check", lambda x: x.alignDashPattern(), lambda x, v: x.setAlignDashPattern(v), None)]
        sections.append((tr("Efecto Guión"), False, dashes))
        sections.append((tr("Tope y uniones"), False, [
            choice(tr("Tipo de tope"), CAPS, lambda x: x.penCapStyle(), lambda x, v: x.setPenCapStyle(v)),
            choice(tr("Tipo de unión"), JOINS, lambda x: x.penJoinStyle(), lambda x, v: x.setPenJoinStyle(v))]))
    return sections


def _marker_sections(layer):
    appearance, sections = [], []
    if hasattr(layer, "setShape") and hasattr(layer, "shape"):
        appearance.append(choice(tr("Forma"), _shapes(QgsEllipseSymbolLayer if layer.layerType() == "EllipseMarker" else QgsSimpleMarkerSymbolLayerBase),
                                  lambda x: x.shape(), lambda x, v: x.setShape(v)))
    appearance.append(color(tr("Color"), lambda x: x.color(), lambda x, v: x.setColor(v)))
    if layer.layerType() in ("SimpleMarker", "SvgMarker", "EllipseMarker", "FontMarker"):
        appearance.append(color(tr("Color del contorno"), lambda x: x.strokeColor(), lambda x, v: x.setStrokeColor(v)))
        appearance.append(number(tr("Ancho del contorno"), lambda x: x.strokeWidth(), lambda x, v: x.setStrokeWidth(v)))
    appearance.append(number(tr("Tamaño"), lambda x: x.size(), lambda x, v: x.setSize(v)))
    sections.append((tr("Apariencia"), True, appearance))
    sections.append((tr("Posición"), False, [
        choice(tr("Punto de anclaje"), _anchors(), lambda x: (x.verticalAnchorPoint(), x.horizontalAnchorPoint()), _set_anchor)]))
    # Los ángulos de ArcGIS Pro van en sentido antihorario; los de QGIS, horario.
    sections.append((tr("Rotación"), False, [number(tr("Ángulo"), lambda x: -x.angle(), lambda x, v: x.setAngle(-v), "°", -360, 360, 1)]))
    sections.append((tr("Distancia de desplazamiento"), False, [
        number(tr("Desplazamiento X"), lambda x: x.offset().x(), lambda x, v: x.setOffset(QPointF(v, x.offset().y())), low=-1000.0),
        number(tr("Desplazamiento Y"), lambda x: -x.offset().y(), lambda x, v: x.setOffset(QPointF(x.offset().x(), -v)), low=-1000.0)]))
    return sections


def _hatch_width(layer, value):
    symbol = layer.subSymbol().clone()
    symbol.setWidth(value)
    layer.setSubSymbol(symbol)


def _pattern_sections(layer):
    """Marcador que rellena el polígono."""
    placement = [
        number(tr("Paso X"), lambda x: x.distanceX(), lambda x, v: x.setDistanceX(v), low=0.01),
        number(tr("Paso Y"), lambda x: x.distanceY(), lambda x, v: x.setDistanceY(v), low=0.01),
        number(tr("Ángulo de cuadrícula"), lambda x: -x.angle(), lambda x, v: x.setAngle(-v), "°", -360, 360, 1),
        Field(tr("Cambiar las filas impares"), "check", lambda x: x.displacementX() != 0,
              lambda x, v: x.setDisplacementX(x.distanceX() / 2 if v else 0), None),
        number(tr("Desplazamiento X"), lambda x: x.offsetX(), lambda x, v: x.setOffsetX(v), low=-1000.0),
        number(tr("Desplazamiento Y"), lambda x: x.offsetY(), lambda x, v: x.setOffsetY(v), low=-1000.0)]
    modes = getattr(Qgis, "MarkerClipMode", None)
    if modes is not None:
        placement.insert(0, choice(tr("Recorte"), [
            (tr("Recortar en el límite"), modes.Shape), (tr("Con el centro adentro"), modes.CentroidWithin),
            (tr("Solo marcadores enteros"), modes.CompletelyWithin), (tr("Sin recorte"), modes.NoClipping)],
            lambda x: x.clipMode(), lambda x, v: x.setClipMode(v)))
    return _with_marker(layer, placement)


def _fill_sections(layer):
    kind = layer.layerType()
    plain = color(tr("Color"), lambda x: x.color(), lambda x, v: x.setColor(v))
    if isinstance(layer, QgsSimpleFillSymbolLayer):
        outlined = layer.strokeStyle() != Qt.PenStyle.NoPen
        return [(tr("Apariencia"), True, [plain, choice(tr("Patrón"), BRUSHES, lambda x: x.brushStyle(), lambda x, v: x.setBrushStyle(v))]),
                (tr("Contorno"), outlined, [
                    color(tr("Color"), lambda x: x.strokeColor(), lambda x, v: x.setStrokeColor(v)),
                    number(tr("Ancho"), lambda x: x.strokeWidth(), lambda x, v: x.setStrokeWidth(v)),
                    choice(tr("Tipo de guión"), PENS, lambda x: x.strokeStyle(), lambda x, v: x.setStrokeStyle(v)),
                    choice(tr("Tipo de unión"), JOINS, lambda x: x.penJoinStyle(), lambda x, v: x.setPenJoinStyle(v))])]
    colors = Field(tr("Colores"), "colors", lambda x: (x.color(), x.color2()), lambda x, v: (x.setColor(v[0]), x.setColor2(v[1])), None)
    if kind == "GradientFill":
        types = Qgis.GradientType
        return [(tr("Apariencia"), True, [colors]), (tr("Patrón"), True, [
            choice(tr("Dirección"), [(tr("Lineal"), types.Linear), (tr("Circular"), types.Radial), (tr("Cónica"), types.Conical)],
                   lambda x: x.gradientType(), lambda x, v: x.setGradientType(v)),
            number(tr("Ángulo"), lambda x: -x.angle(), lambda x, v: x.setAngle(-v), "°", -360, 360, 1)])]
    if kind == "ShapeburstFill":
        return [(tr("Apariencia"), True, [colors]), (tr("Patrón"), True, [
            choice(tr("Extensión"), [(tr("Toda la forma"), True), (tr("Absoluto"), False)], lambda x: x.useWholeShape(), lambda x, v: x.setUseWholeShape(v)),
            number(tr("Tamaño"), lambda x: x.maxDistance(), lambda x, v: x.setMaxDistance(v))])]
    if kind == "LinePatternFill":
        line = layer.subSymbol()
        unit = QgsUnitTypes.toAbbreviatedString(line.outputUnit())
        return [(tr("Apariencia"), True, [Field(tr("Símbolo de línea tramada"), "symbol", None, None, None), plain,
                                      number(tr("Ancho de línea"), lambda x: x.subSymbol().width(), _hatch_width, unit)]),
                (tr("Patrón"), True, [
                    number(tr("Ángulo"), lambda x: x.lineAngle(), lambda x, v: x.setLineAngle(v), "°", -360, 360, 1),
                    number(tr("Separación"), lambda x: x.distance(), lambda x, v: x.setDistance(v), low=0.01),
                    number(tr("Desplazamiento"), lambda x: x.offset(), lambda x, v: x.setOffset(v), low=-1000.0)])]
    if kind == "PointPatternFill":
        return _pattern_sections(layer)
    if kind == "RandomMarkerFill":
        return _with_marker(layer, [
            number(tr("Marcadores"), lambda x: x.pointCount(), lambda x, v: x.setPointCount(int(v)), "", 0, 100000, 0),
            number(tr("Valor de inicialización"), lambda x: x.seed(), lambda x, v: x.setSeed(int(v)), "", 0, 100000, 0)])
    if kind == "CentroidFill":
        return _with_marker(layer, [
            Field(tr("Dentro del polígono"), "check", lambda x: x.pointOnSurface(), lambda x, v: x.setPointOnSurface(v), None),
            Field(tr("En cada parte"), "check", lambda x: x.pointOnAllParts(), lambda x, v: x.setPointOnAllParts(v), None)])
    return []


def sections_for(layer):
    """``[(título, abierta, [Field])]`` de una capa; vacío si solo la puede editar QGIS."""
    if layer.layerType() in ("GeometryGenerator", "VectorField", "MaskMarker", "LinearReferencing"):
        return []
    if isinstance(layer, QgsLineSymbolLayer):
        return _line_sections(layer)
    if isinstance(layer, QgsMarkerSymbolLayer):
        return _marker_sections(layer)
    return _fill_sections(layer)


def effect_name(effect):
    for name, kind, _params in EFFECTS:
        if kind == effect.get("type"):
            return name.split(" (")[0]
    return str(effect.get("type", "")).replace("CIMGeometricEffect", "")


def native_effects(layer):
    """``[(nombre, quitar)]`` de los efectos que QGIS guarda como propiedades de la línea."""
    found = []
    if isinstance(layer, QgsLineSymbolLayer) and layer.offset():
        found.append((tr("Desplazamiento"), lambda x: x.setOffset(0)))
    if isinstance(layer, QgsSimpleLineSymbolLayer) and layer.useCustomDashPattern():
        found.append((tr("Guión"), lambda x: x.setUseCustomDashPattern(False)))
    return found


# -- controles -----------------------------------------------------------------------------

def spin_box(value, unit, low=0.0, high=1000.0, decimals=2):
    spin = QgsDoubleSpinBox()
    spin.setDecimals(decimals)
    spin.setRange(low, high)
    spin.setValue(value)
    spin.setShowClearButton(False)
    spin.setKeyboardTracking(False)
    spin.setSuffix(f" {unit}" if unit else "")
    spin.setFixedWidth(CONTROL_WIDTH)
    return spin


def color_button(value, on_change):
    button = QgsColorButton()
    button.setAllowOpacity(True)
    button.setColor(value)
    button.setFixedSize(42, 28)
    button.colorChanged.connect(on_change)
    return button


def form_row(form, label, control, indented=False):
    """Nombre a la izquierda y control pegado a la derecha, como en ArcGIS Pro; una casilla lleva su propio nombre."""
    if isinstance(control, QCheckBox):
        control.setText(label)
        form.addRow(control)
        return control
    row = QHBoxLayout()
    row.setContentsMargins(8 if indented else 0, 1, 0, 1)
    text = QLabel(label)
    text.setWordWrap(True)
    row.addWidget(text, 1)
    row.addWidget(control, 0, Qt.AlignmentFlag.AlignRight)
    form.addRow(row)
    return control


def section(layout, title, opened=True):
    box = Section(title, not opened)
    form = QFormLayout()
    form.setContentsMargins(16, 0, 0, 4)
    form.setVerticalSpacing(3)
    box.body.setLayout(form)
    layout.addWidget(box)
    return box, form


def flat_button(icon, tip, on_click):
    button = QToolButton()
    button.setIcon(theme.icon(icon))
    button.setIconSize(QSize(16, 16))
    button.setAutoRaise(True)
    button.setToolTip(tip)
    if on_click is not None:
        button.clicked.connect(lambda *_: on_click())
    return button


def swatch(layer, symbol_type):
    unit = getattr(QgsUnitTypes, "RenderUnit", QgsUnitTypes).RenderMillimeters
    label = QLabel()
    label.setFixedSize(SWATCH)
    label.setPixmap(QgsSymbolLayerUtils.symbolLayerPreviewIcon(layer, unit, SWATCH, parentSymbolType=symbol_type).pixmap(SWATCH))
    return label


class LayerRow(QFrame):
    """Una capa en la pestaña Capas: casilla, muestra, tipo y candado de color."""

    selected = pyqtSignal(int)

    def __init__(self, page, index):
        super().__init__()
        self.page, self.index = page, index
        self.setObjectName("fila")
        layer, _effects = layer_edit.unwrap(page.symbol.symbolLayer(index))
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 4, 6, 4)
        row.setSpacing(6)
        self.check = QCheckBox()
        self.check.setChecked(layer.enabled())
        self.check.setToolTip(tr("Dibujar esta capa"))
        self.check.toggled.connect(lambda on: page.edit(index, lambda x, _e: x.setEnabled(on)))
        row.addWidget(self.check)
        self.sample = swatch(layer, page.symbol.type())
        row.addWidget(self.sample)
        self.kind = QComboBox()
        self.kind.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.kind.setMinimumContentsLength(12)
        for group, kinds in layer_edit.layer_types(page.symbol):
            if self.kind.count():
                self.kind.insertSeparator(self.kind.count())
            for kind in kinds:
                self.kind.addItem(layer_edit.type_name(kind), kind)
        if self.kind.findData(layer.layerType()) < 0:
            self.kind.addItem(layer_edit.type_name(layer.layerType()), layer.layerType())
        self.kind.setCurrentIndex(self.kind.findData(layer.layerType()))
        self.kind.setToolTip(tr("Tipo de capa"))
        self.kind.activated.connect(lambda _i: page.change_type(index, self.kind.currentData()))
        row.addWidget(self.kind, 1)
        self.lock = flat_button("candado_abierto", "", None)
        self.lock.setCheckable(True)
        self.lock.setIconSize(QSize(20, 20))
        self.lock.setChecked(layer.isLocked())
        self.lock.toggled.connect(self._on_lock)
        self._show_lock(layer.isLocked())
        row.addWidget(self.lock)

    def _show_lock(self, locked):
        self.lock.setIcon(theme.icon("candado_cerrado" if locked else "candado_abierto"))
        self.lock.setToolTip(tr("Color bloqueado: no cambia con la clase ni con la rampa") if locked else tr("Bloquear el color de esta capa"))

    def _on_lock(self, locked):
        self._show_lock(locked)
        self.page.edit(self.index, lambda x, _e: x.setLocked(locked))

    def refresh(self):
        layer, _effects = layer_edit.unwrap(self.page.symbol.symbolLayer(self.index))
        new = swatch(layer, self.page.symbol.type())
        self.sample.setPixmap(new.pixmap())
        new.deleteLater()

    def mark(self, active):
        tokens = theme.colors()
        look = f"background: {tokens['hover']}; border: 1px solid {tokens['text']};" if active else "border: 1px solid transparent;"
        self.setStyleSheet(f"QFrame#fila {{ {look} }}")

    def mousePressEvent(self, event):  # noqa: N802
        self.selected.emit(self.index)
        super().mousePressEvent(event)


class LayersPage(QWidget):
    """Pestaña *Capas*. ``owner`` es la hoja de propiedades."""

    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.native = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(2)
        self.rows = {}
        for index in reversed(range(self.symbol.symbolLayerCount())):  # la de arriba se dibuja encima
            row = self.rows[index] = LayerRow(self, index)
            row.selected.connect(self.select)
            layout.addWidget(row)
        line = QFrame()
        line.setFixedHeight(2)
        line.setStyleSheet(f"background: {theme.colors()['grid']};")
        layout.addWidget(line)
        self.area = QVBoxLayout()
        layout.addLayout(self.area)
        layout.addStretch(1)
        self.body = None
        self.controls = {}  # «sección/nombre» -> control
        self.select(min(max(0, owner.current_layer), self.symbol.symbolLayerCount() - 1))

    @property
    def symbol(self):
        return self.owner.symbol

    def edit(self, index, change):
        layer_edit.set_effects(self.symbol, index, change)
        self.rows[index].refresh()
        self.owner.layers_edited()

    def change_type(self, index, kind):
        old, _effects = layer_edit.unwrap(self.symbol.symbolLayer(index))
        if kind == old.layerType():
            return

        def replace(layer, effects):
            new = layer_edit.new_layer(kind, layer)
            usable = {entry[1] for entry in layer_edit.effects_for(new, EFFECTS)}
            effects[:] = [effect for effect in effects if effect.get("type") in usable]
            return new

        self.edit(index, replace)
        self.select(index)

    def select(self, index):
        self.owner.current_layer = index
        for number_, row in self.rows.items():
            row.mark(number_ == index)
        if self.body is not None:
            self.body.hide()
            self.body.deleteLater()
        self.native = None
        self.controls = {}
        self.body = QWidget()
        layout = QVBoxLayout(self.body)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(1)
        layer, effects = layer_edit.unwrap(self.symbol.symbolLayer(index))
        sections = sections_for(layer)
        for title, opened, fields in sections:
            _box, form = section(layout, title, opened)
            for field in fields:
                control = form_row(form, field.label, self._control(index, layer, field), field.label in INDENTED)
                self.controls[f"{title}/{field.label}"] = control
        for position, effect in enumerate(effects):
            self._effect_section(layout, index, position, effect)
        if not sections:
            note = QLabel(tr("Este tipo de capa se edita con las opciones de QGIS."))
            note.setWordWrap(True)
            layout.addWidget(note)
        box, _form = section(layout, tr("Opciones de QGIS"), False)
        box.header.setToolTip(tr("Todas las opciones de la capa en QGIS, con valores definidos por datos y efectos de dibujo"))
        box.header.toggled.connect(lambda opened: opened and self.open_native(index, box))
        self.native_box = box
        if not sections:
            box.header.setChecked(True)
        self.area.addWidget(self.body)

    def _control(self, index, layer, field):
        def write(value):
            self.edit(index, lambda x, _effects: field.write(x, value) and None)

        if field.kind == "number":
            unit, low, high, decimals = field.options
            shown = QgsUnitTypes.toAbbreviatedString(layer.outputUnit()) if unit is None else unit
            control = spin_box(field.read(layer), shown, low, high, decimals)
            control.valueChanged.connect(write)
        elif field.kind == "color":
            control = color_button(field.read(layer), write)
        elif field.kind == "colors":
            control = QWidget()
            row = QHBoxLayout(control)
            row.setContentsMargins(0, 0, 0, 0)
            control.buttons = [color_button(value, lambda *_: write([button.color() for button in control.buttons])) for value in field.read(layer)]
            for button in control.buttons:
                row.addWidget(button)
        elif field.kind == "choice":
            control = QComboBox()
            current = field.read(layer)
            for title, value in field.options:
                control.addItem(title, value)
                if value == current:
                    control.setCurrentIndex(control.count() - 1)
            control.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            control.setFixedWidth(CONTROL_WIDTH + 34)
            control.activated.connect(lambda i: write(field.options[i][1]))
        elif field.kind == "check":
            control = QCheckBox()
            control.setChecked(field.read(layer))
            control.toggled.connect(write)
        elif field.kind == "text":
            control = QLineEdit(field.read(layer))
            control.setFixedWidth(CONTROL_WIDTH + 34)
            control.setPlaceholderText("5 2")
            control.setToolTip(field.options)
            control.editingFinished.connect(lambda: self._write_text(control, write))
        else:
            control = self._symbol_button(index, layer)
        return control

    def _write_text(self, control, write):
        """Un texto que no se entiende se marca y se explica; la capa se queda como estaba."""
        try:
            write(control.text())
        except ValueError:
            control.setStyleSheet("border: 1px solid #d9534f;")
            control.setToolTip(tr("Escribe solo números separados por espacios, por ejemplo: 5 2"))
        else:
            control.setStyleSheet("")

    def _symbol_button(self, index, layer):
        from .panel_base import RendererPanel

        kind = "line" if layer.layerType() in ("LinePatternFill", "HashLine") else "point"
        button = RendererPanel.make_symbol_button(tr("Símbolo de la capa"))
        RendererPanel.set_symbol_type(button, kind)
        button.setLayer(self.owner.layer)
        button.setSymbol(layer.subSymbol())
        button.changed.connect(lambda: self.edit(index, lambda x, _e: x.setSubSymbol(button.symbol().clone()) and None))
        return button

    def _effect_section(self, layout, index, position, effect):
        name = effect_name(effect)
        _box, form = section(layout, tr("Efecto {name}").format(name=name))
        params = next((entry[2] for entry in EFFECTS if entry[1] == effect.get("type")
                       and {p[0] for p in entry[2]} >= {k for k in effect if k in ("seed",)}), [])

        def write(key, value):
            self.edit(index, lambda _x, effects: effects[position].__setitem__(key, value))

        for key, label, default, low, high in params:
            text, _, unit = label.partition(" (")
            spin = spin_box(float(effect.get(key, default)), unit.rstrip(")"), low, high)
            spin.valueChanged.connect(lambda value, key=key: write(key, value))
            self.controls[f"{name}/{text}"] = form_row(form, text, spin)
        if effect.get("type") == "CIMGeometricEffectWave":
            waves = [(tr("Senoidal"), "Sinus"), (tr("Cuadrada"), "Square"), (tr("Triangular"), "Triangle"), (tr("Aleatoria"), "Random")]
            combo = QComboBox()
            for title, value in waves:
                combo.addItem(title, value)
            combo.setFixedWidth(CONTROL_WIDTH)
            combo.setCurrentIndex(max(0, combo.findData(str(effect.get("waveform", "Sinus")).split(".")[-1])))
            combo.activated.connect(lambda i: write("waveform", waves[i][1]))
            self.controls[f"{name}/Forma"] = form_row(form, tr("Forma de onda"), combo)
        if not form.rowCount():
            form.addRow(QLabel(tr("Sin opciones.")))

    def open_native(self, index, box):
        """El editor de QGIS para la capa sin sus efectos geométricos."""
        from qgis.gui import QgsLayerPropertiesWidget

        from .widgets import keep_symbol

        if self.native is not None:
            return self.native
        layer, _effects = layer_edit.unwrap(self.symbol.symbolLayer(index))
        editor = self.native = QgsLayerPropertiesWidget(layer, self.symbol, self.owner.layer)
        keep_symbol(editor, layer)
        editor.setDockMode(True)
        editor.showPanel.connect(self.owner.open_panel)
        editor.setContext(self.owner.context())
        types = editor.findChild(QComboBox, "cboLayerType")
        if types is not None:  # el tipo ya se elige arriba
            types.hide()
        editor.changed.connect(lambda: self.edit(index, lambda _x, _effects: layer.clone()))
        box.body.layout().setContentsMargins(0, 0, 0, 0)
        box.body.layout().addRow(editor)
        return editor


class DragHandle(QLabel):
    """Puntos para arrastrar una capa a otro lugar; con el teclado, flechas arriba y abajo."""

    def __init__(self, page, index):
        super().__init__()
        self.page, self.index = page, index
        self.setPixmap(theme.icon("mover").pixmap(QSize(14, 18)))
        self.setCursor(Qt.CursorShape.SizeVerCursor)
        self.setToolTip(tr("Arrastra para cambiar el orden"))
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def mousePressEvent(self, event):  # noqa: N802
        event.accept()

    def mouseReleaseEvent(self, event):  # noqa: N802
        self.page.drop(self.index, self.mapTo(self.page, event.pos()).y())

    def keyPressEvent(self, event):  # noqa: N802
        step = {Qt.Key.Key_Up: 1, Qt.Key.Key_Down: -1}.get(event.key())
        if step is None:
            super().keyPressEvent(event)
        else:
            self.page.move(self.index, self.index + step)


class StructurePage(QWidget):
    """Pestaña *Estructura*: agregar, duplicar, ordenar y quitar capas, y sus efectos."""

    folded = set()

    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(2)
        _box, form = section(layout, tr("Símbolo"))
        form.addRow(QLabel(tr("Efectos globales")))
        everything = [index for index in range(self.symbol.symbolLayerCount())
                      if layer_edit.accepts_effects(layer_edit.unwrap(self.symbol.symbolLayer(index))[0])]
        self.global_button = self._effect_button(everything)
        self.global_button.setToolTip(tr("Agrega el efecto a todas las capas") if everything else tr("Los marcadores no llevan efectos geométricos"))
        form.addRow(self.global_button)
        _box, form = section(layout, tr("Capas"))
        self.add_button = QPushButton(tr("Agregar capa de símbolo"))
        menu = QMenu(self.add_button)
        for group, kinds in layer_edit.layer_types(self.symbol):
            target = menu.addMenu(group) if isinstance(self.symbol, QgsFillSymbol) else menu
            for kind in kinds:
                target.addAction(layer_edit.type_name(kind)).triggered.connect(lambda *_, kind=kind: self.add_layer(kind))
        self.add_button.clicked.connect(lambda *_: menu.exec(self.add_button.mapToGlobal(self.add_button.rect().bottomLeft())))
        self.add_menu = menu
        form.addRow(self._left(self.add_button))
        self.block_area = QVBoxLayout()
        form.addRow(self.block_area)
        self.blocks = {}
        self.refresh_blocks()
        self.native_box, _form = section(layout, tr("Editor de QGIS"), False)
        self.native_box.header.setToolTip(tr("El editor de símbolos de QGIS, con símbolos dentro de símbolos"))
        self.native_box.header.toggled.connect(lambda opened: opened and owner.editor)
        layout.addStretch(1)

    @property
    def symbol(self):
        return self.owner.symbol

    def refresh_blocks(self):
        """Rehace la lista de capas sin tocar el editor de QGIS, que también puede agregarlas o quitarlas."""
        for block in self.blocks.values():
            block.hide()
            block.deleteLater()
        self.blocks = {}
        for index in reversed(range(self.symbol.symbolLayerCount())):
            block = self.blocks[index] = self._layer_block(index)
            self.block_area.addWidget(block)

    @staticmethod
    def _left(widget):
        row = QHBoxLayout()
        row.setContentsMargins(0, 2, 0, 2)
        row.addWidget(widget)
        row.addStretch(1)
        return row

    def _effect_button(self, indexes):
        button = QPushButton(tr("Agregar efecto"))
        button.setEnabled(bool(indexes))
        button.setMaximumWidth(130)
        layers = [layer_edit.unwrap(self.symbol.symbolLayer(index))[0] for index in indexes]
        menu = QMenu(button)
        if layers and all(isinstance(layer, QgsLineSymbolLayer) for layer in layers):
            menu.addAction(tr("Desplazamiento")).triggered.connect(lambda *_: self.add_native(indexes, "offset"))
            if all(isinstance(layer, QgsSimpleLineSymbolLayer) for layer in layers):
                menu.addAction(tr("Guión")).triggered.connect(lambda *_: self.add_native(indexes, "dashes"))
        shared = [entry for entry in EFFECTS if layers and all(entry in layer_edit.effects_for(layer, EFFECTS) for layer in layers)]
        for entry in shared:
            menu.addAction(entry[0].split(" (")[0] if entry[0] != shared[0][0] else entry[0]).triggered.connect(
                lambda *_, entry=entry: self.add_effect(indexes, entry))
        button.clicked.connect(lambda *_: menu.exec(button.mapToGlobal(button.rect().bottomLeft())))
        button.effects_menu = menu
        return button

    def _layer_block(self, index):
        layer, effects = layer_edit.unwrap(self.symbol.symbolLayer(index))
        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(1)
        head = QHBoxLayout()
        head.setSpacing(4)
        head.addWidget(DragHandle(self, index))
        tone = theme.colors()["tone"]
        fold = flat_button(f"abajo_{tone}", tr("Mostrar u ocultar los efectos"), None)
        fold.setIconSize(QSize(10, 10))
        head.addWidget(fold)
        sample = swatch(layer, self.symbol.type())
        sample.setToolTip(layer_edit.type_name(layer.layerType()))
        head.addWidget(sample)
        head.addWidget(flat_button("copiar", tr("Duplicar la capa"), lambda: self.duplicate(index)))
        block.remove = flat_button(f"quitar_{tone}", tr("Quitar la capa"), lambda: self.remove(index))
        block.remove.setEnabled(self.symbol.symbolLayerCount() > 1)
        head.addWidget(block.remove)
        head.addStretch(1)
        layout.addLayout(head)

        body = QWidget()
        rows = QVBoxLayout(body)
        rows.setContentsMargins(40, 0, 0, 2)
        rows.setSpacing(0)
        rows.addWidget(QLabel(tr("Efectos de capa")))
        block.effect_rows = []
        listed = [(name, lambda clear=clear: self._change(index, lambda x, _e: clear(x))) for name, clear in native_effects(layer)]
        listed += [(effect_name(effect), lambda i=i: self._change(index, lambda _x, e: e.pop(i) and None)) for i, effect in enumerate(effects)]
        for name, clear in listed:
            row = QHBoxLayout()
            row.setContentsMargins(6, 0, 0, 0)
            label = QLabel(name)
            label.setMinimumWidth(84)
            row.addWidget(label)
            row.addWidget(flat_button(f"quitar_{tone}", tr("Quitar el efecto {name}").format(name=name), clear))
            row.addStretch(1)
            rows.addLayout(row)
            block.effect_rows.append((name, clear))
        block.effect_button = self._effect_button([index] if layer_edit.accepts_effects(layer) else [])
        rows.addLayout(self._left(block.effect_button))
        layout.addWidget(body)

        def toggle():
            opened = body.isHidden()
            body.setVisible(opened)
            fold.setIcon(theme.icon(f"{'abajo' if opened else 'derecha'}_{tone}"))

        fold.clicked.connect(lambda *_: toggle())
        return block

    # -- cambios ---------------------------------------------------------------------
    def _change(self, index, change):
        layer_edit.set_effects(self.symbol, index, change)
        self.owner.structure_edited()

    def add_native(self, indexes, name):
        for index in indexes:
            layer_edit.set_effects(self.symbol, index, lambda x, _e: x.setOffset(-1) if name == "offset" else set_dash(x, "5 2"))
        self._after_adding(indexes)

    def add_effect(self, indexes, entry):
        from .panel_effects import FIXED

        name, kind, params = entry
        effect = {"type": kind, **{key: default for key, _label, default, _low, _high in params}, **FIXED.get(name, {})}
        for index in indexes:
            layer_edit.set_effects(self.symbol, index, lambda _x, effects: effects.append(dict(effect)))
        self._after_adding(indexes)

    def _after_adding(self, indexes):
        self.owner.current_layer = indexes[-1]  # sus valores se cambian en Capas
        self.owner.structure_edited()

    def add_layer(self, kind):
        self.symbol.appendSymbolLayer(layer_edit.new_layer(kind))
        self.owner.current_layer = self.symbol.symbolLayerCount() - 1
        self.owner.structure_edited()

    def duplicate(self, index):
        self.symbol.insertSymbolLayer(index + 1, self.symbol.symbolLayer(index).clone())
        self.owner.structure_edited()

    def remove(self, index):
        if self.symbol.symbolLayerCount() > 1:
            replace_layer(self.symbol, index)
            self.owner.structure_edited()

    def move(self, source, target):
        if source != target and 0 <= target < self.symbol.symbolLayerCount():
            layer_edit.move_layer(self.symbol, source, target)
            self.owner.structure_edited()

    def drop(self, index, y):
        """Suelta la capa junto a la que esté a la altura ``y`` de la página."""
        middle = {i: block.mapTo(self, block.rect().center()).y() for i, block in self.blocks.items()}
        self.move(index, sum(1 for i, center in middle.items() if i != index and center > y))
