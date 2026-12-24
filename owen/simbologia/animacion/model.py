"""Modelo de la animación: fotogramas clave, transiciones e interpolación. Python puro, sin QGIS.

Los nombres de las transiciones son los de ``AnimationTransition`` en la especificación del CIM. Como en ArcGIS Pro,
la transición pertenece al fotograma **de llegada**: describe cómo se va del anterior a este.
"""

import json
import math
from dataclasses import asdict, dataclass, field, fields
from .i18n import tr

LINEAR, STEPPED, HOP = "Linear", "Stepped", "Hop"
FIXED, ADJUSTABLE, HOLD = "FixedArc", "AdjustableArc", "Hold"
ARROW, ELLIPSE, RECTANGLE, POINT = "arrow", "ellipse", "rectangle", "point"
SHAPES = {ARROW: tr("Flecha"), ELLIPSE: tr("Elipse"), RECTANGLE: tr("Rectángulo"), POINT: tr("Punto")}
#: Lado por el que se recorta la capa (``SwipeDirection`` del CIM).
SIDES = {"Left": tr("Izquierda"), "Right": tr("Derecha"), "Top": tr("Arriba"), "Bottom": tr("Abajo")}
CAMERA_TRANSITIONS = {
    FIXED: tr("Fija (curva suave)"),
    ADJUSTABLE: tr("Ajustable (curva amplia)"),
    LINEAR: tr("Lineal"),
    HOP: tr("Salto (aleja y acerca)"),
    STEPPED: tr("Escalonada (corte)"),
    HOLD: tr("Pausa"),
}
VALUE_TRANSITIONS = {LINEAR: tr("Lineal"), STEPPED: tr("Escalonada (corte)"), HOLD: tr("Pausa")}

APPEND_TIME = 3.0  # segundos entre fotogramas (valor de ArcGIS Pro)
HOLD_TIME = 2.0  # duración de una pausa (valor de ArcGIS Pro)
MIN_GAP = 0.05
VERSION = 1


class AnimationError(Exception):
    """Error de datos del usuario (se muestra tal cual)."""


@dataclass
class Keyframe:
    """Un punto de la animación.

    ``width`` es el ancho del mapa en unidades del SRC: así el encuadre no depende del tamaño del video.
    ``begin`` y ``end`` son segundos desde 1970 (UTC) o ``None``. ``layers`` es ``{id: opacidad}``, con 0 si está apagada.
    """

    time: float
    x: float
    y: float
    width: float
    rotation: float = 0.0
    begin: float = None
    end: float = None
    layers: dict = field(default_factory=dict)
    name: str = ""
    camera: str = FIXED
    time_transition: str = LINEAR
    layer_transition: str = LINEAR
    curve: float = 0.5  # transitionScale: 0 a 1, solo para Ajustable
    low: float = None  # intervalo activo: solo se ven las entidades entre low y high
    high: float = None
    range_transition: str = LINEAR
    swipe: float = 0.0  # % de la vista que se le quita a la capa del barrido
    hop: float = 1.0  # Salto: cuánto se aleja a medio camino (1 = el doble de ancho)


@dataclass
class Overlay:
    """Texto, imagen o forma sobre el mapa. ``size`` es % del alto del cuadro; ``anchor``, fila y columna (0 a 2).

    Con ``x`` e ``y`` (% del cuadro) el centro va en ese punto y se ignora ``anchor``. En las formas, ``width`` es el
    ancho (% del alto), ``color`` el contorno, ``fill`` el relleno y ``line`` el grosor. Una flecha con rotación 0
    apunta a la derecha y su punta está en ``x, y``.
    """

    text: str = ""
    image: str = ""
    start: float = 0.0
    end: float = None
    anchor: tuple = (0, 1)
    size: float = 6.0
    color: str = "#ffffff"
    halo: str = "#000000"
    fade: float = 0.5
    shape: str = ""
    x: float = None
    y: float = None
    width: float = 20.0
    fill: str = ""
    line: float = 0.8
    rotation: float = 0.0

    def opacity(self, time, duration):
        end = duration if self.end is None else self.end
        if time < self.start - 1e-9 or time > end + 1e-9:
            return 0.0
        if self.fade <= 0:
            return 1.0
        # Sin desvanecer en los extremos de la animación, para que el primer y último cuadro salgan completos
        into = 1.0 if self.start <= 0 else (time - self.start) / self.fade
        out = 1.0 if end >= duration else (end - time) / self.fade
        return max(0.0, min(1.0, into, out))


@dataclass
class View:
    """Estado del mapa en un instante."""

    x: float
    y: float
    width: float
    rotation: float
    begin: float
    end: float
    layers: dict
    low: float = None
    high: float = None
    swipe: float = 0.0


