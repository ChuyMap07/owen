"""GeoIA ligera: lo que enseñan los cursos de IA geoespacial de ArcGIS, con herramientas abiertas y sin GPU.

- Clasificación supervisada de imágenes (Random Forest y comparación automática de modelos, «AutoML» ligero)
  a partir de polígonos o puntos de muestra; exactitud con datos que el modelo no vio.
- Máscara de agua (NDWI/MNDWI o SAR) con umbral automático de Otsu y detección de cambio entre dos fechas.
- Superposición ponderada (susceptibilidad: deslizamientos, inundación, incendios…).
- Modelos preentrenados ONNX (formato del complemento Deepness): segmentación y detección por teselas.
- Diagnóstico: bibliotecas, GPU, complementos de IA instalados y qué conviene para cada tarea.

Todo el cálculo pesado corre en segundo plano (background.run_function) y solo lee/escribe archivos; las capas
se crean después, en el hilo principal.
"""

import json
import math
import os
import re
import sys

from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsField,
                       QgsGeometry, QgsPalettedRasterRenderer, QgsProject, QgsRasterLayer,
                       QgsRectangle, QgsVectorLayer)
from qgis.PyQt.QtGui import QColor

from ..core.text import normalize
from .registry import RISK_EDIT, RISK_READ, Param, ToolError

try:                                        # QGIS 3.28 sólo acepta QVariant en QgsField
    from qgis.PyQt.QtCore import QVariant
    _STR = QVariant.String
except (ImportError, AttributeError):
    from qgis.PyQt.QtCore import QMetaType
    _STR = QMetaType.Type.QString

ALLOWED_PACKAGES = {"onnxruntime": "onnxruntime", "scikit-learn": "sklearn", "scipy": "scipy", "pymupdf": "pymupdf",
                    "rapidocr-onnxruntime": "rapidocr_onnxruntime"}

from ..core.geoai_models import CATALOG as MODEL_ZOO  # noqa: E402  (clave -> nombre, enlace, uso, autores)
_ZOO_ALIASES = {"arbol": "arboles", "trees": "arboles", "tree": "arboles", "copas": "arboles", "carros": "autos",
                "coches": "autos", "cars": "autos", "vehiculos": "autos", "planes": "aviones", "avion": "aviones",
                "buildings": "edificios", "edificio": "edificios", "construcciones": "edificios",
                "landcover": "cobertura", "uso de suelo": "cobertura", "cobertura de suelo": "cobertura",
                "sentinel": "cobertura_sentinel2", "sentinel2": "cobertura_sentinel2", "roads": "caminos",
                "carreteras": "caminos", "calles": "caminos", "ships": "barcos", "barco": "barcos",
                "botes": "barcos", "tanque": "tanques", "petroleo": "tanques"}

AI_PLUGINS = {  # carpeta -> (nombre, para qué sirve)
    "geoai": ("GeoAI", "segmentar con texto (SAM), árboles (DeepForest), agua (OmniWaterMask); requiere PyTorch"),
    "deepness": ("Deepness", "modelos ONNX preentrenados y exportar teselas de entrenamiento"),
    "AI_Segmentation": ("AI Segmentation (TerraLab)", "nombrar un objeto y obtener todos sus polígonos"),
    "samgeo_plugin": ("SamGeo", "Segment Anything con texto, puntos o cajas; requiere PyTorch"),
    "samgeo": ("SamGeo", "Segment Anything con texto, puntos o cajas; requiere PyTorch"),
    "GeoOSAM": ("GeoOSAM", "SAM 2.1/3 con texto y objetos similares"),
}

_CLASS_COLORS = [  # (palabras, color)
    (("agua", "water", "rio", "lago", "laguna", "mar", "presa", "cuerpo"), "#2b7bd6"),
    (("manglar", "mangrove"), "#1b7a3a"),
    (("bosque", "forest", "arbol", "woodland", "selva", "arbolado"), "#2e8b3c"),
    (("pasto", "pastizal", "grass", "pradera", "herbazal"), "#a6d96a"),
    (("vegeta", "veg", "matorral", "arbusto"), "#66bd63"),
    (("cultivo", "agric", "crop", "siembra", "parcela", "milpa"), "#f4d35e"),
    (("urbano", "urban", "construido", "edific", "building", "ciudad", "asentamiento", "casa", "techo"), "#d7301f"),
    (("camino", "carretera", "calle", "road", "pavimento", "asfalto"), "#f39c12"),
    (("suelo", "desnudo", "bare", "tierra", "arena", "roca"), "#c8a26b"),
    (("nube", "cloud"), "#f0f0f0"), (("sombra", "shadow"), "#3b3b3b"),
    (("quemado", "incendio", "burn", "dano", "danado"), "#7f2704"),
]
_PALETTE = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#e377c2", "#7f7f7f", "#bcbd22",
            "#17becf", "#393b79", "#637939", "#8c6d31", "#843c39", "#7b4173"]
_LEVELS = {3: ["Baja", "Media", "Alta"], 4: ["Baja", "Media", "Alta", "Muy alta"],
           5: ["Muy baja", "Baja", "Media", "Alta", "Muy alta"]}
_LEVEL_COLORS = {3: ["#1a9641", "#ffffbf", "#d7191c"], 4: ["#1a9641", "#ffffbf", "#fdae61", "#d7191c"],
                 5: ["#1a9641", "#a6d96a", "#ffffbf", "#fdae61", "#d7191c"]}


_ES = {"building": "edificio", "buildings": "edificios", "tree": "árbol", "trees": "árboles", "car": "auto",
       "cars": "autos", "plane": "avión", "airplane": "avión", "ship": "barco", "boat": "barco", "road": "camino",
       "roads": "caminos", "woodland": "bosque", "forest": "bosque", "water": "agua", "background": "fondo",
       "industrial buildings": "edificios industriales", "residential buildings": "zona habitacional",
       "annual crop": "cultivo anual", "permanent crop": "cultivo permanente", "river": "río",
       "sea and lake": "mar o lago", "herbaceous vegetation": "vegetación herbácea", "highway": "carretera",
       "pasture": "pastizal", "oil_tank": "tanque", "oil_storage": "tanque", "oil": "tanque", "_background": "fondo", "oil-tank": "tanque", "tank": "tanque", "not-road": "fondo", "not_road": "fondo"}


def _plural(word):
    w = str(word)
    if not w or w.endswith("s") or w[-1].isdigit() or " " in w:
        return w
    if w.endswith("ón"):
        return w[:-2] + "ones"
    if w.endswith("ol") and w.lower().startswith("árb"):
        return w[:-3] + "boles"
    return w + ("es" if w[-1].lower() not in "aeiouáéíóú" else "s")


def class_color(name, index):
    n = normalize(str(name))
    for words, color in _CLASS_COLORS:
        if any(w in n for w in words):
            return color
    return _PALETTE[index % len(_PALETTE)]


def otsu(values, bins=512):
    """Umbral de Otsu (separa dos grupos) sobre un arreglo 1-D de valores válidos."""
    import numpy as np
    values = values[np.isfinite(values)]
    if values.size < 10:
        raise ToolError("Hay muy pocos píxeles válidos para calcular un umbral.")
    lo, hi = np.percentile(values, [0.5, 99.5])
    if hi <= lo:
        return float(lo)
    hist, edges = np.histogram(np.clip(values, lo, hi), bins=bins, range=(lo, hi))
    centers = (edges[:-1] + edges[1:]) / 2
    w0 = np.cumsum(hist)
    w1 = w0[-1] - w0
    m = np.cumsum(hist * centers)
    mu0 = m / np.maximum(w0, 1)
    mu1 = (m[-1] - m) / np.maximum(w1, 1)
    between = w0 * w1 * (mu0 - mu1) ** 2
    return float(centers[int(np.argmax(between))])


def confusion_report(y_true, y_pred, names):
    """(exactitud global, kappa, texto por clase) a partir de etiquetas 0..k-1."""
    import numpy as np
    k = len(names)
    cm = np.zeros((k, k), dtype=np.int64)
    for t, p in zip(y_true, y_pred):
        cm[t, p] += 1
    total = cm.sum()
    if total == 0:
        return None, None, "", cm
    oa = np.trace(cm) / total
    pe = (cm.sum(0) * cm.sum(1)).sum() / float(total * total)
    kappa = (oa - pe) / (1 - pe) if pe < 1 else 1.0
    parts = []
    for i, n in enumerate(names):
        prod = cm[i, i] / cm[i].sum() if cm[i].sum() else float("nan")
        user = cm[i, i] / cm[:, i].sum() if cm[:, i].sum() else float("nan")
        parts.append("%s %.0f%%/%.0f%%" % (n, 100 * prod if prod == prod else 0, 100 * user if user == user else 0))
    return float(oa), float(kappa), "; ".join(parts), cm


def _fmt_area(m2):
    if m2 >= 1e6:
        return "{:,.2f} km²".format(m2 / 1e6)
    if m2 >= 1e4:
        return "{:,.1f} ha".format(m2 / 1e4)
    return "{:,.0f} m²".format(m2)


def _row_areas(gt, srs_wkt, height):
    """Área (m²) de un píxel por fila: exacta en proyecciones métricas, aproximada en grados."""
    import numpy as np
    from osgeo import osr
    srs = osr.SpatialReference()
    if srs_wkt:
        srs.ImportFromWkt(srs_wkt)
    if srs_wkt and srs.IsGeographic():
        lat = gt[3] + (np.arange(height) + 0.5) * gt[5]
        return np.abs(gt[1] * 111320.0 * np.cos(np.radians(lat)) * gt[5] * 110574.0)
    factor = srs.GetLinearUnits() if srs_wkt else 1.0
    low = (srs_wkt or "").lower()
    if srs_wkt and (srs.GetAuthorityCode(None) in ("3857", "900913", "3395") or "pseudo-mercator" in low or
                    "popular visualisation" in low or "world_mercator" in low):
        # Web Mercator exagera las áreas: se corrige con la latitud de cada fila (escala = 1/cos φ).
        y = gt[3] + (np.arange(height) + 0.5) * gt[5]
        lat = np.arctan(np.sinh(y / 6378137.0))
        return np.abs(gt[1] * gt[5]) * factor * factor * np.cos(lat) ** 2
    return np.full(height, abs(gt[1] * gt[5]) * factor * factor)


_REVIEW_TIP = " Un modelo se equivoca: escribe «revisa los objetos» para verlos uno por uno, o compáralos con una capa de referencia."


def _python_exe():
    from ..core.pyexe import qgis_python
    return qgis_python() or sys.executable


def register(qtools):
    reg = qtools.registry
    from . import background, object_tools
    object_tools.register(qtools)
    from ..core import settings

    # ------------------------------------------------------------------ utilidades
    from ..core import geoai_models

    def _models_dir():
        return geoai_models.models_dir()

    def _raster(ref):
        lyr = qtools.resolve_layer(ref)
        if not isinstance(lyr, QgsRasterLayer):
            raise ToolError("'%s' no es una capa ráster (imagen)." % lyr.name())
        return lyr

    def _vector(ref):
        lyr = qtools.resolve_layer(ref)
        if not isinstance(lyr, QgsVectorLayer):
            raise ToolError("'%s' no es una capa vectorial." % lyr.name())
        return lyr

    def _gdal_path(lyr):
        from osgeo import gdal
        path = lyr.source().split("|")[0]
        if lyr.providerType() != "gdal" or gdal.Open(path) is None:
            raise ToolError("'%s' no es un archivo ráster local (¿un servicio WMS/XYZ?). Guárdala primero como "
                            "GeoTIFF (clic derecho → Exportar) y úsala desde el archivo." % lyr.name())
        return path

    def _temp(name):
        from qgis.core import QgsProcessingUtils
        return QgsProcessingUtils.generateTempFilename(name)

    def _bands(lyr, bands):
        n = lyr.bandCount()
        if not bands:
            return list(range(1, n + 1))
        out = []
        for b in bands:
            try:
                b = int(b)
            except (TypeError, ValueError):
                raise ToolError("Las bandas se indican con números (1, 2, 3…); recibí '%s'." % b)
            if b < 1 or b > n:
                raise ToolError("'%s' tiene %d banda(s); no existe la banda %d." % (lyr.name(), n, b))
            out.append(b)
        return out

    def _band_arg(lyr, value, label):
        if value in (None, ""):
            return None
        try:
            b = int(value)
        except (TypeError, ValueError):
            raise ToolError("La banda %s debe ser un número; recibí '%s'." % (label, value))
        if b < 1 or b > lyr.bandCount():
            raise ToolError("'%s' tiene %d banda(s); no existe la banda %d (%s)." % (lyr.name(), lyr.bandCount(),
                                                                                    b, label))
        return b

    def _add_classified(path, name, classes):
        """classes: [(valor, etiqueta, color)] -> capa ráster con colores por clase."""
        layer = QgsRasterLayer(path, name)
        if not layer.isValid():
            raise ToolError("No pude abrir el resultado (%s)." % path)
        items = [QgsPalettedRasterRenderer.Class(int(v), QColor(c), str(lbl)) for v, lbl, c in classes]
        renderer = QgsPalettedRasterRenderer(layer.dataProvider(), 1, items)
        layer.setRenderer(renderer)
        QgsProject.instance().addMapLayer(layer)
        qtools.mark_result(layer)
        lid = layer.id()
        qtools._push_undo("capa '%s'" % name, lambda: QgsProject.instance().removeMapLayer(lid))
        return layer

    def _palette_labels(lyr):
        """{valor: etiqueta} si la capa tiene simbología por clases (paletted)."""
        r = lyr.renderer()
        out = {}
        if isinstance(r, QgsPalettedRasterRenderer):
            for c in r.classes():
                out[int(c.value)] = c.label or str(int(c.value))
        return out

    def _run(func, label):
        try:
            return background.run_function(func, label)
        except background.Cancelled:
            raise ToolError("Detenido por el usuario: %s no terminó y no se creó ninguna capa." % label)
        except ToolError:
            raise
        except MemoryError:
            raise ToolError("No alcanza la memoria para '%s' con esta imagen. Recórtala primero (p. ej. "
                            "clip_layer con mask 'vista') y vuelve a intentarlo." % label)

    def _check_size(lyr, nbands, limit=900e6):
        if lyr.width() * lyr.height() * max(nbands, 1) > limit:
            raise ToolError("'%s' es muy grande (%d x %d píxeles, %d bandas) para procesarla completa aquí. "
                            "Recórtala a tu zona de interés (clip_layer con mask 'vista' o un polígono)."
                            % (lyr.name(), lyr.width(), lyr.height(), nbands))

    # ------------------------------------------------------------------ diagnóstico
    @reg.tool("geoai_status",
              "Diagnóstico de IA geoespacial: bibliotecas instaladas (scikit-learn, onnxruntime…), si hay GPU, "
              "complementos de IA instalados (GeoAI, Deepness, AI Segmentation, SamGeo), modelos descargados y qué "
              "herramienta conviene para cada tarea (clasificar cobertura, agua/inundación, detectar árboles, autos o "
              "edificios, segmentar con texto). Úsala para «¿qué puedo hacer con IA?», «¿cómo detecto…?» o antes de "
              "una tarea de IA si no sabes si hay dependencias.",
              [], risk=RISK_READ)
    def geoai_status():
        import importlib.util
        libs = {}
        for pkg, mod in (("numpy", "numpy"), ("scikit-learn", "sklearn"), ("scipy", "scipy"),
                         ("onnxruntime", "onnxruntime"), ("torch", "torch")):
            spec = importlib.util.find_spec(mod)
            if spec is None:
                libs[pkg] = None
                continue
            try:
                from importlib.metadata import version
                libs[pkg] = version(pkg if pkg != "scikit-learn" else "scikit-learn")
            except Exception:  # noqa: BLE001
                libs[pkg] = "instalado"
        gpu = "no detectada"
        if libs.get("onnxruntime"):
            try:
                import onnxruntime as ort
                provs = ort.get_available_providers()
                if any(p in provs for p in ("CUDAExecutionProvider", "DmlExecutionProvider", "CoreMLExecutionProvider")):
                    gpu = "disponible para ONNX (%s)" % ", ".join(p for p in provs if p != "CPUExecutionProvider")
            except Exception:  # noqa: BLE001
                pass
        import shutil
        if gpu == "no detectada" and shutil.which("nvidia-smi"):
            gpu = "NVIDIA presente (los modelos ONNX usarán CPU salvo que instales onnxruntime-gpu)"
        import qgis.utils
        plugins = []
        for folder, (name, what) in AI_PLUGINS.items():
            if folder in getattr(qgis.utils, "plugins", {}) or folder in getattr(qgis.utils, "available_plugins", []):
                plugins.append("%s (%s)" % (name, what))
        models = sorted(f[:-5] for f in os.listdir(_models_dir()) if f.endswith(".onnx"))
        have = lambda k: bool(libs.get(k))  # noqa: E731
        guide = [
            "Cobertura/uso de suelo o manglares a partir de muestras: classify_image (%s)."
            % ("listo" if have("scikit-learn") else "falta scikit-learn"),
            "Agua e inundaciones (óptico o SAR) y cambio entre fechas: water_mask y detect_change (listo).",
            "Susceptibilidad (deslizamientos, inundación, incendio): weighted_overlay (listo).",
            "Árboles, autos, aviones, barcos, edificios, caminos o cobertura con modelos preentrenados: "
            "download_ai_model + run_ai_model (%s)." % ("listo" if have("onnxruntime") else
                                                      "falta onnxruntime: install_ai_package"),
            "Segmentar con texto libre («barcos», «albercas») o con clics (SAM): complementos GeoAI, SamGeo o "
            "AI Segmentation; sin GPU van lentos.",
            "Entrenar o afinar modelos de aprendizaje profundo (transfer learning, SAM-LoRA): requiere GPU; "
            "usa Google Colab.",
        ]
        lines = ["Bibliotecas: " + ", ".join("%s %s" % (k, v) if v else "%s (no instalado)" % k
                                             for k, v in libs.items()),
                 "GPU: %s." % gpu,
                 "Complementos de IA: %s." % ("; ".join(plugins) if plugins else "ninguno de los conocidos"),
                 "Modelos descargados: %s. Catálogo: %s." % (", ".join(models) or "ninguno",
                                                            ", ".join(sorted(MODEL_ZOO)))]
        return {"message": "\n".join(lines + ["Qué usar:"] + ["- " + g for g in guide]),
                "libraries": libs, "gpu": gpu, "plugins": plugins, "models": models}

    @reg.tool("install_ai_package",
              "Instala una biblioteca de IA en el Python de QGIS (para tu usuario, sin permisos de administrador): "
              "onnxruntime (modelos preentrenados), scikit-learn, scipy, pymupdf (leer cartas en PDF) o "
              "rapidocr-onnxruntime (leer texto de leyendas y márgenes). Solo esas. Descarga de internet.",
              [Param("package", "string", "biblioteca", enum=sorted(ALLOWED_PACKAGES))],
              risk=RISK_EDIT, aliases={"paquete": "package", "libreria": "package", "biblioteca": "package",
                                       "name": "package"})
    def install_ai_package(package):
        import importlib
        if package not in ALLOWED_PACKAGES:
            raise ToolError("Solo instalo: %s." % ", ".join(sorted(ALLOWED_PACKAGES)))
        from ..core import geoai_models as gm

        def work(progress, canceled):
            progress(5, "Instalando %s…" % package)
            return gm.install_packages([package], lambda d, t, lbl: progress(5 + 80.0 * d / max(t, 1), lbl),
                                       canceled)

        okk, text, origin = _run(work, "instalar %s" % package)
        if not okk:
            raise ToolError("No pude instalar %s: %s" % (package, text.strip()[-600:]))
        try:
            importlib.import_module(ALLOWED_PACKAGES[package])
            ok = "ya se puede usar (desde %s)" % origin
        except Exception as exc:  # noqa: BLE001
            ok = "se instaló, pero hay que reiniciar QGIS para usarla (%s)" % exc
        return {"message": "Instalé %s: %s." % (package, ok)}

    # ------------------------------------------------------------------ muestras de entrenamiento
    @reg.tool("create_training_layer",
              "Crea una capa de polígonos vacía para dibujar muestras de entrenamiento (campo 'clase' con una lista "
              "desplegable de las clases) y la deja en edición. Úsala cuando quieran clasificar una imagen y aún no "
              "tienen muestras.",
              [Param("classes", "array", "nombres de las clases, p. ej. ['agua', 'bosque', 'urbano']"),
               Param("name", "string", "nombre de la capa", required=False, default="Muestras de entrenamiento"),
               Param("crs_from", "string", "capa de la que se toma el SRC (normalmente la imagen)", required=False)],
              risk=RISK_EDIT, aliases={"clases": "classes", "categorias": "classes", "image": "crs_from",
                                       "imagen": "crs_from", "layer": "crs_from"})
    def create_training_layer(classes, name="Muestras de entrenamiento", crs_from=None):
        from qgis.core import QgsEditorWidgetSetup, QgsVectorFileWriter, QgsCoordinateTransformContext
        names = [str(c).strip() for c in classes if str(c).strip()]
        if len(names) < 2:
            raise ToolError("Para clasificar hacen falta al menos dos clases (p. ej. 'agua' y 'no agua').")
        crs = QgsProject.instance().crs()
        if crs_from:
            crs = qtools.resolve_layer(crs_from).crs()
        folder = QgsProject.instance().homePath() or settings.data_dir()
        base = re.sub(r"[^\w\-]+", "_", normalize(name)).strip("_") or "muestras"
        path = os.path.join(folder, base + ".gpkg")
        i = 2
        while os.path.exists(path):
            path = os.path.join(folder, "%s_%d.gpkg" % (base, i))
            i += 1
        mem = QgsVectorLayer("Polygon?crs=%s&field=clase:string(80)" % crs.authid(), name, "memory")
        opts = QgsVectorFileWriter.SaveVectorOptions()
        opts.driverName = "GPKG"
        opts.layerName = base
        res = QgsVectorFileWriter.writeAsVectorFormatV3(mem, path, QgsCoordinateTransformContext(), opts)
        if getattr(res[0], "value", res[0]) != 0:
            raise ToolError("No pude crear %s: %s" % (path, res[1]))
        layer = QgsVectorLayer("%s|layername=%s" % (path, base), name, "ogr")
        idx = layer.fields().indexOf("clase")
        layer.setEditorWidgetSetup(idx, QgsEditorWidgetSetup("ValueMap", {"map": [{n: n} for n in names]}))
        from qgis.core import QgsCategorizedSymbolRenderer, QgsFillSymbol, QgsRendererCategory
        cats = []
        for j, n in enumerate(names):
            sym = QgsFillSymbol.createSimple({"color": class_color(n, j), "outline_color": "black",
                                              "outline_width": "0.3"})
            sym.setOpacity(0.6)
            cats.append(QgsRendererCategory(n, sym, n))
        layer.setRenderer(QgsCategorizedSymbolRenderer("clase", cats))
        QgsProject.instance().addMapLayer(layer)
        qtools.iface.setActiveLayer(layer)
        layer.startEditing()
        lid = layer.id()
        qtools._push_undo("capa '%s'" % name, lambda: QgsProject.instance().removeMapLayer(lid))
        return {"message": "Creé '%s' (guardada en %s) y la dejé en edición. Dibuja varios polígonos por clase "
                           "(%s), repartidos por toda la imagen, elige su clase y guarda; luego pídeme que "
                           "clasifique la imagen." % (name, path, ", ".join(names)), "layers": [name]}

    # ------------------------------------------------------------------ clasificación supervisada
    @reg.tool("classify_image",
              "Clasificación supervisada de una imagen (cobertura/uso de suelo, manglares, cultivos, áreas "
              "quemadas…) con Random Forest a partir de muestras (polígonos o puntos con un campo de clase). "
              "model 'auto' prueba varios modelos y se queda con el mejor (AutoML ligero). Crea un ráster de "
              "clases con colores e informa la exactitud (con muestras que el modelo no vio), kappa y la superficie "
              "de cada clase.",
              [Param("image", "string", "capa ráster (imagen multibanda)"),
               Param("samples", "string", "capa de muestras (polígonos o puntos)"),
               Param("class_field", "string", "campo con el nombre o código de la clase"),
               Param("model", "string", "modelo", required=False, default="random_forest",
                     enum=["random_forest", "auto"]),
               Param("bands", "array", "bandas a usar (por defecto todas)", required=False),
               Param("output_name", "string", "nombre del resultado", required=False)],
              risk=RISK_EDIT, aliases={"layer": "image", "raster": "image", "imagen": "image", "muestras": "samples",
                                       "training": "samples", "training_layer": "samples", "field": "class_field",
                                       "campo": "class_field", "clase": "class_field", "modelo": "model",
                                       "bandas": "bands", "method": "model"})
    def classify_image(image, samples, class_field, model="random_forest", bands=None, output_name=None):
        import importlib.util
        if importlib.util.find_spec("sklearn") is None:
            raise ToolError("Falta scikit-learn. Puedo instalarlo con install_ai_package.")
        img = _raster(image)
        smp = _vector(samples)
        if smp.fields().indexOf(class_field) < 0:
            raise ToolError("'%s' no tiene el campo '%s'. Campos: %s" % (smp.name(), class_field,
                                                                         ", ".join(smp.fields().names())))
        band_list = _bands(img, bands)
        _check_size(img, len(band_list))
        path = _gdal_path(img)
        # Geometrías de muestra en el SRC de la imagen (lectura de capas: hilo principal).
        xform = QgsCoordinateTransform(smp.crs(), img.crs(), QgsProject.instance())
        values = {}
        feats = []
        for f in smp.getFeatures():
            v = f[class_field]
            if v is None or str(v).strip() == "" or str(v) == "NULL":
                continue
            g = QgsGeometry(f.geometry())
            if g.isEmpty():
                continue
            g.transform(xform)
            key = str(v).strip()
            values.setdefault(key, len(values) + 1)
            feats.append((g.asWkt(), values[key], len(feats) + 1))
        if len(values) < 2:
            raise ToolError("Las muestras deben tener al menos dos clases distintas en '%s' (encontré %d)."
                            % (class_field, len(values)))
        names = [k for k, _ in sorted(values.items(), key=lambda kv: kv[1])]
        out_path = _temp("clasificacion.tif")
        wkt_crs = img.crs().toWkt()

        def work(progress, canceled):
            return _classify(path, band_list, feats, names, model, out_path, wkt_crs, progress, canceled)

        info = _run(work, "Clasificación de %s" % img.name())
        name = output_name or "Clasificación de %s" % img.name()
        classes = [(i + 1, n, class_color(n, i)) for i, n in enumerate(names)]
        _add_classified(out_path, name, classes)
        areas = ", ".join("%s %s" % (n, _fmt_area(info["areas"].get(i + 1, 0))) for i, n in enumerate(names))
        acc = ""
        if info["oa"] is not None:
            acc = (" Exactitud global %.1f%% (kappa %.2f) con %s; por clase (productor/usuario): %s."
                   % (100 * info["oa"], info["kappa"], info["validation"], info["per_class"]))
            if info["oa"] < 0.7:
                acc += " Es baja: agrega más muestras y más variadas, sobre todo de las clases que se confunden."
        chosen = " Modelo elegido: %s (de %s)." % (info["model"], ", ".join(
            "%s %.0f%%" % (k, 100 * v) for k, v in info["tried"].items())) if len(info["tried"]) > 1 else ""
        return {"message": "Clasifiqué '%s' en %d clases con %s píxeles de muestra: '%s'.%s%s Superficie: %s."
                           % (img.name(), len(names), "{:,}".format(info["n_train"]), name, chosen, acc, areas),
                "layers": [name], "accuracy": info["oa"], "kappa": info["kappa"],
                "areas_m2": {n: info["areas"].get(i + 1, 0) for i, n in enumerate(names)}}

    def _classify(path, band_list, feats, names, model, out_path, wkt_crs, progress, canceled):
        import numpy as np
        from osgeo import gdal, ogr, osr
        # joblib/loky cuenta núcleos con un subproceso (falla dentro de QGIS en Windows): se le dice cuántos hay.
        os.environ.setdefault("LOKY_MAX_CPU_COUNT", str(os.cpu_count() or 1))
        ds = gdal.Open(path)
        gt = ds.GetGeoTransform()
        W, H = ds.RasterXSize, ds.RasterYSize
        nod = [ds.GetRasterBand(b).GetNoDataValue() for b in band_list]
        # Ventana de las muestras
        env = None
        for wkt, _, _ in feats:
            e = ogr.CreateGeometryFromWkt(wkt).GetEnvelope()
            env = e if env is None else (min(env[0], e[0]), max(env[1], e[1]), min(env[2], e[2]), max(env[3], e[3]))
        x0 = int(math.floor((env[0] - gt[0]) / gt[1])) - 1
        x1 = int(math.ceil((env[1] - gt[0]) / gt[1])) + 1
        ya, yb = (env[3] - gt[3]) / gt[5], (env[2] - gt[3]) / gt[5]
        y0, y1 = int(math.floor(min(ya, yb))) - 1, int(math.ceil(max(ya, yb))) + 1
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
        if x1 <= x0 or y1 <= y0:
            raise ToolError("Las muestras no caen sobre la imagen. Revisa que se encimen.")
        ww, wh = x1 - x0, y1 - y0
        mem = gdal.GetDriverByName("MEM").Create("", ww, wh, 2, gdal.GDT_Int32)
        mem.SetGeoTransform((gt[0] + x0 * gt[1], gt[1], 0, gt[3] + y0 * gt[5], 0, gt[5]))
        mem.SetProjection(ds.GetProjection() or wkt_crs)
        srs = osr.SpatialReference()
        srs.ImportFromWkt(ds.GetProjection() or wkt_crs)
        ods = ogr.GetDriverByName("Memory").CreateDataSource("m")
        olyr = ods.CreateLayer("s", srs=srs)
        olyr.CreateField(ogr.FieldDefn("c", ogr.OFTInteger))
        olyr.CreateField(ogr.FieldDefn("g", ogr.OFTInteger))
        for wkt, c, gid in feats:
            of = ogr.Feature(olyr.GetLayerDefn())
            of.SetGeometry(ogr.CreateGeometryFromWkt(wkt))
            of.SetField("c", c)
            of.SetField("g", gid)
            olyr.CreateFeature(of)
        gdal.RasterizeLayer(mem, [1], olyr, options=["ATTRIBUTE=c"])
        gdal.RasterizeLayer(mem, [2], olyr, options=["ATTRIBUTE=g"])
        cls = mem.GetRasterBand(1).ReadAsArray()
        grp = mem.GetRasterBand(2).ReadAsArray()
        stack = np.stack([ds.GetRasterBand(b).ReadAsArray(x0, y0, ww, wh).astype("float32") for b in band_list], -1)
        valid = cls > 0
        for i, nv in enumerate(nod):
            if nv is not None:
                valid &= stack[..., i] != nv
        valid &= np.isfinite(stack).all(-1)
        X, y, g = stack[valid], cls[valid] - 1, grp[valid]
        if canceled():
            return None
        counts = np.bincount(y, minlength=len(names))
        missing = [names[i] for i, n in enumerate(counts) if n == 0]
        if missing:
            raise ToolError("Ninguna muestra válida de: %s (¿caen fuera de la imagen o en píxeles sin datos?)."
                            % ", ".join(missing))
        progress(10, "Preparando muestras")
        rng = np.random.default_rng(42)
        # Validación: se apartan polígonos completos (~30 %) si hay al menos 2 por clase; si no, píxeles.
        test = np.zeros(len(y), dtype=bool)
        by_feature = True
        for k in range(len(names)):
            gids = np.unique(g[y == k])
            if len(gids) >= 2:
                hold = rng.choice(gids, max(1, int(round(len(gids) * 0.3))), replace=False)
                test |= (y == k) & np.isin(g, hold)
            else:
                by_feature = False
                idx = np.where(y == k)[0]
                if len(idx) >= 5:
                    test[rng.choice(idx, max(1, len(idx) // 3), replace=False)] = True
        train = ~test

        def cap(mask, per_class):
            keep = np.zeros(len(y), dtype=bool)
            for k in range(len(names)):
                idx = np.where(mask & (y == k))[0]
                if len(idx) > per_class:
                    idx = rng.choice(idx, per_class, replace=False)
                keep[idx] = True
            return keep

        tr = cap(train, 15000)
        te = cap(test, 10000)
        if not tr.any():
            tr = cap(np.ones(len(y), dtype=bool), 15000)
        from joblib import parallel_backend
        from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier, RandomForestClassifier
        candidates = {"Random Forest": lambda: RandomForestClassifier(n_estimators=150, n_jobs=-1, random_state=0,
                                                                     min_samples_leaf=2)}
        if model == "auto":
            candidates["Extra Trees"] = lambda: ExtraTreesClassifier(n_estimators=200, n_jobs=-1, random_state=0)
            candidates["Gradient Boosting"] = lambda: HistGradientBoostingClassifier(max_iter=200, random_state=0)
        tried = {}
        best = None
        with parallel_backend("threading"):
            for i, (label, make) in enumerate(candidates.items()):
                if canceled():
                    return None
                progress(15 + 25 * i / len(candidates), "Entrenando %s" % label)
                clf = make().fit(X[tr], y[tr])
                if te.any():
                    acc = float((clf.predict(X[te]) == y[te]).mean())
                    tried[label] = acc
                    if best is None or acc > tried[best[0]]:
                        best = (label, clf)
                else:
                    best = (label, clf)
            label, clf = best
            oa = kappa = None
            per_class = ""
            if te.any():
                oa, kappa, per_class, _ = confusion_report(y[te], clf.predict(X[te]), names)
            # Modelo final con todas las muestras
            progress(45, "Ajustando el modelo final")
            allk = cap(np.ones(len(y), dtype=bool), 20000)
            final = candidates[label]().fit(X[allk], y[allk])
            drv = gdal.GetDriverByName("GTiff")
            out = drv.Create(out_path, W, H, 1, gdal.GDT_Byte, ["COMPRESS=LZW", "TILED=YES"])
            out.SetGeoTransform(gt)
            out.SetProjection(ds.GetProjection() or wkt_crs)
            ob = out.GetRasterBand(1)
            ob.SetNoDataValue(0)
            row_area = _row_areas(gt, ds.GetProjection() or wkt_crs, H)
            areas = {}
            step = max(1, int(4e6 // max(W * len(band_list), 1)))
            for r0 in range(0, H, step):
                if canceled():
                    out = None
                    return None
                rh = min(step, H - r0)
                block = np.stack([ds.GetRasterBand(b).ReadAsArray(0, r0, W, rh).astype("float32")
                                  for b in band_list], -1)
                ok = np.isfinite(block).all(-1)
                for i, nv in enumerate(nod):
                    if nv is not None:
                        ok &= block[..., i] != nv
                ok &= ~(block == 0).all(-1)
                res = np.zeros((rh, W), dtype=np.uint8)
                if ok.any():
                    res[ok] = final.predict(block[ok]).astype(np.uint8) + 1
                ob.WriteArray(res, 0, r0)
                for k in range(1, len(names) + 1):
                    m = res == k
                    if m.any():
                        areas[k] = areas.get(k, 0.0) + float((m.sum(1) * row_area[r0:r0 + rh]).sum())
                progress(50 + 50 * (r0 + rh) / H, "Clasificando")
            ob.FlushCache()
            out = None
        validation = ("~30% de los polígonos de muestra, que el modelo no vio" if by_feature else
                      "un tercio de los píxeles de muestra (optimista: dibuja 2 o más polígonos por clase para una "
                      "evaluación más honesta)")
        return {"oa": oa, "kappa": kappa, "per_class": per_class, "areas": areas, "model": label, "tried": tried,
                "n_train": int(tr.sum()), "validation": validation}

    # ------------------------------------------------------------------ agua / inundación
    @reg.tool("water_mask",
              "Extrae el agua de una imagen y mide su superficie. Óptica: NDWI (bandas verde e infrarrojo cercano) o "
              "MNDWI (verde e infrarrojo de onda corta). Radar SAR (una banda, retrodispersión): el agua es oscura. "
              "El umbral se calcula solo (Otsu) salvo que se indique. Para inundaciones: hazla antes y después y "
              "compáralas con detect_change.",
              [Param("image", "string", "capa ráster"),
               Param("method", "string", "método", required=False, default="auto",
                     enum=["auto", "ndwi", "mndwi", "sar"]),
               Param("green_band", "integer", "banda verde", required=False),
               Param("nir_band", "integer", "banda infrarrojo cercano", required=False),
               Param("swir_band", "integer", "banda infrarrojo de onda corta (MNDWI)", required=False),
               Param("band", "integer", "banda SAR", required=False),
               Param("threshold", "number", "umbral manual", required=False),
               Param("output_name", "string", "nombre del resultado", required=False)],
              risk=RISK_EDIT, aliases={"layer": "image", "raster": "image", "imagen": "image", "metodo": "method",
                                       "verde": "green_band", "green": "green_band", "nir": "nir_band",
                                       "swir": "swir_band", "umbral": "threshold", "banda": "band"})
    def water_mask(image, method="auto", green_band=None, nir_band=None, swir_band=None, band=None, threshold=None,
                   output_name=None):
        img = _raster(image)
        path = _gdal_path(img)
        n = img.bandCount()
        g, nir, sw, b = (_band_arg(img, green_band, "verde"), _band_arg(img, nir_band, "infrarrojo cercano"),
                         _band_arg(img, swir_band, "infrarrojo de onda corta"), _band_arg(img, band, "SAR"))
        note = ""
        if method == "auto":
            if sw and g:
                method = "mndwi"
            elif g and nir:
                method = "ndwi"
            elif n == 1 or b:
                method = "sar"
            elif n >= 4:
                # Orden típico según el número de bandas (se avisa en el mensaje para que lo corrijan si no es así).
                guess = (3, 8, "Sentinel-2 (B1…B12)") if n >= 12 else (3, 5, "Landsat 8/9") if n >= 6 else \
                    (2, 5, "azul, verde, rojo, borde rojo, infrarrojo") if n == 5 else \
                    (2, 4, "azul, verde, rojo, infrarrojo")
                method, g, nir = "ndwi", g or guess[0], nir or guess[1]
                note = (" Supuse el orden de bandas de %s (verde = %d, infrarrojo = %d); si tu imagen tiene otro "
                        "orden, dime cuál es la verde y cuál la infrarroja." % (guess[2], g, nir))
            else:
                raise ToolError("'%s' tiene %d bandas y ninguna es infrarroja: para el agua necesito verde + "
                                "infrarrojo (NDWI), verde + SWIR (MNDWI) o una banda de radar. ¿Qué banda es cada una?"
                                % (img.name(), n))
        if method == "ndwi" and not (g and nir):
            raise ToolError("Para NDWI dime la banda verde y la infrarroja cercana (green_band, nir_band).")
        if method == "mndwi" and not (g and sw):
            raise ToolError("Para MNDWI dime la banda verde y la de infrarrojo de onda corta (green_band, swir_band).")
        if method == "sar":
            b = b or 1
        _check_size(img, 2)
        out_path = _temp("agua.tif")

        def work(progress, canceled):
            import numpy as np
            from osgeo import gdal
            ds = gdal.Open(path)
            W, H = ds.RasterXSize, ds.RasterYSize

            def read(k):
                bd = ds.GetRasterBand(k)
                a = bd.ReadAsArray().astype("float32")
                nv = bd.GetNoDataValue()
                if nv is not None:
                    a[a == nv] = np.nan
                return a
            progress(10, "Leyendo bandas")
            converted = False
            if method in ("ndwi", "mndwi"):
                from . import reflectance
                role, number = ("nir", nir) if method == "ndwi" else ("swir1", sw)
                if g == number:
                    raise ToolError("Indica dos bandas distintas para el índice de agua.")
                idx, notes = reflectance.calculate(method, {"green": (ds, g), role: (ds, number)})
                water_low = False
            else:
                idx = read(b)
                valid = idx[np.isfinite(idx)]
                if valid.size and np.nanmedian(valid) > 0 and np.nanmax(valid) < 5:   # lineal -> dB
                    with np.errstate(divide="ignore", invalid="ignore"):
                        idx = 10 * np.log10(np.where(idx > 0, idx, np.nan))
                    converted = True
                try:
                    from scipy.ndimage import median_filter
                    filled = np.where(np.isfinite(idx), idx, np.nanmedian(idx))
                    smooth = median_filter(filled, size=3)
                    idx = np.where(np.isfinite(idx), smooth, np.nan)
                except Exception:  # noqa: BLE001 - sin scipy se usa sin filtrar
                    pass
                water_low = True
            if canceled():
                return None
            progress(50, "Calculando umbral")
            sample = idx[np.isfinite(idx)].ravel()[::max(1, idx.size // 2000000)]
            if threshold is not None:
                thr = float(threshold)
            elif water_low:
                thr = otsu(sample)
            else:
                # Índices de agua: con vegetación, suelo y ciudad el histograma tiene varios grupos y Otsu puede
                # separar «vegetación» del resto; entonces se vuelve a dividir el grupo alto. Límites razonables.
                thr = otsu(sample)
                if thr < -0.15:
                    upper = sample[sample > thr]
                    thr = otsu(upper) if upper.size > 50 else 0.0
                if not -0.3 <= thr <= 0.6:
                    thr = 0.0
            water = (idx < thr) if water_low else (idx > thr)
            res = np.where(np.isfinite(idx), np.where(water, 1, 2), 0).astype(np.uint8)
            out = gdal.GetDriverByName("GTiff").Create(out_path, W, H, 1, gdal.GDT_Byte, ["COMPRESS=LZW"])
            out.SetGeoTransform(ds.GetGeoTransform())
            out.SetProjection(ds.GetProjection())
            ob = out.GetRasterBand(1)
            ob.SetNoDataValue(0)
            if method in ("ndwi", "mndwi"):
                out.SetMetadataItem("OWEN_METHOD", method + " | " + " | ".join(notes))
            ob.WriteArray(res)
            out = None
            row_area = _row_areas(ds.GetGeoTransform(), ds.GetProjection(), H)
            area = float(((res == 1).sum(1) * row_area).sum())
            share = float((res == 1).sum()) / max(int((res > 0).sum()), 1)
            return {"thr": thr, "area": area, "share": share, "db": converted}

        info = _run(work, "Máscara de agua de %s" % img.name())
        name = output_name or "Agua en %s" % img.name()
        _add_classified(out_path, name, [(1, "Agua", "#2b7bd6"), (2, "Sin agua", "#00000000")])
        how = {"ndwi": "NDWI (verde %s, infrarrojo %s)" % (g, nir), "mndwi": "MNDWI (verde %s, SWIR %s)" % (g, sw),
               "sar": "retrodispersión SAR banda %s%s" % (b, " en dB" if info["db"] else "")}[method]
        rule = "<" if method == "sar" else ">"
        return {"message": "Extraje el agua de '%s' con %s %s %.3f (%s): '%s'. Agua: %s (%.1f%% de la imagen).%s"
                           % (img.name(), how, rule, info["thr"], "umbral manual" if threshold is not None
                              else "umbral automático de Otsu", name, _fmt_area(info["area"]), 100 * info["share"],
                              note),
                "layers": [name], "area_m2": info["area"], "threshold": info["thr"]}

    # ------------------------------------------------------------------ cambio entre fechas
    @reg.tool("detect_change",
              "Compara dos rásters de clases de fechas distintas (máscaras de agua, clasificaciones) y mide qué "
              "cambió: para inundaciones, agua nueva (inundado) / agua que desapareció / agua permanente; para "
              "clasificaciones, las transiciones principales (p. ej. manglar → urbano) con su superficie. "
              "class_name enfoca una sola clase (ganancia/pérdida de 'manglar').",
              [Param("before", "string", "ráster de la fecha anterior"),
               Param("after", "string", "ráster de la fecha posterior"),
               Param("class_name", "string", "clase a seguir (opcional)", required=False),
               Param("output_name", "string", "nombre del resultado", required=False)],
              risk=RISK_EDIT, aliases={"antes": "before", "despues": "after", "layer": "before", "first": "before",
                                       "second": "after", "clase": "class_name", "class": "class_name"})
    def detect_change(before, after, class_name=None, output_name=None):
        lb, la = _raster(before), _raster(after)
        pb, pa = _gdal_path(lb), _gdal_path(la)
        labels = _palette_labels(lb) or _palette_labels(la)
        target = None
        if class_name:
            cn = normalize(class_name)
            hits = [v for v, l in labels.items() if normalize(l) == cn] or \
                   [v for v, l in labels.items() if cn in normalize(l)]
            if not hits:
                try:
                    hits = [int(class_name)]
                except ValueError:
                    raise ToolError("No encuentro la clase '%s'. Clases: %s" % (class_name, ", ".join(
                        labels.values()) or "(sin nombres; usa el número)"))
            target = hits[0]
        _check_size(lb, 3)
        out_path = _temp("cambio.tif")

        def work(progress, canceled):
            import numpy as np
            from osgeo import gdal
            db = gdal.Open(pb)
            gt, W, H = db.GetGeoTransform(), db.RasterXSize, db.RasterYSize
            bounds = (gt[0], gt[3] + H * gt[5], gt[0] + W * gt[1], gt[3])
            da = gdal.Warp("", pa, format="MEM", outputBounds=bounds, width=W, height=H,
                           dstSRS=db.GetProjection(), resampleAlg="near")
            A = db.GetRasterBand(1).ReadAsArray().astype(np.int32)
            B = da.GetRasterBand(1).ReadAsArray().astype(np.int32)
            for arr, d in ((A, db), (B, da)):
                nv = d.GetRasterBand(1).GetNoDataValue()
                if nv is not None:
                    arr[arr == int(nv)] = -1
            valid = (A >= 0) & (B >= 0)
            row_area = _row_areas(gt, db.GetProjection(), H)

            def area(mask):
                return float((mask.sum(1) * row_area).sum())
            progress(50, "Comparando")
            vals = set(np.unique(A[valid]).tolist()) | set(np.unique(B[valid]).tolist())
            binary = target is None and vals <= {0, 1, 2} and len(vals) <= 3
            if target is not None or binary:
                t = target if target is not None else 1
                pa_, pb_ = (A == t) & valid, (B == t) & valid
                res = np.zeros(A.shape, dtype=np.uint8)
                res[valid] = 4
                res[pa_ & pb_] = 3
                res[~pa_ & pb_ & valid] = 1
                res[pa_ & ~pb_ & valid] = 2
                stats = {k: area(res == k) for k in (1, 2, 3)}
                kind = ("focus", t)
            else:
                res = np.where(valid, np.where(A == B, 2, 1), 0).astype(np.uint8)
                pairs = A[valid & (A != B)].astype(np.int64) * 1000 + B[valid & (A != B)]
                trans = []
                if pairs.size:
                    u, c = np.unique(pairs, return_counts=True)
                    order = np.argsort(-c)[:6]
                    px = float(np.mean(row_area))
                    trans = [(int(u[i] // 1000), int(u[i] % 1000), float(c[i]) * px) for i in order]
                stats = {1: area(res == 1), 2: area(res == 2), "trans": trans}
                kind = ("multi", None)
            out = gdal.GetDriverByName("GTiff").Create(out_path, W, H, 1, gdal.GDT_Byte, ["COMPRESS=LZW"])
            out.SetGeoTransform(gt)
            out.SetProjection(db.GetProjection())
            out.GetRasterBand(1).SetNoDataValue(0)
            out.GetRasterBand(1).WriteArray(res)
            out = None
            return {"stats": stats, "kind": kind}

        info = _run(work, "Cambio entre %s y %s" % (lb.name(), la.name()))
        name = output_name or "Cambio %s → %s" % (lb.name(), la.name())
        st = info["stats"]
        if info["kind"][0] == "focus":
            t = info["kind"][1]
            what = labels.get(t, "clase %s" % t)
            w = normalize(what)
            if "agua" in w or "water" in w:
                lbls = ["Agua nueva (inundado)", "Agua que desapareció", "Agua permanente"]
                colors = ["#d7301f", "#fdae61", "#2b7bd6"]
            else:
                lbls = ["Nuevo %s" % what, "%s perdido" % what, "%s sin cambio" % what]
                colors = ["#1a9641", "#d7191c", "#a6a6a6"]
            _add_classified(out_path, name, [(1, lbls[0], colors[0]), (2, lbls[1], colors[1]),
                                             (3, lbls[2], colors[2]), (4, "Sin %s" % what, "#00000000")])
            msg = "Comparé '%s' (antes) con '%s' (después): '%s'. %s: %s; %s: %s; %s: %s." % (
                lb.name(), la.name(), name, lbls[0], _fmt_area(st[1]), lbls[1], _fmt_area(st[2]), lbls[2],
                _fmt_area(st[3]))
        else:
            _add_classified(out_path, name, [(1, "Cambió", "#d7301f"), (2, "Sin cambio", "#00000000")])
            nm = lambda v: labels.get(v, str(v))  # noqa: E731
            trans = "; ".join("%s → %s %s" % (nm(a), nm(b), _fmt_area(s)) for a, b, s in st["trans"])
            msg = "Comparé '%s' con '%s': '%s'. Cambió %s y quedó igual %s. Principales cambios: %s." % (
                lb.name(), la.name(), name, _fmt_area(st[1]), _fmt_area(st[2]), trans or "ninguno")
        areas = ([[lbls[i-1], st[i]/10000] for i in (1, 2, 3)] if info["kind"][0] == "focus" else
                 [["Cambió", st[1]/10000], ["Sin cambio", st[2]/10000]])
        return {"message": msg, "layers": [name], "areas_ha": areas}

    # ------------------------------------------------------------------ superposición ponderada
    @reg.tool("weighted_overlay",
              "Superposición ponderada (análisis multicriterio) para mapas de susceptibilidad o aptitud: "
              "deslizamientos (pendiente, litología, distancia a ríos…), inundación, incendios. Cada ráster se "
              "reclasifica en niveles 1..n por cuantiles; 'invert' indica las capas donde un valor BAJO significa "
              "más susceptibilidad (p. ej. distancia a ríos, altitud para inundación). Resultado: niveles Muy baja… "
              "Muy alta con la superficie de cada uno.",
              [Param("layers", "array", "capas ráster (criterios)"),
               Param("weights", "array", "pesos en el mismo orden (por defecto iguales)", required=False),
               Param("invert", "array", "capas donde menos valor = más susceptible", required=False),
               Param("classes", "integer", "número de niveles (3 a 5)", required=False, default=5),
               Param("output_name", "string", "nombre del resultado", required=False)],
              risk=RISK_EDIT, aliases={"capas": "layers", "criterios": "layers", "pesos": "weights",
                                       "invertir": "invert", "niveles": "classes", "levels": "classes"})
    def weighted_overlay(layers, weights=None, invert=None, classes=5, output_name=None):
        lyrs = [_raster(x) for x in layers]
        if len(lyrs) < 2:
            raise ToolError("La superposición ponderada necesita al menos dos capas (criterios).")
        classes = int(classes or 5)
        if classes not in _LEVELS:
            raise ToolError("Usa entre 3 y 5 niveles.")
        if weights:
            try:
                w = [float(x) for x in weights]
            except (TypeError, ValueError):
                raise ToolError("Los pesos deben ser números.")
            if len(w) != len(lyrs):
                raise ToolError("Diste %d pesos para %d capas." % (len(w), len(lyrs)))
            if any(x < 0 for x in w) or sum(w) <= 0:
                raise ToolError("Los pesos deben ser positivos.")
        else:
            w = [1.0] * len(lyrs)
        total = sum(w)
        w = [x / total for x in w]
        inv_ids = {qtools.resolve_layer(x).id() for x in (invert or [])}
        paths = [_gdal_path(l) for l in lyrs]
        inv = [l.id() in inv_ids for l in lyrs]
        _check_size(lyrs[0], len(lyrs) + 1)
        out_path = _temp("susceptibilidad.tif")

        def work(progress, canceled):
            import numpy as np
            from osgeo import gdal
            ref = gdal.Open(paths[0])
            gt, W, H = ref.GetGeoTransform(), ref.RasterXSize, ref.RasterYSize
            bounds = (gt[0], gt[3] + H * gt[5], gt[0] + W * gt[1], gt[3])
            score = np.zeros((H, W), dtype="float32")
            valid = np.ones((H, W), dtype=bool)
            for i, p in enumerate(paths):
                if canceled():
                    return None
                d = ref if i == 0 else gdal.Warp("", p, format="MEM", outputBounds=bounds, width=W, height=H,
                                                 dstSRS=ref.GetProjection(), resampleAlg="bilinear")
                band = d.GetRasterBand(1)
                a = band.ReadAsArray().astype("float32")
                nv = band.GetNoDataValue()
                ok = np.isfinite(a) if nv is None else (np.isfinite(a) & (a != nv))
                valid &= ok
                qs = np.nanpercentile(a[ok], np.linspace(0, 100, classes + 1)[1:-1]) if ok.any() else []
                lvl = np.digitize(a, qs).astype("float32") + 1
                if inv[i]:
                    lvl = classes + 1 - lvl
                score += w[i] * lvl
                progress(10 + 70 * (i + 1) / len(paths), "Criterio %d" % (i + 1))
            cat = np.where(valid, np.clip(np.rint(score), 1, classes), 0).astype(np.uint8)
            out = gdal.GetDriverByName("GTiff").Create(out_path, W, H, 1, gdal.GDT_Byte, ["COMPRESS=LZW"])
            out.SetGeoTransform(gt)
            out.SetProjection(ref.GetProjection())
            out.GetRasterBand(1).SetNoDataValue(0)
            out.GetRasterBand(1).WriteArray(cat)
            out = None
            row_area = _row_areas(gt, ref.GetProjection(), H)
            return {k: float(((cat == k).sum(1) * row_area).sum()) for k in range(1, classes + 1)}

        areas = _run(work, "Superposición ponderada")
        name = output_name or "Susceptibilidad"
        levels = _LEVELS[classes]
        _add_classified(out_path, name, [(i + 1, levels[i], _LEVEL_COLORS[classes][i]) for i in range(classes)])
        weights_txt = ", ".join("%s %.0f%%%s" % (l.name(), 100 * x, " (invertida)" if v else "")
                                for l, x, v in zip(lyrs, w, inv))
        dist = ", ".join("%s %s" % (levels[k - 1], _fmt_area(a)) for k, a in areas.items())
        return {"message": "Combiné %d criterios (%s) en '%s', %d niveles por cuantiles. Superficie: %s."
                           % (len(lyrs), weights_txt, name, classes, dist), "layers": [name]}

    # ------------------------------------------------------------------ modelos preentrenados ONNX
    def _zoo_key(name):
        n = normalize(name).replace("-", " ").strip()
        if n in MODEL_ZOO:
            return n
        if n.replace(" ", "_") in MODEL_ZOO:
            return n.replace(" ", "_")
        for alias, key in _ZOO_ALIASES.items():
            if alias == n or alias in n.split() or n in alias:
                return key
        return None

    @reg.tool("download_ai_model",
              "Descarga un modelo de IA preentrenado (ONNX, del catálogo de Deepness) para usarlo con run_ai_model: "
              "arboles, autos, aviones, tanques, barcos, edificios, cobertura, cobertura_sentinel2, caminos.",
              [Param("name", "string", "modelo del catálogo", enum=sorted(MODEL_ZOO))],
              risk=RISK_EDIT, aliases={"model": "name", "modelo": "name"})
    def download_ai_model(name):
        key = _zoo_key(name)
        if key is None:
            raise ToolError("No conozco el modelo '%s'. Catálogo: %s." % (name, ", ".join(sorted(MODEL_ZOO))))
        what = MODEL_ZOO[key][2]
        dest = geoai_models.model_path(key)
        if os.path.exists(dest) and os.path.getsize(dest) > 10000:
            return {"message": "El modelo '%s' (%s) ya estaba descargado." % (key, what), "path": dest}

        def work(progress, canceled):
            return geoai_models.download(
                key, lambda done, total, _l: progress(100.0 * done / total if total else 50, "Descargando %s" % key),
                canceled)

        try:
            path, origin = _run(work, "Descargar modelo %s" % key)
        except ToolError:
            raise
        except InterruptedError:
            raise ToolError("Descarga detenida por el usuario.")
        except Exception as exc:  # noqa: BLE001
            raise ToolError("No pude descargar '%s': %s" % (key, exc))
        return {"message": "Descargué el modelo '%s' (%s, %.1f MB, desde %s). Úsalo con run_ai_model." % (
            key, what, os.path.getsize(path) / 1e6, "la copia de respaldo" if origin == "respaldo" else
            "el sitio original"), "path": path}

    def _model_path(model):
        if model and os.path.exists(model):
            return model
        key = _zoo_key(model or "")
        if key:
            p = os.path.join(_models_dir(), key + ".onnx")
            if os.path.exists(p):
                return p
            raise ToolError("El modelo '%s' no está descargado. Puedo descargarlo con download_ai_model." % key)
        p = os.path.join(_models_dir(), (model or "") + ".onnx")
        if os.path.exists(p):
            return p
        raise ToolError("No encuentro el modelo '%s'. Da la ruta a un archivo .onnx o uno del catálogo: %s."
                        % (model, ", ".join(sorted(MODEL_ZOO))))

    @reg.tool("run_ai_model",
              "Aplica un modelo de IA preentrenado ONNX (formato Deepness) a una imagen por teselas: segmentación "
              "(edificios y caminos → polígonos; cobertura → ráster de clases) o detección de objetos (árboles, autos, aviones, "
              "barcos → polígonos con clase, confianza y revisión). Remuestrea la imagen a la resolución del modelo. area "
              "'vista' procesa solo lo que se ve en pantalla (recomendado en imágenes grandes).",
              [Param("image", "string", "capa ráster (ortofoto o imagen de satélite, RGB)"),
               Param("model", "string", "modelo del catálogo (arboles, autos, edificios…) o ruta a un .onnx"),
               Param("area", "string", "'vista', una capa de polígonos o vacío para toda la imagen", required=False),
               Param("confidence", "number", "confianza mínima 0-1", required=False),
               Param("output", "string", "poligonos (un polígono por objeto) o raster (mapa de clases)", required=False, default="auto",
                     enum=["auto", "poligonos", "raster"]),
               Param("min_area", "number", "superficie mínima del objeto en m²", required=False),
               Param("output_name", "string", "nombre del resultado", required=False)],
              risk=RISK_EDIT, aliases={"layer": "image", "raster": "image", "imagen": "image", "modelo": "model",
                                       "extent": "area", "zona": "area", "mask": "area", "confianza": "confidence",
                                       "threshold": "confidence", "umbral": "confidence", "salida": "output", "area_minima": "min_area",
                                       "min_size": "min_area"})
    def run_ai_model(image, model, area=None, confidence=None, output="auto", min_area=None, output_name=None):
        import importlib.util
        if importlib.util.find_spec("onnxruntime") is None:
            raise ToolError("Falta onnxruntime para usar modelos preentrenados. Puedo instalarlo con "
                            "install_ai_package (unos 15 MB).")
        if confidence is not None and not 0 < float(confidence) < 1:
            raise ToolError("La confianza mínima va entre 0 y 1, por ejemplo 0.5.")
        if min_area is not None and float(min_area) < 0:
            raise ToolError("La superficie mínima no puede ser negativa.")
        img = _raster(image)
        mpath = _model_path(model)
        how = (output, min_area, area)
        render_note = ""
        if not _is_local(img):
            # Mapa base o servicio (Google, Esri, WMS/XYZ): se «fotografía» la zona a la resolución del modelo.
            path, render_note, utm_crs = _render_layer(img, area, mpath)
            out_path = _temp("modelo_ia.tif")

            def work(progress, canceled):
                return _infer(path, mpath, None, utm_crs.toWkt(), None, confidence, out_path, progress, canceled)
            info = _run(work, "Modelo %s" % os.path.basename(mpath))
            info["note"] = render_note + info["note"]
            return _ai_result(info, img, mpath, output_name, how)
        path = _gdal_path(img)
        # Zona a procesar, en el SRC de la imagen
        bounds = None
        if area:
            from .geo_tools import is_view
            if is_view(area):
                c = qtools.iface.mapCanvas()
                ext = QgsCoordinateTransform(c.mapSettings().destinationCrs(), img.crs(),
                                             QgsProject.instance()).transformBoundingBox(QgsRectangle(c.extent()))
            else:
                poly = _vector(area)
                ext = QgsCoordinateTransform(poly.crs(), img.crs(), QgsProject.instance()).transformBoundingBox(
                    poly.extent())
            ext = ext.intersect(img.extent())
            if ext.isEmpty():
                raise ToolError("La zona indicada no se encima con '%s'." % img.name())
            bounds = (ext.xMinimum(), ext.yMinimum(), ext.xMaximum(), ext.yMaximum())
        crs_wkt = img.crs().toWkt()
        is_geo = img.crs().isGeographic()
        utm = None
        if is_geo:
            from .geo_tools import utm_for
            utm = utm_for(img)
        out_path = _temp("modelo_ia.tif")

        def work(progress, canceled):
            return _infer(path, mpath, bounds, crs_wkt, utm, confidence, out_path, progress, canceled)

        info = _run(work, "Modelo %s" % os.path.basename(mpath))
        return _ai_result(info, img, mpath, output_name, how)

    def _ai_result(info, img, mpath, output_name, how=("auto", None, None)):
        base = os.path.splitext(os.path.basename(mpath))[0]
        if base in geoai_models.EXPERIMENTAL:
            info["note"] += (" Este modelo es experimental: clasifica bloques de 640 m y fue entrenado con Sentinel-2 "
                             "L1C de Europa (13 bandas, sin corrección atmosférica); con L2A o fuera de Europa se "
                             "equivoca mucho. Para cobertura confiable usa classify_image con tus muestras.")
        name = output_name or "%s en %s" % (base, img.name())
        from . import object_tools
        from ..core import objects
        output, min_area, area = how
        from .geo_tools import is_view
        inside = _vector(area) if area and not is_view(area) else None
        zone = QgsGeometry.fromRect(QgsRectangle(*info["zone"]))
        single = info["type"] == "segmentation" and info["n_objects"] == 1
        if output == "poligonos" and info["type"] == "segmentation" and not single:
            raise ToolError("El modelo '%s' distingue varias clases y entrega un mapa. Úsalo como ráster y conviértelo con vectorize_image." % base)
        if single and output != "raster":
            smallest, square = objects.SHAPES.get(base, (10.0, False))
            smallest = smallest if min_area is None else float(min_area)
            step = info["res_cm"] / 100.0
            pixel = info["pixel_m2"]
            shapes = _run(lambda progress, canceled: objects.trace(info["mask"], info["probability"], info["gt"], info["crs_wkt"], smallest, pixel, canceled),
                          "Contornos de %s" % base)
            kind = info["names"][-1]
            lyr = object_tools.add_objects(qtools, name, info["crs_wkt"],
                                           [(object_tools._shape(w, step * 1.2, square), kind, c) for w, c in shapes], zone, inside)
            total = sum(f["area_m2"] or 0 for f in lyr.getFeatures())
            return {"message": "Apliqué el modelo '%s' a '%s': %d objetos en '%s', %s en total. Quité los de menos de %g m². Los objetos pegados "
                               "pueden salir unidos en un solo polígono.%s%s" % (
                                   base, img.name(), lyr.featureCount(), name, _fmt_area(total), smallest, info["note"], _REVIEW_TIP),
                    "layers": [name], "count": lyr.featureCount()}
        if info["type"] == "segmentation":
            names = info["names"]
            classes = [(i + 1, n, "#00000000" if i == 0 and normalize(n) in ("background", "fondo", "other",
                                                                             "otros", "_background")
                        else class_color(n, i)) for i, n in enumerate(names)]
            _add_classified(info["path"], name, classes)
            areas = ", ".join("%s %s" % (names[k - 1], _fmt_area(a)) for k, a in sorted(info["areas"].items())
                              if a > 0 and not (k == 1 and classes[0][2] == "#00000000"))
            return {"message": "Apliqué el modelo '%s' (segmentación, %s px de %.0f cm) a '%s': '%s'. Superficie: "
                               "%s.%s" % (base, info["tile"], info["res_cm"], img.name(), name, areas or "nada",
                                          info["note"]), "layers": [name]}
        # detección -> polígonos
        dets = info["dets"]
        if min_area:
            pixel = info["pixel_m2"] / abs(info["gt"][1] * info["gt"][5])
            dets = [d for d in dets if (d[2] - d[0]) * (d[3] - d[1]) * pixel >= float(min_area)]
        lyr = object_tools.add_objects(qtools, name, info["crs_wkt"], [
            (QgsGeometry.fromRect(QgsRectangle(x0, y0, x1, y1)), cname, round(float(conf), 3)) for x0, y0, x1, y1, conf, cname in dets], zone, inside)
        dets = [(0, 0, 0, 0, 0, f["clase"]) for f in lyr.getFeatures()]
        from collections import Counter
        cnt = Counter(d[5] for d in dets)
        summary = ", ".join("%d %s" % (v, _plural(k) if v != 1 else k) for k, v in cnt.most_common()) or \
            "ningún objeto"
        return {"message": "Apliqué el modelo '%s' (detección, confianza ≥ %.2f) a '%s': %s en '%s'.%s"
                           % (base, info["conf"], img.name(), summary, name, info["note"] + (_REVIEW_TIP if dets else "")),
                "layers": [name], "count": len(dets)}

    def _is_local(lyr):
        from osgeo import gdal
        if lyr.providerType() != "gdal":
            return False
        path = lyr.source().split("|")[0]
        return not path.lower().startswith(("http", "/vsicurl", "wms:", "<gdal_wms")) and gdal.Open(path) is not None

    def _render_layer(lyr, area, mpath, res=None):
        """Dibuja la capa (mapa base, WMS, XYZ…) en la zona pedida a la resolución del modelo y la guarda como
        GeoTIFF en UTM. Devuelve (ruta, nota, SRC)."""
        import numpy as np
        from osgeo import gdal
        from qgis.core import QgsMapRendererSequentialJob, QgsMapSettings
        from qgis.PyQt.QtCore import QSize
        from qgis.PyQt.QtGui import QImage
        from .geo_tools import is_view
        canvas = qtools.iface.mapCanvas()
        if area and not is_view(area):
            poly = _vector(area)
            src_crs, ext = poly.crs(), QgsRectangle(poly.extent())
        else:
            src_crs, ext = canvas.mapSettings().destinationCrs(), QgsRectangle(canvas.extent())
        wgs = QgsCoordinateReferenceSystem("EPSG:4326")
        c = QgsCoordinateTransform(src_crs, wgs, QgsProject.instance()).transform(ext.center())
        zone = min(max(int((c.x() + 180) // 6) + 1, 1), 60)
        utm = QgsCoordinateReferenceSystem("EPSG:%d" % ((32600 if c.y() >= 0 else 32700) + zone))
        box = QgsCoordinateTransform(src_crs, utm, QgsProject.instance()).transformBoundingBox(ext)
        key = os.path.splitext(os.path.basename(mpath))[0]
        if res == "vista":      # un poco más fino que lo que se ve en pantalla (para vectorizar)
            res = box.width() / max(canvas.width() * 1.5, 1)
        elif not res:
            res = float(geoai_models.DEFAULT_RES_CM.get(key, 30)) / 100.0
        w, h = int(round(box.width() / res)), int(round(box.height() / res))
        limit = 6000
        if max(w, h) > limit:
            raise ToolError("'%s' es un mapa base y la zona es muy grande para el modelo (%.0f × %.0f m a %.0f cm por "
                            "píxel). Acércate a la zona que te interesa y vuelve a pedirlo." % (
                                lyr.name(), box.width(), box.height(), res * 100))
        if min(w, h) < 32:
            raise ToolError("La zona es demasiado pequeña: aléjate un poco y vuelve a pedirlo.")
        ms = QgsMapSettings()
        ms.setLayers([lyr])
        ms.setDestinationCrs(utm)
        ms.setExtent(box)
        ms.setOutputSize(QSize(w, h))
        job = QgsMapRendererSequentialJob(ms)
        job.start()
        job.waitForFinished()
        fmt = getattr(QImage, "Format_RGB888", None) or QImage.Format.Format_RGB888
        image = job.renderedImage().convertToFormat(fmt)
        ptr = image.constBits()
        try:
            ptr.setsize(image.sizeInBytes() if hasattr(image, "sizeInBytes") else image.byteCount())
        except AttributeError:
            pass
        arr = np.frombuffer(ptr, np.uint8).reshape(image.height(), image.bytesPerLine())
        arr = arr[:, :image.width() * 3].reshape(image.height(), image.width(), 3)
        ext2 = ms.visibleExtent()
        path = _temp("vista_%s.tif" % key)
        ds = gdal.GetDriverByName("GTiff").Create(path, image.width(), image.height(), 3, gdal.GDT_Byte,
                                                  ["COMPRESS=DEFLATE"])
        ds.SetGeoTransform((ext2.xMinimum(), ext2.width() / image.width(), 0, ext2.yMaximum(), 0,
                            -ext2.height() / image.height()))
        ds.SetProjection(utm.toWkt())
        for i in range(3):
            ds.GetRasterBand(i + 1).WriteArray(arr[..., i])
        ds = None
        if not arr.any():
            raise ToolError("'%s' no se dibujó (¿sin conexión o fuera de la zona?). Revisa que se vea en el mapa." %
                            lyr.name())
        note = " Usé lo que se ve de '%s' (%.0f × %.0f m)." % (lyr.name(), box.width(), box.height())
        return path, note, utm

    def _infer(path, mpath, bounds, crs_wkt, utm, confidence, out_path, progress, canceled):
        import numpy as np
        import onnxruntime as ort
        from osgeo import gdal
        ready = ort.get_available_providers()
        try:                   # con tarjeta gráfica si su biblioteca está instalada; si falla, con el procesador
            sess = ort.InferenceSession(mpath, providers=[p for p in ("CUDAExecutionProvider", "DmlExecutionProvider", "CPUExecutionProvider")
                                                          if p in ready])
        except Exception:  # noqa: BLE001
            sess = ort.InferenceSession(mpath, providers=["CPUExecutionProvider"])
        meta = sess.get_modelmeta().custom_metadata_map

        def m(key, default=None):
            if key not in meta:
                return default
            try:
                return json.loads(meta[key])
            except Exception:  # noqa: BLE001
                try:
                    import ast
                    return ast.literal_eval(meta[key])
                except Exception:  # noqa: BLE001
                    return meta[key]
        mtype = str(m("model_type", "") or "").lower()
        inp = sess.get_inputs()[0]
        shape = inp.shape
        channels = shape[1] if isinstance(shape[1], int) else 3
        tile = shape[-1] if isinstance(shape[-1], int) else int(m("tile_size", 512) or 512)
        overlap = int(m("tiles_overlap", 15) or 15)
        res_cm = m("resolution", None)
        if res_cm is None:      # algunos modelos del catálogo no lo traen en sus metadatos
            from ..core.geoai_models import DEFAULT_RES_CM
            res_cm = DEFAULT_RES_CM.get(os.path.splitext(os.path.basename(mpath))[0])
        names_meta = m("class_names", None) or m("names", None)
        if isinstance(names_meta, list):
            names_meta = names_meta[0] if names_meta and isinstance(names_meta[0], dict) else \
                {str(i): v for i, v in enumerate(names_meta)}
        class_names = [_ES.get(str(v).strip().lower(), str(v)) for _, v in
                       sorted((names_meta or {}).items(), key=lambda kv: int(kv[0]))]
        mean, std = m("standardization_mean", None), m("standardization_std", None)
        raw = False
        ms = m("mean_std", None)          # modelos multiespectrales: valores crudos estandarizados (p. ej. Sentinel-2)
        if isinstance(ms, dict) and ms.get("mean") and ms.get("std"):
            mean, std, raw = ms["mean"], ms["std"], True
        note = ""
        # 1) Imagen remuestreada a la resolución del modelo (en metros)
        progress(3, "Preparando imagen")
        src = gdal.Open(path)
        warp = {"format": "MEM", "resampleAlg": "bilinear"}
        if utm is not None:
            warp["dstSRS"] = utm
        if bounds is not None:
            warp["outputBounds"] = bounds
            warp["outputBoundsSRS"] = crs_wkt
        if res_cm:
            warp["xRes"] = warp["yRes"] = float(res_cm) / 100.0
        if utm is None and not res_cm and bounds is None:
            ds = src
        else:
            ds = gdal.Warp("", src, **warp)
        if ds is None:
            raise ToolError("No pude preparar la imagen para el modelo.")
        W, H = ds.RasterXSize, ds.RasterYSize
        if W * H > 120e6:
            raise ToolError("La zona es muy grande para el modelo (%d x %d píxeles a %s cm). Procesa solo la vista "
                            "(area 'vista') o un polígono." % (W, H, res_cm or "?"))
        nb = min(ds.RasterCount, channels)
        if ds.RasterCount < channels:
            raise ToolError("El modelo espera %d bandas y la imagen tiene %d." % (channels, ds.RasterCount))
        arr = np.zeros((H, W, channels), dtype=np.float32 if raw else np.uint8)
        for i in range(nb):
            band = ds.GetRasterBand(i + 1)
            a = band.ReadAsArray()
            if raw:
                a = a.astype("float32")
                nv = band.GetNoDataValue()
                a[~np.isfinite(a) if nv is None else (~np.isfinite(a) | (a == nv))] = 0
            elif a.dtype != np.uint8:
                a = a.astype("float32")
                nv = band.GetNoDataValue()
                ok = np.isfinite(a) if nv is None else (np.isfinite(a) & (a != nv))
                lo, hi = (np.percentile(a[ok], [2, 98]) if ok.any() else (0, 1))
                a = np.clip((a - lo) / max(hi - lo, 1e-6) * 255, 0, 255).astype(np.uint8)
                note = " La imagen no era de 8 bits: la estiré a 0-255 (2-98 %)."
            arr[..., i] = a
        if res_cm is None:
            note += " El modelo no indica su resolución; usé la de la imagen."
        else:
            sgt = src.GetGeoTransform()
            native = abs(sgt[1]) * (111320.0 * math.cos(math.radians(sgt[3])) if utm is not None else 1.0)
            if native > 2.0 * float(res_cm) / 100.0:
                note += (" Ojo: la imagen tiene ~%.0f cm por píxel y el modelo se entrenó con %.0f cm; la amplié, "
                         "pero con menos detalle encontrará menos objetos. Funciona mejor con imágenes de dron o "
                         "aéreas de esa resolución." % (native * 100, float(res_cm)))
        gt = ds.GetGeoTransform()
        zone = (gt[0], gt[3] + H * gt[5], gt[0] + W * gt[1], gt[3])
        stride = max(1, int(tile * (1 - overlap / 100.0)))
        margin = (tile - stride) // 2
        ys = list(range(0, max(H - tile, 0) + 1, stride)) or [0]
        xs = list(range(0, max(W - tile, 0) + 1, stride)) or [0]
        if ys[-1] + tile < H:
            ys.append(H - tile)
        if xs[-1] + tile < W:
            xs.append(W - tile)
        ys = sorted(set(max(0, y) for y in ys))
        xs = sorted(set(max(0, x) for x in xs))
        total = len(ys) * len(xs)

        def prep(t):
            x = t.astype("float32") if raw else t.astype("float32") / 255.0
            if mean is not None and std is not None:
                x = (x - np.array(mean, dtype="float32")[:channels]) / np.array(std, dtype="float32")[:channels]
            return np.transpose(x, (2, 0, 1))[None]

        def get_tile(y, x):
            t = np.zeros((tile, tile, channels), dtype=arr.dtype)
            part = arr[y:y + tile, x:x + tile]
            t[:part.shape[0], :part.shape[1]] = part
            return t, part.shape[0], part.shape[1]
        oshape = sess.get_outputs()[0].shape
        # Sin model_type: salida [1, N, 5+clases] o [1, 4+clases, N] (YOLO) = detección; [1, C, H, W] = segmentación
        is_det = "detect" in mtype or (not mtype and len(oshape) == 3 and all(isinstance(d, int) for d in oshape[1:])
                                       and min(oshape[1:]) <= 100 and max(oshape[1:]) > 300 and
                                       tuple(oshape[1:]) != (tile, tile))
        done = 0
        if not is_det:
            if mtype and "segment" not in mtype:
                raise ToolError("Este modelo es de tipo '%s'; solo uso segmentación y detección." % mtype)
            thr = float(m("seg_thresh", 0.5) or 0.5)
            labels = np.zeros((H, W), dtype=np.uint8)
            chance = None                    # probabilidad del objeto, si el modelo marca un solo tipo
            from ..core.objects import probability
            n_out = None
            for y in ys:
                for x in xs:
                    if canceled():
                        return None
                    t, th, tw = get_tile(y, x)
                    out = np.asarray(sess.run(None, {inp.name: prep(t)})[0])[0]
                    if out.ndim == 2:
                        out = out[None]
                    p = None
                    if out.shape[0] <= 2:          # fondo y un objeto
                        p = probability(out)[-1]
                        cut = float(confidence) if confidence is not None else thr if out.shape[0] == 1 else 0.5
                        lab = (p >= cut).astype(np.uint8) + 1
                        n_out = 2
                    else:
                        lab = out.argmax(0).astype(np.uint8) + 1
                        n_out = out.shape[0]
                    if lab.shape != (tile, tile):
                        from scipy.ndimage import zoom
                        k = (tile / lab.shape[0], tile / lab.shape[1])
                        lab = zoom(lab, k, order=0)
                        p = None if p is None else zoom(p, k, order=1)
                    y0 = 0 if y == 0 else margin
                    x0 = 0 if x == 0 else margin
                    labels[y + y0:y + th, x + x0:x + tw] = lab[y0:th, x0:tw]
                    if p is not None:
                        chance = np.zeros((H, W), dtype="float32") if chance is None else chance
                        chance[y + y0:y + th, x + x0:x + tw] = p[y0:th, x0:tw]
                    done += 1
                    progress(5 + 90 * done / total, "Tesela %d de %d" % (done, total))
            names = class_names or ["clase %d" % i for i in range(n_out or 2)]
            if n_out == 2 and len(names) == 1:
                names = ["fondo"] + names
            names = names + ["clase %d" % i for i in range(len(names), n_out or len(names))]
            drv = gdal.GetDriverByName("GTiff").Create(out_path, W, H, 1, gdal.GDT_Byte, ["COMPRESS=LZW"])
            drv.SetGeoTransform(gt)
            drv.SetProjection(ds.GetProjection())
            drv.GetRasterBand(1).SetNoDataValue(0)
            drv.GetRasterBand(1).WriteArray(labels)
            drv = None
            row_area = _row_areas(gt, ds.GetProjection(), H)
            areas = {k: float(((labels == k).sum(1) * row_area).sum()) for k in range(1, len(names) + 1)}
            return {"type": "segmentation", "path": out_path, "names": names, "areas": areas, "tile": tile,
                    "res_cm": float(res_cm) if res_cm else abs(gt[1]) * 100, "note": note, "n_objects": len(names) - 1, "mask": labels == 2,
                    "probability": chance, "gt": gt, "crs_wkt": ds.GetProjection(), "zone": zone, "pixel_m2": float(row_area.mean())}
        # Detección (YOLO)
        det_type = str(m("det_type", "YOLO_v5_or_v7_default") or "YOLO_v5_or_v7_default").lower()
        conf_t = float(confidence) if confidence is not None else float(m("det_conf", 0.3) or 0.3)
        iou_t = float(m("det_iou_thresh", 0.4) or 0.4)
        boxes, scores, cls, cuts = [], [], [], []
        for y in ys:
            for x in xs:
                if canceled():
                    return None
                t, th, tw = get_tile(y, x)
                out = np.asarray(sess.run(None, {inp.name: prep(t)})[0])[0]
                if "ultralytics" in det_type or "v9" in det_type or (out.shape[0] < out.shape[1] and out.shape[0] < 100):
                    out = out.T
                    cprob = out[:, 4:]
                    sc = cprob.max(1)
                else:
                    if "v6" in det_type:
                        cprob = out[:, 5:]
                        sc = cprob.max(1)
                    else:
                        cprob = out[:, 5:] if out.shape[1] > 5 else np.ones((out.shape[0], 1))
                        sc = out[:, 4] * (cprob.max(1) if out.shape[1] > 6 else 1)
                keep = sc >= conf_t
                if keep.any():
                    o = out[keep]
                    cx, cy, bw, bh = o[:, 0], o[:, 1], o[:, 2], o[:, 3]
                    b = np.stack([cx - bw / 2 + x, cy - bh / 2 + y, cx + bw / 2 + x, cy + bh / 2 + y], 1)
                    boxes.append(b)
                    # ¿la caja toca un borde interior de la tesela? (objeto cortado entre teselas)
                    edge = 3
                    cut = ((b[:, 0] <= x + edge) & (x > 0)) | ((b[:, 2] >= x + tw - edge) & (x + tile < W)) | \
                          ((b[:, 1] <= y + edge) & (y > 0)) | ((b[:, 3] >= y + th - edge) & (y + tile < H))
                    cuts.append(cut)
                    scores.append(sc[keep])
                    cls.append(cprob[keep].argmax(1) if cprob.shape[1] > 0 else np.zeros(keep.sum(), int))
                done += 1
                progress(5 + 85 * done / total, "Tesela %d de %d" % (done, total))
        dets = []
        if boxes:
            B, S, C = np.concatenate(boxes), np.concatenate(scores), np.concatenate(cls)
            T = np.concatenate(cuts)
            keep = _nms(B, S, C, iou_t)
            B, S, C, T = B[keep], S[keep], C[keep], T[keep]
            B, S, C = _merge_cut(B, S, C, T)
            for i in range(len(S)):
                x0, y0, x1, y1 = B[i]
                mx0, my0 = gt[0] + x0 * gt[1], gt[3] + y0 * gt[5]
                mx1, my1 = gt[0] + x1 * gt[1], gt[3] + y1 * gt[5]
                cname = class_names[int(C[i])] if class_names and int(C[i]) < len(class_names) else \
                    "clase %d" % int(C[i])
                dets.append((min(mx0, mx1), min(my0, my1), max(mx0, mx1), max(my0, my1), float(S[i]), cname))
        return {"type": "detection", "dets": dets, "crs_wkt": ds.GetProjection(), "conf": conf_t, "note": note, "zone": zone, "gt": gt,
                "pixel_m2": float(_row_areas(gt, ds.GetProjection(), H).mean())}

    def _merge_cut(B, S, C, T):
        """Quita pedazos de objetos partidos entre teselas: una caja que toca un borde interior de su tesela se
        descarta si otra caja de su clase cubre al menos la mitad de ella (la vecina vio el objeto más completo)."""
        import numpy as np
        area = np.maximum((B[:, 2] - B[:, 0]) * (B[:, 3] - B[:, 1]), 1e-9)
        drop = np.zeros(len(S), dtype=bool)
        for i in np.where(T)[0]:
            for j in range(len(S)):
                if i == j or C[i] != C[j] or drop[j]:
                    continue
                iw = min(B[i, 2], B[j, 2]) - max(B[i, 0], B[j, 0])
                ih = min(B[i, 3], B[j, 3]) - max(B[i, 1], B[j, 1])
                if iw > 0 and ih > 0 and iw * ih >= 0.5 * area[i] and (not T[j] or area[j] > area[i]):
                    drop[i] = True
                    break
        return B[~drop], S[~drop], C[~drop]

    def _nms(B, S, C, iou_t):
        import numpy as np
        order = np.argsort(-S)
        keep = []
        area = (B[:, 2] - B[:, 0]) * (B[:, 3] - B[:, 1])
        suppressed = np.zeros(len(S), dtype=bool)
        for i in order:
            if suppressed[i]:
                continue
            keep.append(i)
            same = (C == C[i]) & ~suppressed
            xx0 = np.maximum(B[i, 0], B[:, 0])
            yy0 = np.maximum(B[i, 1], B[:, 1])
            xx1 = np.minimum(B[i, 2], B[:, 2])
            yy1 = np.minimum(B[i, 3], B[:, 3])
            inter = np.clip(xx1 - xx0, 0, None) * np.clip(yy1 - yy0, 0, None)
            iou = inter / np.maximum(area[i] + area - inter, 1e-9)
            suppressed |= same & (iou > iou_t)
        return keep

    # ------------------------------------------------------------------ vectorizar (estilo Vector Magic)
    _DETAIL = {"bajo": (2, 64, 1.5), "medio": (1, 16, 1.0), "alto": (0, 4, 0.6)}

    @reg.tool("vectorize_image",
              "Vectoriza una imagen al estilo Vector Magic: mapa o plano escaneado, dibujo, imagen clasificada (p. ej. "
              "el resultado de classify_image o run_ai_model) o lo que se ve de un mapa base. Detecta sus colores "
              "sola, limpia el ruido del escaneo y crea POLÍGONOS para las áreas y LÍNEAS (ejes) para los trazos "
              "delgados como curvas de nivel, ríos o caminos; los polígonos comparten bordes, sin huecos ni encimados. "
              "Úsala para «vectoriza este mapa», «digitaliza las curvas», «pasa esta imagen a vector», «convierte la "
              "clasificación en polígonos». Entiende las partes de una carta topográfica por su color (convenciones "
              "INEGI): «solo las curvas de nivel» → features ['curvas']; «los ríos y las presas» → ['rios', "
              "'cuerpos_agua']; «las manzanas» → ['urbano'] con right_angles.",
              [Param("image", "string", "capa ráster o mapa base"),
               Param("mode", "string", "qué crear: auto (áreas y trazos), polygons o lines", required=False,
                     default="auto", enum=["auto", "polygons", "lines"]),
               Param("colors", "integer", "número de colores; vacío = automático", required=False),
               Param("detail", "string", "nivel de detalle", required=False, default="medio",
                     enum=["bajo", "medio", "alto"]),
               Param("smooth", "boolean", "suavizar curvas", required=False, default=True),
               Param("right_angles", "boolean", "escuadrar esquinas (edificios, manzanas)", required=False,
                     default=False),
               Param("keep_background", "boolean", "vectorizar también el fondo (papel)", required=False,
                     default=False),
               Param("features", "array", "solo estas partes de la carta: curvas, rios, cuerpos_agua, agua, "
                     "vegetacion, urbano, caminos, limites, o colores («café», «azul 2»); vacío = todo",
                     required=False),
               Param("area", "string", "solo esta zona: 'vista' o capa de polígonos", required=False),
               Param("output_name", "string", "nombre del resultado", required=False)],
              risk=RISK_EDIT, aliases={"layer": "image", "raster": "image", "imagen": "image", "modo": "mode",
                                       "colores": "colors", "detalle": "detail", "suavizar": "smooth",
                                       "escuadrar": "right_angles", "fondo": "keep_background", "zona": "area",
                                       "partes": "features", "elementos": "features", "parts": "features",
                                       "solo": "features"})
    def vectorize_image(image, mode="auto", colors=None, detail="medio", smooth=True, right_angles=False,
                        keep_background=False, features=None, area=None, output_name=None):
        from ..core import vectorize as V
        ready = qtools.resolve_layer(image)
        if isinstance(ready, QgsVectorLayer) and ready.fields().indexOf("revision") >= 0:
            return {"message": "'%s' ya son polígonos: no hace falta vectorizarla." % ready.name(), "layers": [ready.name()]}
        img = _raster(image)
        src_path = img.source().split("|")[0]
        if src_path.lower().endswith(".pdf") and not features and not area:
            # Un PDF de carta suele ser vectorial: mejor tomar sus polígonos que vectorizar píxeles.
            try:
                res = import_map_pdf(src_path, output_name=output_name)
                res["message"] = "La imagen viene de un PDF, así que tomé sus polígonos tal cual en lugar de " \
                                 "vectorizar píxeles. " + res["message"]
                return res
            except ToolError as e:
                if "cuadrícula" not in str(e):
                    raise
        name = output_name or "%s vectorizado" % img.name()
        radius, min_px, tol_px = _DETAIL.get(detail, _DETAIL["medio"])
        note = ""
        from ..core.vectorize import FEATURES
        feats = []
        for f in features or []:
            k = normalize(str(f)).replace(" ", "_")
            k = {"curvas_de_nivel": "curvas", "rio": "rios", "hidrografia": "agua", "cuerpos_de_agua": "cuerpos_agua",
                 "presas": "cuerpos_agua", "lagos": "cuerpos_agua", "bosque": "vegetacion", "zona_urbana": "urbano",
                 "manzanas": "urbano", "localidades": "urbano", "carreteras": "caminos", "calles": "caminos"}.get(k, k)
            if k not in FEATURES:
                k = str(f).strip().lower()
            if k not in feats:
                feats.append(k)
        if _is_local(img):
            path = img.source().split("|")[0]
            if area:
                path, note = _clip_local(img, path, area)
            else:
                _check_size(img, min(img.bandCount(), 3), 300e6)
        else:
            path, note, _ = _render_layer(img, area, "vectorizar", res="vista")
        classes_in = _palette_labels(img) if _is_local(img) else {}
        pal_colors = {}
        if classes_in:
            for c in img.renderer().classes():
                pal_colors[int(c.value)] = c.color.name()

        def work(progress, canceled):
            try:
                return V.vectorize_file(path, _temp, mode, colors, radius, min_px, tol_px, keep_background,
                                        classes_in, pal_colors, class_color, progress, canceled, feats)
            except V.Cancelled:
                raise background.Cancelled()
            except V.NothingFound as e:
                raise ToolError(str(e))

        res = _run(work, "Vectorizando '%s'" % img.name())
        return _vector_result(res, name, tol_px, smooth, right_angles, note)

    def _clip_local(img, path, area):
        """Recorta la imagen local a la vista o a una capa de polígonos (con su contorno). -> (ruta, nota)."""
        from osgeo import gdal
        from .geo_tools import is_view
        if is_view(area):
            canvas = qtools.iface.mapCanvas()
            ext = QgsCoordinateTransform(canvas.mapSettings().destinationCrs(), img.crs(),
                                         QgsProject.instance()).transformBoundingBox(canvas.extent())
            label, cut = "lo que se ve", None
        else:
            poly = _vector(area)
            ext = QgsCoordinateTransform(poly.crs(), img.crs(), QgsProject.instance()).transformBoundingBox(
                poly.extent())
            label = "'%s'" % poly.name()
            from qgis.core import QgsVectorFileWriter, QgsCoordinateTransformContext
            cut = _temp("zona.gpkg")
            opts = QgsVectorFileWriter.SaveVectorOptions()
            opts.driverName = "GPKG"
            opts.onlySelectedFeatures = poly.selectedFeatureCount() > 0
            w = QgsVectorFileWriter.writeAsVectorFormatV3(poly, cut, QgsCoordinateTransformContext(), opts)
            if getattr(w[0], "value", w[0]) != 0:
                cut = None
        ext = ext.intersect(img.extent())
        if ext.isEmpty():
            raise ToolError("La zona %s no toca '%s'. Acércate a la imagen o revisa la capa de la zona." % (
                label, img.name()))
        out = _temp("zona_imagen.tif")
        if cut:
            gdal.Warp(out, path, cutlineDSName=cut, cropToCutline=True, dstAlpha=True)
        else:
            gdal.Translate(out, path, projWin=[ext.xMinimum(), ext.yMaximum(), ext.xMaximum(), ext.yMinimum()])
        if gdal.Open(out) is None:
            raise ToolError("No pude recortar '%s' a %s." % (img.name(), label))
        return out, " Solo vectoricé %s." % label

    def _vector_result(res, name, tol_px, smooth, right_angles, note):
        import processing
        from qgis.core import (QgsCategorizedSymbolRenderer, QgsFillSymbol, QgsLineSymbol, QgsRendererCategory,
                               QgsVectorFileWriter, QgsCoordinateTransformContext)
        folder = QgsProject.instance().homePath() or settings.data_dir()
        base = re.sub(r"[^\w\-]+", "_", normalize(name)).strip("_") or "vectorizado"
        gpkg = os.path.join(folder, base + ".gpkg")
        i = 2
        while os.path.exists(gpkg):
            gpkg = os.path.join(folder, "%s_%d.gpkg" % (base, i))
            i += 1
        tol = tol_px * res["pix"]
        made, parts = [], []
        root = QgsProject.instance().layerTreeRoot()
        group = root.insertGroup(0, name)
        for lname, kind in (("poligonos", "poly"), ("lineas", "line")):
            if lname not in res["out"]:
                continue
            src = "%s|layername=%s" % (res["vpath"], lname)
            lyr = src
            if kind == "poly":
                alg = "native:coveragesimplify"
                from qgis.core import QgsApplication
                if QgsApplication.processingRegistry().algorithmById(alg):
                    lyr = processing.run(alg, {"INPUT": lyr, "TOLERANCE": tol, "PRESERVE_BOUNDARY": False,
                                               "OUTPUT": "TEMPORARY_OUTPUT"})["OUTPUT"]
                else:
                    lyr = processing.run("native:simplifygeometries", {"INPUT": lyr, "METHOD": 0, "TOLERANCE": tol,
                                                                        "OUTPUT": "TEMPORARY_OUTPUT"})["OUTPUT"]
                if right_angles:
                    lyr = processing.run("native:orthogonalize", {"INPUT": lyr, "ANGLE_TOLERANCE": 15,
                                                                  "MAX_ITERATIONS": 1000,
                                                                  "OUTPUT": "TEMPORARY_OUTPUT"})["OUTPUT"]
            if smooth and not (kind == "poly" and right_angles):
                lyr = processing.run("native:smoothgeometry", {"INPUT": lyr, "ITERATIONS": 2, "OFFSET": 0.25,
                                                               "MAX_ANGLE": 150, "OUTPUT": "TEMPORARY_OUTPUT"})[
                    "OUTPUT"]
            if isinstance(lyr, str):
                lyr = QgsVectorLayer(lyr, lname, "ogr")
            # Nombre y color de cada clase como atributos (para filtrar o reetiquetar).
            lyr.startEditing()
            lyr.addAttribute(QgsField("nombre", _STR))
            lyr.addAttribute(QgsField("color", _STR))
            lyr.updateFields()
            inom, icol, icla = (lyr.fields().indexOf("nombre"), lyr.fields().indexOf("color"),
                                lyr.fields().indexOf("clase"))
            for f in lyr.getFeatures():
                c = int(f[icla])
                lyr.changeAttributeValue(f.id(), inom, res["names"][c])
                lyr.changeAttributeValue(f.id(), icol, res["hexes"][c])
            lyr.commitChanges()
            opts = QgsVectorFileWriter.SaveVectorOptions()
            opts.driverName = "GPKG"
            opts.layerName = lname
            if os.path.exists(gpkg):
                opts.actionOnExistingFile = QgsVectorFileWriter.CreateOrOverwriteLayer
            w = QgsVectorFileWriter.writeAsVectorFormatV3(lyr, gpkg, QgsCoordinateTransformContext(), opts)
            if getattr(w[0], "value", w[0]) != 0:
                raise ToolError("No pude guardar %s: %s" % (gpkg, w[1]))
            title = "%s (%s)" % (name, "polígonos" if kind == "poly" else "líneas")
            out = QgsVectorLayer("%s|layername=%s" % (gpkg, lname), title, "ogr")
            cats = []
            for c in sorted(k for k, v in res["kinds"].items() if v == kind):
                col = res["hexes"][c]
                sym = QgsFillSymbol.createSimple({"color": col, "outline_color": col, "outline_width": "0.1"}) \
                    if kind == "poly" else QgsLineSymbol.createSimple({"color": col, "width": "0.4"})
                cats.append(QgsRendererCategory(c, sym, res["names"][c]))
            out.setRenderer(QgsCategorizedSymbolRenderer("clase", cats))
            QgsProject.instance().addMapLayer(out, False)
            group.insertLayer(0 if kind == "line" else len(group.children()), out)
            qtools.mark_result(out)
            made.append(out)
            parts.append("%d %s" % (out.featureCount(), "polígonos" if kind == "poly" else "líneas"))
        ids = [m.id() for m in made]

        def undo():
            for lid in ids:
                QgsProject.instance().removeMapLayer(lid)
            g = root.findGroup(name)
            if g is not None:
                root.removeChildNode(g)
        qtools._push_undo("vectorizado '%s'" % name, undo)
        legend = "; ".join("%s → %s" % (res["names"][c], "líneas" if k == "line" else "polígonos")
                           for c, k in sorted(res["kinds"].items()))
        msg = "Vectoricé %s en '%s': %s. Clases: %s. Guardado en %s.%s" % (
            "la clasificación" if res["classified"] else "la imagen (%d colores)" % len(res["names"]),
            name, " y ".join(parts), legend, gpkg, note)
        if not res["georef"]:
            msg += (" La imagen no está georreferenciada: las coordenadas son de píxel. Georreferénciala primero "
                    "si necesitas el resultado en su lugar.")
        if any(k == "line" for k in res["kinds"].values()):
            msg += " Las líneas son los ejes de los trazos, cortadas en cruces y extremos."
        return {"message": msg, "layers": [m.name() for m in made]}

    # ------------------------------------------------------------------ cartas en PDF vectorial
    @reg.tool("import_map_pdf",
              "Convierte una carta en PDF VECTORIAL (p. ej. las geológico-mineras del SGM o las del INEGI exportadas "
              "de ArcInfo) en capas georreferenciadas SIN vectorizar píxeles: toma los polígonos "
              "rellenos que trae el PDF solo dentro del marco del mapa (sin leyenda ni márgenes), les pone la clave "
              "de la unidad escrita en el mapa (Qal, TomPR…) y la descripción y edad de la leyenda, se "
              "georreferencia con la cuadrícula UTM rotulada, detecta el datum escrito en la carta (NAD27…) y "
              "reproyecta al SRC actual (ITRF2008) con el desplazamiento oficial que trae la carta. Además saca una "
              "capa de estructuras: fallas normales, inversas y laterales, fracturas (ciertas e inferidas), "
              "anticlinales y sinclinales, con su simbología guardada en el GeoPackage, y deja de fondo la carta original "
              "georreferenciada (GeoTIFF) para revisar y editar (no rumbos y echados, "
              "líneas de sección, curvas, ríos, caminos ni poblados). Si la carta no trae los números de la cuadrícula "
              "como texto, se georreferencia con las esquinas de la hoja (clave INEGI). Úsala para "
              "«importa/vectoriza esta carta geológica en PDF», «pasa el PDF de la carta a shape». Si el mensaje trae "
              "«Archivo adjunto: «ruta.pdf»» (arrastrado al chat), usa esa ruta.",
              [Param("pdf", "string", "ruta del PDF (o capa cargada desde un PDF)"),
               Param("target_crs", "string", "SRC de salida", required=False, default="ITRF2008",
                     enum=["ITRF2008", "WGS84", "NAD27", "original"]),
               Param("datum", "string", "datum de la carta si ya lo sabes (si no, se lee del margen)",
                     required=False, enum=["NAD27", "ITRF92", "ITRF2008", "WGS84"]),
               Param("merge", "boolean", "unir los pedazos vecinos de la misma unidad", required=False,
                     default=True),
               Param("output_name", "string", "nombre de la capa", required=False),
               Param("structures", "boolean", "extraer también fallas y pliegues", required=False, default=True),
               Param("background", "boolean", "dejar de fondo la carta original georreferenciada para revisar y "
                     "editar", required=False, default=True),
               Param("folder", "string", "carpeta donde guardar los resultados (si no, la del proyecto)",
                     required=False),
               Param("labels", "boolean", "mostrar la clave de cada unidad como etiqueta (vienen apagadas)",
                     required=False, default=False)],
              risk=RISK_EDIT, aliases={"fondo": "background", "carpeta": "folder", "etiquetas": "labels",
                                       "path": "pdf", "archivo": "pdf", "layer": "pdf", "carta": "pdf",
                                       "estructuras": "structures", "fallas": "structures",
                                       "image": "pdf", "src": "target_crs", "crs": "target_crs",
                                       "proyeccion": "target_crs", "disolver": "merge", "unir": "merge"})
    def import_map_pdf(pdf, target_crs="ITRF2008", datum=None, merge=True, output_name=None, structures=True,
                       background=True, folder=None, labels=False, report_rows=None, source=None,
                       measures_from="informe"):
        labels = str(labels).lower() in ("true", "1", "si", "sí", "yes")
        path = str(pdf or "").strip().strip('"').strip("'")
        if not os.path.exists(path) and path.lower().endswith(".pdf") and not os.path.isabs(path):
            home = os.path.expanduser("~")
            for folder in (QgsProject.instance().homePath(), os.path.join(home, "Downloads"),
                           os.path.join(home, "Descargas"), os.path.join(home, "Documents"),
                           os.path.join(home, "Documentos"), os.path.join(home, "Desktop"),
                           os.path.join(home, "Escritorio"), home):
                if folder and os.path.exists(os.path.join(folder, path)):
                    path = os.path.join(folder, path)
                    break
        if not os.path.exists(path):
            try:
                lyr = qtools.resolve_layer(pdf)
                path = lyr.source().split("|")[0]
            except ToolError:
                raise ToolError("No encuentro el PDF '%s'. Dame la ruta completa (p. ej. C:\\cartas\\E14A46.pdf) o "
                                "cárgalo primero en QGIS." % pdf)
        if not path.lower().endswith(".pdf"):
            raise ToolError("'%s' no es un PDF." % os.path.basename(path))
        try:
            import pymupdf  # noqa: F401
        except ImportError:
            try:
                import fitz  # noqa: F401 - PyMuPDF antiguo
                import sys as _s
                _s.modules.setdefault("pymupdf", fitz)
            except ImportError:
                raise ToolError("Para leer cartas en PDF falta la biblioteca pymupdf (unos 20 MB). Puedo "
                                "instalarla con install_ai_package (package 'pymupdf').")
        from ..core import pdfmap
        ocr_note = ""
        if not pdfmap.ocr_backend():
            ocr_note = (" No hay lector de texto (OCR) instalado: no pude leer la leyenda ni el datum del margen. "
                        "Instala 'rapidocr-onnxruntime' con install_ai_package y vuelve a importarla para tener "
                        "las descripciones.")
        base = os.path.splitext(os.path.basename(path))[0]
        name = output_name or "Geología %s" % base
        folder = folder or QgsProject.instance().homePath() or settings.data_dir()
        os.makedirs(folder, exist_ok=True)
        slug = re.sub(r"[^\w\-]+", "_", normalize(name)).strip("_") or "carta"
        out = os.path.join(folder, slug + ".gpkg")
        i = 2
        while os.path.exists(out):
            out = os.path.join(folder, "%s_%d.gpkg" % (slug, i))
            i += 1

        def work(progress, canceled):
            try:
                return pdfmap.pdf_to_gis(path, out, target=target_crs, datum=datum, merge=merge,
                                         progress=progress, canceled=canceled, ocr=bool(pdfmap.ocr_backend()),
                                         structures=bool(structures),
                                         background=str(background).lower() not in ("false", "0", "no"),
                                         report_rows=report_rows, source=source,
                                         measures_from=measures_from)
            except ValueError as e:
                raise ToolError(str(e))

        res = _run(work, "Importando la carta '%s'" % base)
        if res is None:
            raise ToolError("Detenido por el usuario.")
        if res.get("structures_layer") or res.get("measures_layer") or res.get("alteration_layer"):
            # Los estilos se escriben en el GeoPackage antes de abrir las capas finales: escribir mientras otra capa
            # tiene abierto el archivo la deja sin poder leerlo («unable to open database file»).
            from ..core import geo_style as _gs0
            for table, style in (("estructuras", _gs0.style_structures), ("datos_estructurales",
                                                                          _gs0.style_measures),
                                 ("alteracion", _gs0.style_alteration)):
                tmp = QgsVectorLayer("%s|layername=%s" % (out, table), table, "ogr")
                if tmp.isValid():
                    style(tmp)
                    _gs0.save_default(tmp, table)
                del tmp
        layer = QgsVectorLayer("%s|layername=unidades" % out, name, "ogr")
        if not layer.isValid():
            raise ToolError("No pude abrir el resultado (%s)." % out)
        from qgis.core import QgsCategorizedSymbolRenderer
        from ..core import geo_style as _gs
        _gs.style_units(layer, res["styles"], labels, res.get("hatches"))    # las claves, configuradas pero apagadas
        _gs.save_default(layer, "unidades")
        styled = layer
        layer = QgsVectorLayer("%s|layername=unidades" % out, name, "ogr")   # abre de nuevo, ya con su estilo
        if not isinstance(layer.renderer(), QgsCategorizedSymbolRenderer):
            layer.setRenderer(styled.renderer().clone())
            layer.setLabeling(styled.labeling().clone())
        layer.setLabelsEnabled(labels)
        del styled
        QgsProject.instance().addMapLayer(layer)
        qtools.mark_result(layer)
        lid = layer.id()
        qtools._push_undo("capa '%s'" % name, lambda: QgsProject.instance().removeMapLayer(lid))
        layers_out = [name]
        struct_msg = ""
        if res.get("structures_layer"):
            sname = "Estructuras %s" % base
            sl = QgsVectorLayer("%s|layername=estructuras" % out, sname, "ogr")
            if sl.isValid():
                from ..core import geo_style
                geo_style.style_structures(sl)
                QgsProject.instance().addMapLayer(sl)
                qtools.mark_result(sl)
                sid = sl.id()
                qtools._push_undo("capa '%s'" % sname, lambda: QgsProject.instance().removeMapLayer(sid))
                layers_out.append(sname)
                cnt = {}
                for (k, _inf), v in res["structures"].items():
                    cnt[k] = cnt.get(k, 0) + v
                names = {"falla_normal": "fallas normales", "falla_inversa": "fallas inversas",
                         "falla_lateral": "fallas laterales", "falla": "fallas sin tipo",
                         "falla_fractura": "fallas o fracturas sin símbolo", "anticlinal": "anticlinales",
                         "sinclinal": "sinclinales", "anticlinal_recumbente": "anticlinales recumbentes",
                         "sinclinal_recumbente": "sinclinales recumbentes", "fractura": "fracturas",
                         "dique": "diques"}
                struct_msg = (" También extraje %d estructuras en '%s' (%s; campos tipo, inferida, fuente)." % (
                    sum(cnt.values()), sname, ", ".join("%d %s" % (v, names.get(k, k)) for k, v in cnt.items())))
                if res.get("fractures"):
                    struct_msg += (" Las fracturas salen de líneas negras sueltas (fuente «trazo»): conviene "
                                   "revisarlas.")
                if res.get("structures_by_label"):
                    struct_msg += (" %d ejes de pliegue los reconocí por su rótulo: conviene revisarlos." %
                                   res["structures_by_label"])
        if res.get("measures_layer"):
            mname = "Datos estructurales %s" % base
            ml = QgsVectorLayer("%s|layername=datos_estructurales" % out, mname, "ogr")
            if ml.isValid():
                from ..core import geo_style
                geo_style.style_measures(ml)
                if source:
                    from qgis.core import QgsLayerMetadata as _Meta
                    note = _Meta()
                    note.setTitle(mname)
                    note.setAbstract(source.get("cita") or "")
                    note.setRights([source.get("cita") or ""])
                    ml.setMetadata(note)
                QgsProject.instance().addMapLayer(ml)
                qtools.mark_result(ml)
                mid = ml.id()
                qtools._push_undo("capa '%s'" % mname, lambda: QgsProject.instance().removeMapLayer(mid))
                layers_out.append(mname)
                struct_msg += " Puse %d rumbos y echados en '%s'%s; cada punto dice de dónde sale." % (
                    res["measures"], mname, (" (%d de los informes de la carta)" % res["measures_report"])
                    if res["measures_report"] else ", leídos de los símbolos de la carta")
                if res["measures_no_dip"]:
                    struct_msg += " En %d no pude leer el número del echado." % res["measures_no_dip"]
                if res["measures_away"]:
                    struct_msg += " Aparté %d mediciones de los informes que caen fuera de la hoja." % \
                        res["measures_away"]
        if res.get("alteration_layer"):
            aname = "Zonas de alteración %s" % base
            al = QgsVectorLayer("%s|layername=alteracion" % out, aname, "ogr")
            if al.isValid():
                from ..core import geo_style
                geo_style.style_alteration(al)
                QgsProject.instance().addMapLayer(al)
                qtools.mark_result(al)
                aid = al.id()
                qtools._push_undo("capa '%s'" % aname, lambda: QgsProject.instance().removeMapLayer(aid))
                layers_out.append(aname)
                struct_msg += " Saqué %d zonas de alteración del rayado de la carta en '%s'; su borde es aproximado." % (res["alteration"], aname)
                if res["alteration_no_label"]:
                    struct_msg += " %d no tienen rótulo cerca: compáralas con el fondo." % res["alteration_no_label"]
        crs_name = ("ITRF2008 / UTM" if 6366 <= res["epsg_out"] <= 6371 else "WGS84 / UTM" if 32600 < res["epsg_out"]
                    < 32661 else "EPSG:%d" % res["epsg_out"])
        b = res["bounds"]
        how = ("con el desplazamiento oficial de la carta (%+.0f m E, %+.0f m N)" % tuple(res["shift"])
               if res["shift"] else "con la transformación estándar" if res["epsg_out"] != res["epsg_src"]
               else "sin reproyectar")
        precision = ("Error de georreferencia: %.1f–%.1f m (promedio %.1f m; 95%% de los puntos ≤ %.1f m), medido en "
                     "%d cruces de la cuadrícula UTM" % (res["err_min"], res["err_max"], res["rms_m"], res["err_p95"],
                                                         res["gcps"]))
        if res.get("datum_err_m"):
            precision += "; el cambio de datum con la transformación estándar puede sumar hasta ~%.0f m" % \
                res["datum_err_m"]
        precision += "."
        from qgis.core import QgsLayerMetadata
        md = layer.metadata() if hasattr(layer, "metadata") else QgsLayerMetadata()
        md.setTitle(name)
        md.setAbstract("Unidades extraídas de %s con Owen.\n%s\nDatum de la carta: %s; SRC de la capa: EPSG:%d." % (
            os.path.basename(path), precision, res["datum"], res["epsg_out"]))
        layer.setMetadata(md)
        msg = ("Importé '%s': %d polígonos de %d unidades en '%s' (campos clave, descripcion, edad, color). %s "
               "Escala 1:%s%s. Datum de la carta: %s%s; "
               "la pasé a %s (EPSG:%d) %s. Guardada en %s.%s" % (
                   base, res["n"], res["codes"], name, precision,
                   "{:,.0f}".format(round(res["scale"], -2)),
                   (", marco %s–%s, %s–%s" % (_dm(b[0]), _dm(b[1]), _dm(b[2], "N"), _dm(b[3], "N"))) if b else "",
                   res["datum"], " (leído del margen)" if res["datum_found"] else " (supuesto)", crs_name,
                   res["epsg_out"], how, out, ocr_note))
        for n in res["notes"]:
            msg += " " + n
        neighbor = res["sources"].get("color (la etiqueta era del vecino)", 0)
        if neighbor:
            msg += (" En %d polígonos la etiqueta caía en el vecino y usé la clave que corresponde a su color "
                    "(campo fuente_clave)." % neighbor)
        msg += struct_msg
        if res.get("raster") and os.path.exists(res["raster"]):
            from qgis.core import QgsRasterLayer
            bname = "Carta %s (fondo)" % base
            rl = QgsRasterLayer(res["raster"], bname)
            if rl.isValid():
                proj = QgsProject.instance()
                proj.addMapLayer(rl, False)
                root = proj.layerTreeRoot()
                node = root.findLayer(layer.id())
                parent = node.parent() if node is not None else root
                idx = parent.children().index(node) + 1 if node is not None else len(root.children())
                parent.insertLayer(idx, rl)          # justo debajo de las unidades
                layer.setOpacity(0.6)               # para ver la carta a través de las unidades
                layer.triggerRepaint()
                rid = rl.id()
                qtools._push_undo("capa '%s'" % bname, lambda: QgsProject.instance().removeMapLayer(rid))
                layers_out.append(bname)
                msg += (" Dejé de fondo la carta original georreferenciada ('%s', con la misma transformación que "
                        "los vectores) y puse las unidades al 60%% de opacidad para que compares las fallas y los "
                        "contactos: si algo no coincide, edita la capa con la herramienta de vértices." % bname)
        return {"message": msg, "layers": layers_out, "count": res["n"],
                "measures": {"total": res["measures"], "report": res["measures_report"],
                             "no_dip": res["measures_no_dip"], "compared": res["measures_compared"]},
                "alteration": {"total": res["alteration"], "no_label": res["alteration_no_label"]}}

    def _dm(v, hemi="W"):
        d = abs(v)
        deg = int(d + 1e-9)
        mins = (d - deg) * 60
        return "%d°%02d'%s" % (deg, int(round(mins)), "W" if hemi == "W" else "N")

    return reg