class Animation:
    """``range``: ``{"layer", "field"}`` del intervalo. ``swipe``: ``{"layer", "side"}`` del barrido."""

    def __init__(self, crs="", keyframes=None, overlays=None, range=None, swipe=None):
        self.range = dict(range or {})
        self.swipe = dict(swipe or {})
        self.crs = crs
        self.keyframes = list(keyframes or [])
        self.overlays = list(overlays or [])

    @property
    def duration(self):
        return self.keyframes[-1].time if self.keyframes else 0.0

    # -- edición -----------------------------------------------------------------------
    def append(self, keyframe, gap=APPEND_TIME):
        """Agrega al final; el primero queda siempre en 0 s."""
        keyframe.time = self.duration + max(MIN_GAP, gap) if self.keyframes else 0.0
        self.keyframes.append(keyframe)
        return keyframe

    def append_hold(self, seconds=HOLD_TIME):
        """Repite el último fotograma para que la vista quede quieta."""
        if not self.keyframes:
            raise AnimationError(tr("Agrega un fotograma antes de una pausa."))
        copy = Keyframe(**asdict(self.keyframes[-1]))
        copy.camera = copy.time_transition = copy.layer_transition = HOLD
        copy.name = tr("Pausa")
        return self.append(copy, seconds)

    def remove(self, index):
        """Quita un fotograma y cierra el hueco que deja."""
        times = [k.time for k in self.keyframes]
        del self.keyframes[index]
        if index == 0:
            shift = times[1] if len(times) > 1 else 0.0
        elif index < len(times) - 1:
            shift = times[index] - times[index - 1]
        else:
            shift = 0.0
        for keyframe in self.keyframes[index:]:
            keyframe.time -= shift

    def move(self, index, offset):
        """Cambia el orden sin cambiar los tiempos."""
        target = index + offset
        if not (0 <= index < len(self.keyframes) and 0 <= target < len(self.keyframes)):
            return index
        times = [k.time for k in self.keyframes]
        self.keyframes.insert(target, self.keyframes.pop(index))
        for keyframe, time in zip(self.keyframes, times):
            keyframe.time = time
        return target

    def gap(self, index):
        return 0.0 if index <= 0 else self.keyframes[index].time - self.keyframes[index - 1].time

    def set_gap(self, index, seconds):
        """Cambia lo que tarda la transición hacia un fotograma y recorre los siguientes."""
        if index <= 0:
            return
        shift = max(MIN_GAP, seconds) - self.gap(index)
        for keyframe in self.keyframes[index:]:
            keyframe.time += shift

    def scale_to(self, duration):
        """Estira o encoge toda la animación."""
        if self.duration <= 0:
            raise AnimationError(tr("Se necesitan al menos dos fotogramas para cambiar la duración."))
        factor = duration / self.duration
        for keyframe in self.keyframes:
            keyframe.time *= factor

    # -- interpolación -----------------------------------------------------------------
    def view_at(self, time):
        if not self.keyframes:
            raise AnimationError(tr("La animación no tiene fotogramas clave."))
        keys = self.keyframes
        time = max(0.0, min(self.duration, time))
        index = next((i for i in range(1, len(keys)) if time < keys[i].time), len(keys) - 1)
        if index == 0:
            only = keys[0]
            return View(only.x, only.y, only.width, only.rotation, only.begin, only.end, dict(only.layers), only.low, only.high,
                        only.swipe)
        before, after = keys[index - 1], keys[index]
        u = (time - before.time) / (after.time - before.time)
        x, y, log_width, rotation = self._camera(index, u)
        begin, end = _pair(after.time_transition, (before.begin, before.end), (after.begin, after.end), u)
        low, high = _pair(after.range_transition, (before.low, before.high), (after.low, after.high), u)
        swipe = _blend(after.layer_transition, before.swipe, after.swipe, u)
        return View(x, y, math.exp(log_width), rotation % 360.0, begin, end, _layers(before, after, u), low, high, swipe)

    def _camera(self, index, u):
        before, after = self.keyframes[index - 1], self.keyframes[index]
        start, stop = self._vector(index - 1), self._vector(index)
        kind = after.camera
        if kind in (HOLD, STEPPED):
            return stop if kind == STEPPED and u >= 1 else start
        if kind == LINEAR:
            return tuple(a + (b - a) * u for a, b in zip(start, stop))
        if kind == HOP:
            eased = u * u * (3 - 2 * u)
            x, y, width, rotation = (a + (b - a) * eased for a, b in zip(start, stop))
            return x, y, width + math.log(1 + max(0.0, after.hop)) * 4 * u * (1 - u), rotation
        if kind not in (FIXED, ADJUSTABLE):
            raise AnimationError(tr("Transición desconocida: {kind}").format(kind=kind))
        span = after.time - before.time
        return tuple(
            _hermite(a, b, self._slope(index - 1, axis, after) * span, self._slope(index, axis, after) * span, u)
            for axis, (a, b) in enumerate(zip(start, stop))
        )

    def _vector(self, index):
        """Cámara como vector: el ancho en logaritmo (acercar se ve uniforme) y la rotación sin saltos de 360°."""
        rotation = self.keyframes[0].rotation
        for keyframe in self.keyframes[1 : index + 1]:
            rotation += (keyframe.rotation - rotation + 180.0) % 360.0 - 180.0
        key = self.keyframes[index]
        return key.x, key.y, math.log(key.width), rotation

    def _slope(self, index, axis, arriving):
        """Velocidad al pasar por un fotograma. Es 0 en los extremos y junto a una pausa o un corte."""
        keys = self.keyframes
        if index == 0 or index == len(keys) - 1:
            return 0.0
        if any(k.camera in (HOLD, STEPPED, HOP) for k in (keys[index], keys[index + 1])):
            return 0.0
        a, b, c = (self._vector(i)[axis] for i in (index - 1, index, index + 1))
        h0, h1 = keys[index].time - keys[index - 1].time, keys[index + 1].time - keys[index].time
        d0, d1 = (b - a) / h0, (c - b) / h1
        if arriving.camera == ADJUSTABLE:
            return 2 * max(0.0, min(1.0, arriving.curve)) * (d0 * h1 + d1 * h0) / (h0 + h1)
        # Fija: media armónica (PCHIP), que nunca se pasa del siguiente punto
        if d0 * d1 <= 0:
            return 0.0
        w0, w1 = 2 * h1 + h0, h1 + 2 * h0
        return (w0 + w1) / (w0 / d0 + w1 / d1)

    # -- guardar -----------------------------------------------------------------------
    def to_json(self):
        return json.dumps(
            {
                "version": VERSION,
                "crs": self.crs,
                "keyframes": [asdict(k) for k in self.keyframes],
                "overlays": [asdict(o) for o in self.overlays],
                "range": self.range,
                "swipe": self.swipe,
            },
            ensure_ascii=False,
        )

    @classmethod
    def from_json(cls, text):
        try:
            data = json.loads(text)
            keyframes = [Keyframe(**_known(Keyframe, item)) for item in data["keyframes"]]
            overlays = [Overlay(**_known(Overlay, item)) for item in data.get("overlays", [])]
        except (ValueError, KeyError, TypeError) as error:
            raise AnimationError(tr("La animación guardada no se puede leer: {error}").format(error=error)) from error
        if any(b.time <= a.time for a, b in zip(keyframes, keyframes[1:])) or any(k.width <= 0 for k in keyframes):
            raise AnimationError(tr("La animación guardada tiene tiempos o anchos no válidos."))
        return cls(data.get("crs", ""), keyframes, overlays, data.get("range"), data.get("swipe"))


def _known(owner, item):
    names = {f.name for f in fields(owner)}
    return {key: value for key, value in item.items() if key in names}


def _hermite(a, b, slope_a, slope_b, u):
    u2, u3 = u * u, u * u * u
    return (2 * u3 - 3 * u2 + 1) * a + (u3 - 2 * u2 + u) * slope_a + (3 * u2 - 2 * u3) * b + (u3 - u2) * slope_b


def _blend(kind, a, b, u):
    if kind == LINEAR:
        return a + (b - a) * u
    return b if u >= 1 and kind == STEPPED else a


def _pair(kind, before, after, u):
    """Inicio y fin de un tiempo o un intervalo; si a un fotograma le falta, no se interpola."""
    if None in before or None in after:
        return after if u >= 1 else before
    return _blend(kind, before[0], after[0], u), _blend(kind, before[1], after[1], u)


def _layers(before, after, u):
    """Opacidad de cada capa. Una capa que solo conoce un fotograma conserva ese valor."""
    result = {}
    for layer_id in {**before.layers, **after.layers}:
        a = before.layers.get(layer_id, after.layers.get(layer_id))
        b = after.layers.get(layer_id, a)
        result[layer_id] = _blend(after.layer_transition, a, b, u)
    return result


def frame_times(duration, fps):
    """Instante de cada cuadro, incluidos el primero y el último."""
    if fps <= 0:
        raise AnimationError(tr("Los cuadros por segundo deben ser mayores que cero."))
    return [min(duration, i / fps) for i in range(int(round(duration * fps)) + 1)]
