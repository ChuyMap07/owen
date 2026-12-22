"""Percepción remota y análisis para las clases de cartografía: cargar Landsat/Sentinel, composiciones RGB,
índices espectrales (NDVI, NDWI, MNDWI, NDBI, SAVI, EVI, NBR, NDMI, BSI), clasificación no supervisada (k-means),
cambio y cobertura de vegetación, deforestación, zonas inundables, proximidad, susceptibilidad a deslizamientos y
cambio de uso de suelo. Todo con GDAL y numpy (vienen con QGIS)."""

import json
import os
import re

from qgis.core import QgsProject, QgsRasterLayer, QgsVectorLayer

from ..core.text import normalize
from . import rkit
from .registry import RISK_EDIT, Param, ToolError

INDEX_INFO = {
    "ndvi": ("NDVI", ("nir", "red"), "vegetación"),
    "ndwi": ("NDWI", ("green", "nir"), "agua (McFeeters)"),
    "mndwi": ("MNDWI", ("green", "swir1"), "agua (modificado)"),
    "ndbi": ("NDBI", ("swir1", "nir"), "zonas construidas"),
    "savi": ("SAVI", ("nir", "red"), "vegetación con suelo expuesto"),
    "evi": ("EVI", ("nir", "red", "blue"), "vegetación densa"),
    "nbr": ("NBR", ("nir", "swir2"), "áreas quemadas"),
    "ndmi": ("NDMI", ("nir", "swir1"), "humedad de la vegetación"),
    "bsi": ("BSI", ("swir1", "red", "nir", "blue"), "suelo desnudo"),
}
VEG_STOPS = [(-0.2, "#a50026", "-0.2"), (0.0, "#d9a066", "0"), (0.2, "#fee08b", "0.2"), (0.4, "#a6d96a", "0.4"),
             (0.6, "#1a9850", "0.6"), (0.8, "#004529", "0.8")]
WATER_STOPS = [(-0.6, "#8c510a", "-0.6"), (-0.2, "#f6e8c3", "-0.2"), (0.0, "#c7eae5", "0"), (0.3, "#3182bd", "0.3"),
               (0.6, "#08306b", "0.6")]
BUILT_STOPS = [(-0.5, "#1a9850", "-0.5"), (-0.1, "#f7f7f7", "-0.1"), (0.1, "#fdae61", "0.1"), (0.4, "#b2182b", "0.4")]
PRESETS = {
    "natural": (("red", "green", "blue"), "color natural"),
    "infrarrojo": (("nir", "red", "green"), "falso color infrarrojo (vegetación en rojo)"),
    "agricultura": (("swir1", "nir", "blue"), "agricultura"),
    "urbano": (("swir2", "swir1", "red"), "falso color urbano"),
    "vegetacion": (("nir", "swir1", "blue"), "vegetación sana"),
    "agua": (("nir", "swir1", "red"), "tierra y agua"),
    "geologia": (("swir2", "swir1", "blue"), "geología"),
}
PRESET_WORDS = [("natural", ("natural", "verdadero", "real", "true color")),
                ("infrarrojo", ("falso color", "infrarrojo", "false color", "cir")),
                ("agricultura", ("agricultura", "cultivo", "agricult")),
                ("urbano", ("urbano", "urbana", "ciudad", "urban")),
                ("vegetacion", ("vegetacion sana", "vegetacion")),
                ("agua", ("agua", "tierra/agua", "land/water")),
                ("geologia", ("geologia", "geolog"))]
CLASS_COLORS = ["#1f78b4", "#33a02c", "#b2df8a", "#e31a1c", "#fdbf6f", "#ff7f00", "#6a3d9a", "#b15928",
                "#a6cee3", "#fb9a99", "#cab2d6", "#ffff99", "#8dd3c7", "#bebada", "#80b1d3"]


def _cap(s):
    return s[:1].upper() + s[1:]


def register(qtools):
    reg = qtools.registry

    def project():
        return QgsProject.instance()

    def _add(lyr, mark=True, undo=True):
        project().addMapLayer(lyr)
        if mark:
            qtools.mark_result(lyr)
        if undo:
            lid = lyr.id()
            qtools._push_undo("capa '%s'" % lyr.name(), lambda: QgsProject.instance().removeMapLayer(lid))
        return lyr

    from . import terrain_profile_tools
    terrain_profile_tools.register(qtools, _add)
    from . import ndvi_series
    ndvi_series.register(qtools, _add)

    def _raster(ref):
        lyr = qtools.resolve_layer(ref)
        if not isinstance(lyr, QgsRasterLayer):
            raise ToolError("'%s' no es un ráster." % lyr.name())
        return lyr

    def _vector(ref):
        lyr = qtools.resolve_layer(ref)
        if not isinstance(lyr, QgsVectorLayer):
            raise ToolError("'%s' no es una capa vectorial." % lyr.name())
        return lyr

    # ------------------------------------------------------------------ sensor y bandas
    def _sensor(lyr, override=None):
        """-> (papeles {rol: banda}, descripción, supuesto)"""
        roles, label, assumed = None, None, False
        prop = lyr.customProperty("owen/bands")
        if prop:
            try:
                roles = {k: int(v) for k, v in json.loads(prop).items()}
                label = lyr.customProperty("owen/sensor") or "pila de Owen"
            except (ValueError, TypeError):
                roles = None
        if roles is None:
            n = normalize(lyr.name() + " " + os.path.basename(rkit.source_path(lyr)))
            cnt = lyr.bandCount()
            if re.search(r"\b(lc0?[89]|landsat ?[-_]?[89]|oli)\b", n) or "lc08" in n or "lc09" in n:
                key = "landsat8"
            elif re.search(r"\b(lt0?[45]|le0?7|landsat ?[-_]?[457]|tm|etm)\b", n) or "lt05" in n or "le07" in n:
                key = "landsat5"
            elif "sentinel" in n or re.search(r"\bs2[ab]?\b", n):
                key = "sentinel2"
            elif cnt in (7, 8, 9, 10, 11):
                key, assumed = "landsat8", True
            elif cnt == 6:
                roles = {"blue": 1, "green": 2, "red": 3, "nir": 4, "swir1": 5, "swir2": 6}
                key, assumed = None, True
                label = "Landsat 5/7 sin la banda térmica (6 bandas)"
            elif cnt >= 12:
                key, assumed = "sentinel2", True
            elif cnt == 4:
                key, assumed = "rgbn", True
            elif cnt == 3:
                roles, label, assumed, key = {"red": 1, "green": 2, "blue": 3}, "imagen RGB", True, None
            else:
                key = None
            if key:
                roles = dict(rkit.SENSOR_BANDS[key])
                label = rkit.SENSOR_NAMES[key]
                if key == "sentinel2" and cnt >= 12:
                    roles.update({"nir": 8, "swir1": cnt - 1, "swir2": cnt})
            if roles is None:
                raise ToolError("No sé qué banda es cada una en '%s' (%d bandas). Dímelo, p. ej. bands "
                                "'nir=5, red=4, green=3'." % (lyr.name(), cnt))
        if override:
            for k, v in re.findall(r"([a-z0-9_]+)\s*[=:]\s*(\d+)", normalize(str(override))):
                k = {"nir": "nir", "infrarrojo": "nir", "ir": "nir", "red": "red", "rojo": "red", "r": "red",
                     "green": "green", "verde": "green", "g": "green", "blue": "blue", "azul": "blue", "b": "blue",
                     "swir": "swir1", "swir1": "swir1", "swir2": "swir2"}.get(k, k)
                roles[k] = int(v)
                assumed = False
        cnt = lyr.bandCount()
        roles = {k: v for k, v in roles.items() if 1 <= v <= cnt}
        return roles, label, assumed

    def _scale(ds, arrs, label):
        """Pasa números digitales a reflectancia cuando hace falta (Landsat Colección 2 / ×10000)."""
        import numpy as np
        dt = ds.GetRasterBand(1).DataType
        from osgeo import gdal
        if dt in (gdal.GDT_Float32, gdal.GDT_Float64):
            return arrs, None
        sample = np.concatenate([a[np.isfinite(a)][::97] for a in arrs.values()]) if arrs else np.array([])
        if not sample.size:
            return arrs, None
        med = float(np.nanmedian(sample))
        if "landsat" in (label or "").lower() and med > 5000:
            return {k: a * 0.0000275 - 0.2 for k, a in arrs.items()}, "Landsat Colección 2 (×0.0000275 − 0.2)"
        if float(np.nanmax(sample)) > 2:
            return {k: a / 10000.0 for k, a in arrs.items()}, "÷ 10000"
        return arrs, None

    def _index_array(lyr, index, bands=None, ref_ds=None):
        import numpy as np
        index = normalize(index or "ndvi").replace(" ", "")
        if index not in INDEX_INFO:
            raise ToolError("No conozco el índice '%s'. Sé: %s." % (index, ", ".join(v[0] for v in INDEX_INFO.values())))
        name, needs, _what = INDEX_INFO[index]
        ds = rkit.open_ds(lyr)
        # ¿ya es un ráster del índice?
        if lyr.bandCount() == 1:
            if normalize(lyr.name()).replace(" ", "").find(index) >= 0 or normalize(lyr.name()).startswith(index):
                return rkit.band(ds, 1, ref_ds), ds, None, name, []
            raise ToolError("'%s' tiene una sola banda: para el %s necesito la imagen con varias bandas (o capas "
                            "de banda separadas con raster_calculator)." % (lyr.name(), name))
        roles, label, assumed = _sensor(lyr, bands)
        miss = [r for r in needs if r not in roles]
        if miss:
            raise ToolError("Para el %s necesito la banda %s y no sé cuál es en '%s'. Indícala, p. ej. bands "
                            "'%s=5'." % (name, "/".join(miss), lyr.name(), miss[0]))
        arrs = {r: rkit.band(ds, roles[r], ref_ds) for r in needs}
        arrs, scaled = _scale(ds, arrs, label)
        with np.errstate(divide="ignore", invalid="ignore"):
            if index == "savi":
                a = 1.5 * (arrs["nir"] - arrs["red"]) / (arrs["nir"] + arrs["red"] + 0.5)
            elif index == "evi":
                a = 2.5 * (arrs["nir"] - arrs["red"]) / (arrs["nir"] + 6 * arrs["red"] - 7.5 * arrs["blue"] + 1)
            elif index == "bsi":
                s1 = arrs["swir1"] + arrs["red"]
                s2 = arrs["nir"] + arrs["blue"]
                a = (s1 - s2) / (s1 + s2)
            else:
                x, y = arrs[needs[0]], arrs[needs[1]]
                a = (x - y) / (x + y)
        a[~np.isfinite(a)] = np.nan
        if index in ("savi", "evi"):
            a = np.clip(a, -1, 1)
        info = "bandas %s de %s" % (", ".join("%s=%d" % (r, roles[r]) for r in needs), label)
        notes = []
        if assumed:
            notes.append("Supuse qué banda es cada una por el número de bandas (%d); si no es así, dímelo." %
                         lyr.bandCount())
        if scaled:
            notes.append("Pasé los valores a reflectancia: %s." % scaled)
        return a, ds, info, name, notes

    def _style_index(lyr, index):
        if index in ("ndwi", "mndwi", "ndmi"):
            rkit.ramp(lyr, WATER_STOPS)
        elif index in ("ndbi", "bsi"):
            rkit.ramp(lyr, BUILT_STOPS)
        elif index == "nbr":
            rkit.ramp(lyr, [(-0.5, "#7f2704", "-0.5"), (-0.1, "#f16913", "-0.1"), (0.1, "#ffffbf", "0.1"),
                            (0.4, "#78c679", "0.4"), (0.7, "#006837", "0.7")])
        else:
            rkit.ramp(lyr, VEG_STOPS)

    # ------------------------------------------------------------------ cargar Landsat / Sentinel
    @reg.tool("load_landsat",
              "Carga una escena Landsat (4/5/7/8/9) o Sentinel-2 desde la carpeta de bandas (archivos …_B1.TIF … "
              "_B7.TIF, …_SR_B4.TIF o …_B04.jp2) como UNA capa multibanda (VRT) donde la banda n es la banda n "
              "del sensor, en color natural, y recuerda qué banda es cada una para índices y composiciones. "
              "Con varias escenas en la carpeta carga cada una.",
              [Param("folder", "string", "carpeta con las bandas (o una de las bandas)"),
               Param("name", "string", "nombre de la capa", required=False)],
              risk=RISK_EDIT, aliases={"path": "folder", "carpeta": "folder", "ruta": "folder", "layer": "folder",
                                       "nombre": "name"})
    def load_landsat(folder, name=None):
        from osgeo import gdal
        path = str(folder or "").strip().strip('"').strip("'")
        if os.path.isfile(path):
            path = os.path.dirname(path)
        if not os.path.isdir(path):
            raise ToolError("No encuentro la carpeta '%s'." % folder)
        scenes = {}
        for root, _dirs, files in os.walk(path):
            for fn in files:
                m = re.match(r"(.+?)_(?:SR_)?B(\d{1,2}|8A)(?:_\d+m)?\.(tif|tiff|jp2)$", fn, re.I)
                if not m:
                    continue
                pre, b = m.group(1), m.group(2).upper()
                scenes.setdefault((root, pre), {})[b] = os.path.join(root, fn)
            if root.count(os.sep) - path.count(os.sep) >= 3:
                break
        if not scenes:
            raise ToolError("En '%s' no hay bandas con nombre …_B4.TIF / …_SR_B4.TIF / …_B04.jp2. Si la imagen ya "
                            "es un solo archivo multibanda, cárgala con add_layer_from_file." % path)
        added, msgs = [], []
        for (root, pre), bands in sorted(scenes.items()):
            up = pre.upper()
            if up.startswith(("LC08", "LC09", "LO08", "LO09")):
                key, order = "landsat8", ["1", "2", "3", "4", "5", "6", "7"]
            elif up.startswith(("LT04", "LT05", "LE07")):
                key, order = "landsat5", ["1", "2", "3", "4", "5", "6", "7"]
            elif re.match(r"^(S2|T\d{2}[A-Z]{3})", up) or "MSI" in up:
                key, order = "sentinel2", ["1", "2", "3", "4", "5", "6", "7", "8", "8A", "9", "10", "11", "12"]
            else:
                key = "landsat8" if len(bands) >= 7 else None
                order = sorted(bands, key=lambda b: (len(b), b))
            norm = {b.lstrip("0") or "0": p for b, p in bands.items()}
            files, roles, idx = [], {}, 0
            for b in order:
                if b in norm:
                    files.append(norm[b])
                    idx += 1
                    roles["B" + b] = idx
            if not files:
                continue
            if key in ("landsat8", "landsat5"):
                # banda n = banda n del sensor (si falta una intermedia se avisa)
                if any(str(i + 1) not in norm for i in range(len(files))):
                    msgs.append("A la escena %s le faltan bandas intermedias: revisa la numeración." % pre)
                role_map = {k: roles.get("B%d" % v) for k, v in rkit.SENSOR_BANDS[key].items()}
            elif key == "sentinel2":
                role_map = {"blue": roles.get("B2"), "green": roles.get("B3"), "red": roles.get("B4"),
                            "nir": roles.get("B8"), "swir1": roles.get("B11"), "swir2": roles.get("B12")}
            else:
                role_map = {}
            role_map = {k: v for k, v in role_map.items() if v}
            date = re.search(r"_(\d{4})(\d{2})(\d{2})(?:T|_|$)", pre + "_")
            label = rkit.SENSOR_NAMES.get(key, "Imagen")
            nm = name if (name and len(scenes) == 1) else "%s %s" % (
                label.split(" (")[0], "%s-%s-%s" % date.groups() if date else pre)
            vrt = os.path.join(root, re.sub(r"[^\w\-]+", "_", pre) + "_owen.vrt")
            if not os.access(root, os.W_OK):
                vrt = rkit.tmp(".vrt")
            gdal.BuildVRT(vrt, files, separate=True, resolution="highest")
            lyr = QgsRasterLayer(vrt, nm)
            if not lyr.isValid():
                raise ToolError("No pude armar la imagen de %s." % pre)
            lyr.setCustomProperty("owen/bands", json.dumps(role_map))
            lyr.setCustomProperty("owen/sensor", label)
            _composite_renderer(lyr, [role_map.get(r) for r in ("red", "green", "blue")]
                                if all(role_map.get(r) for r in ("red", "green", "blue")) else [1, 2, 3][:lyr.bandCount()])
            _add(lyr, mark=False)
            added.append(nm)
            msgs.append("'%s': %s, %d bandas (banda n = B%s…), en color natural%s." % (
                nm, label, len(files), "n" if key != "sentinel2" else " en orden B1…B12",
                "; papeles: " + ", ".join("%s=%d" % kv for kv in sorted(role_map.items(), key=lambda kv: kv[1]))
                if role_map else ""))
        if not added:
            raise ToolError("No encontré bandas utilizables en '%s'." % path)
        return {"message": "Cargué %d escena(s). %s Ya puedes pedir composiciones (p. ej. «falso color») o índices "
                           "(NDVI, NDWI, NDBI…)." % (len(added), " ".join(msgs)), "layers": added}

    def _stretch(ds, b):
        import numpy as np
        bb = ds.GetRasterBand(b)
        xs = min(ds.RasterXSize, 1500)
        ys = max(1, int(ds.RasterYSize * xs / float(ds.RasterXSize)))
        a = bb.ReadAsArray(buf_xsize=xs, buf_ysize=ys).astype("float64")
        nod = bb.GetNoDataValue()
        mask = np.isfinite(a) & (a != 0)
        if nod is not None:
            mask &= a != nod
        v = a[mask]
        if not v.size:
            return None
        return float(np.percentile(v, 2)), float(np.percentile(v, 98))

    def _composite_renderer(lyr, rgb):
        from qgis.core import QgsContrastEnhancement, QgsMultiBandColorRenderer
        ds = rkit.open_ds(lyr)
        ren = QgsMultiBandColorRenderer(lyr.dataProvider(), rgb[0], rgb[1], rgb[2])
        alg = getattr(QgsContrastEnhancement, "StretchToMinimumMaximum", None) or \
            QgsContrastEnhancement.ContrastEnhancementAlgorithm.StretchToMinimumMaximum
        setters = (ren.setRedContrastEnhancement, ren.setGreenContrastEnhancement, ren.setBlueContrastEnhancement)
        for b, setter in zip(rgb, setters):
            mm = _stretch(ds, b)
            if not mm:
                continue
            ce = QgsContrastEnhancement(lyr.dataProvider().dataType(b))
            ce.setContrastEnhancementAlgorithm(alg)
            ce.setMinimumValue(mm[0])
            ce.setMaximumValue(mm[1])
            setter(ce)
        lyr.setRenderer(ren)
        lyr.triggerRepaint()

    # ------------------------------------------------------------------ composiciones RGB
    @reg.tool("band_composite",
              "Composición de bandas en RGB de una imagen multibanda (Landsat, Sentinel-2…): por números de banda "
              "('4,3,2', '5,4,3') o por nombre: natural, infrarrojo (falso color), agricultura, urbano, vegetacion, "
              "agua, geologia. Crea una capa nueva con esa combinación y un realce de 2–98 %.",
              [Param("layer", "string", "imagen multibanda"),
               Param("bands", "string", "'R,G,B' con números de banda o el nombre de la combinación",
                     required=False, default="natural")],
              risk=RISK_EDIT, aliases={"image": "layer", "imagen": "layer", "raster": "layer", "combinacion": "bands",
                                       "composition": "bands", "preset": "bands", "rgb": "bands"})
    def band_composite(layer, bands="natural"):
        lyr = _raster(layer)
        if lyr.bandCount() < 3:
            raise ToolError("'%s' tiene %d banda(s): para una composición RGB hacen falta al menos 3."
                            % (lyr.name(), lyr.bandCount()))
        txt = normalize(str(bands or "natural"))
        nums = [int(x) for x in re.findall(r"\d{1,2}", txt)]
        if len(nums) == 1 and len(str(nums[0])) == 3:
            nums = [int(c) for c in str(nums[0])]
        if len(nums) >= 3:
            rgb, desc = nums[:3], "con las bandas %d-%d-%d" % tuple(nums[:3])
            roles = None
        else:
            key = next((k for k, words in PRESET_WORDS if any(w in txt for w in words)), None)
            if not key:
                raise ToolError("No reconozco la combinación '%s'. Dame tres bandas ('5,4,3') o una de: %s."
                                % (bands, ", ".join(PRESETS)))
            roles, label, _assumed = _sensor(lyr)
            need = PRESETS[key][0]
            miss = [r for r in need if r not in roles]
            if miss:
                raise ToolError("Para la combinación %s necesito la banda %s y '%s' no la tiene o no sé cuál es."
                                % (PRESETS[key][1], "/".join(miss), lyr.name()))
            rgb = [roles[r] for r in need]
            desc = "%s con las bandas %d-%d-%d de %s" % (PRESETS[key][1], rgb[0], rgb[1], rgb[2], label)
        bad = [b for b in rgb if not 1 <= b <= lyr.bandCount()]
        if bad:
            raise ToolError("'%s' tiene %d bandas; la banda %d no existe." % (lyr.name(), lyr.bandCount(), bad[0]))
        new = QgsRasterLayer(lyr.source(), "%s (RGB %d-%d-%d)" % (lyr.name(), rgb[0], rgb[1], rgb[2]),
                             lyr.providerType())
        for k in ("owen/bands", "owen/sensor"):
            if lyr.customProperty(k):
                new.setCustomProperty(k, lyr.customProperty(k))
        _composite_renderer(new, rgb)
        _add(new)
        tips = {"infrarrojo": " La vegetación sana se ve en rojo intenso; el agua, oscura; lo urbano, gris-azulado.",
                "natural": " Así se ve a simple vista.",
                "agricultura": " Los cultivos se ven verde brillante y el suelo desnudo en tonos rosados.",
                "urbano": " Las zonas construidas resaltan en tonos morados y blancos."}
        tip = ""
        if roles is not None:
            tip = next((v for k, v in tips.items() if k in normalize(desc)), "")
        return {"message": "Composición %s de '%s' en la capa '%s'.%s" % (desc, lyr.name(), new.name(), tip),
                "layers": [new.name()]}

    # ------------------------------------------------------------------ índices espectrales
    @reg.tool("spectral_index",
              "Índice espectral de una imagen multibanda: NDVI (vegetación), NDWI (agua, McFeeters: verde/NIR), "
              "MNDWI (agua: verde/SWIR), NDBI (zonas construidas: SWIR/NIR), SAVI, EVI, NBR (quemas), NDMI "
              "(humedad) o BSI (suelo desnudo). Reconoce las bandas de Landsat 4–9 y Sentinel-2 (o indícalas en "
              "bands, p. ej. 'nir=5, red=4') y convierte a reflectancia cuando hace falta. Ráster nuevo con colores "
              "e interpretación.",
              [Param("layer", "string", "imagen multibanda"),
               Param("index", "string", "índice", required=False, default="ndvi",
                     enum=["ndvi", "ndwi", "mndwi", "ndbi", "savi", "evi", "nbr", "ndmi", "bsi"]),
               Param("bands", "string", "bandas si no son las usuales, p. ej. 'nir=5, red=4'", required=False)],
              risk=RISK_EDIT, aliases={"image": "layer", "imagen": "layer", "raster": "layer", "indice": "index",
                                       "bandas": "bands"})
    def spectral_index(layer, index="ndvi", bands=None):
        import numpy as np
        lyr = _raster(layer)
        idx = normalize(index or "ndvi").replace(" ", "")
        a, ds, info, name, notes = _index_array(lyr, idx, bands)
        path = rkit.out_path("%s %s" % (name, lyr.name()))
        rkit.write_like(ds, a, path)
        out = QgsRasterLayer(path, "%s %s" % (name, lyr.name()))
        _style_index(out, idx)
        _add(out)
        v = a[np.isfinite(a)]
        if not v.size:
            raise ToolError("El %s salió vacío: revisa las bandas." % name)
        px = rkit.pixel_area_m2(ds) / 1e4
        if idx in ("ndvi", "savi", "evi"):
            parts = [("Sin vegetación o agua (< 0.1): %.1f%% (%s)", v < 0.1),
                     ("Vegetación escasa (0.1–0.3): %.1f%% (%s)", (v >= 0.1) & (v < 0.3)),
                     ("Vegetación moderada (0.3–0.5): %.1f%% (%s)", (v >= 0.3) & (v < 0.5)),
                     ("Vegetación densa (≥ 0.5): %.1f%% (%s)", v >= 0.5)]
        elif idx in ("ndwi", "mndwi"):
            parts = [("Con agua (> 0): %.1f%% (%s)", v > 0), ("Sin agua (≤ 0): %.1f%% (%s)", v <= 0)]
        elif idx in ("ndbi", "bsi"):
            parts = [("Construido o suelo desnudo (> 0): %.1f%% (%s)", v > 0),
                     ("Vegetación o agua (≤ 0): %.1f%% (%s)", v <= 0)]
        elif idx == "nbr":
            parts = [("Posible quemado o suelo (< 0.1): %.1f%% (%s)", v < 0.1),
                     ("Con vegetación (≥ 0.1): %.1f%% (%s)", v >= 0.1)]
        else:
            parts = [("Valores positivos: %.1f%% (%s)", v > 0), ("Valores negativos o cero: %.1f%% (%s)", v <= 0)]
        summary = " ".join((lab % (100.0 * m.sum() / v.size, rkit.fmt_ha(m.sum() * px))) + "."
                           for lab, m in parts)
        formula = {"ndvi": "(NIR − Rojo)/(NIR + Rojo)", "ndwi": "(Verde − NIR)/(Verde + NIR)",
                   "mndwi": "(Verde − SWIR1)/(Verde + SWIR1)", "ndbi": "(SWIR1 − NIR)/(SWIR1 + NIR)",
                   "savi": "1.5·(NIR − Rojo)/(NIR + Rojo + 0.5)",
                   "evi": "2.5·(NIR − Rojo)/(NIR + 6·Rojo − 7.5·Azul + 1)", "nbr": "(NIR − SWIR2)/(NIR + SWIR2)",
                   "ndmi": "(NIR − SWIR1)/(NIR + SWIR1)",
                   "bsi": "((SWIR1 + Rojo) − (NIR + Azul))/((SWIR1 + Rojo) + (NIR + Azul))"}[idx]
        return {"message": "%s de '%s' = %s, con %s. Valores de %.2f a %.2f (media %.2f). %s Resultado en la capa "
                           "'%s'. %s" % (
            name, lyr.name(), formula, info, float(v.min()), float(v.max()), float(v.mean()), summary,
            out.name(), " ".join(notes)), "layers": [out.name()], "path": path}

    # ------------------------------------------------------------------ clasificación no supervisada
    def _kmeans(x, k, iters=25, seed=7):
        import numpy as np
        rng = np.random.default_rng(seed)
        c = [x[rng.integers(len(x))]]
        for _ in range(1, k):
            d = np.min(((x[:, None, :] - np.array(c)[None, :, :]) ** 2).sum(-1), axis=1)
            p = d / d.sum() if d.sum() > 0 else None
            c.append(x[rng.choice(len(x), p=p)])
        c = np.array(c)
        for _ in range(iters):
            lab = np.argmin(((x[:, None, :] - c[None, :, :]) ** 2).sum(-1), axis=1)
            new = np.array([x[lab == j].mean(0) if np.any(lab == j) else c[j] for j in range(k)])
            if np.allclose(new, c, atol=1e-6):
                break
            c = new
        return c

    @reg.tool("unsupervised_classification",
              "Clasificación NO supervisada (k-means, sin muestras) de una imagen multibanda en n clases "
              "espectrales. Da un ráster de clases con colores, la superficie de cada clase y una sugerencia de qué "
              "es cada una (agua, vegetación densa, suelo…) según su NDVI. Luego hay que nombrar las clases.",
              [Param("layer", "string", "imagen multibanda"),
               Param("classes", "integer", "número de clases", required=False, default=6),
               Param("bands", "string", "bandas a usar, p. ej. '2,3,4,5,6,7' (vacío = todas)", required=False)],
              risk=RISK_EDIT, aliases={"image": "layer", "imagen": "layer", "raster": "layer", "n": "classes",
                                       "clases": "classes", "k": "classes", "bandas": "bands"})
    def unsupervised_classification(layer, classes=6, bands=None):
        import numpy as np
        lyr = _raster(layer)
        k = max(2, min(15, int(classes or 6)))
        ds = rkit.open_ds(lyr)
        use = [int(b) for b in re.findall(r"\d+", str(bands or ""))] or list(range(1, lyr.bandCount() + 1))
        use = [b for b in use if 1 <= b <= lyr.bandCount()]
        if lyr.bandCount() > 1:
            try:
                roles, _l, _a = _sensor(lyr)
                if not bands and roles.get("thermal") in use and len(use) > 3:
                    use.remove(roles["thermal"])
            except ToolError:
                roles = {}
        else:
            roles = {}
        stack = np.stack([rkit.band(ds, b) for b in use], axis=-1)
        valid = np.all(np.isfinite(stack), axis=-1) & np.any(stack != 0, axis=-1)
        x = stack[valid]
        if len(x) < k * 10:
            raise ToolError("La imagen tiene muy pocos píxeles válidos para %d clases." % k)
        # misma escala para todas las bandas (están en las mismas unidades): estandarizar banda por banda
        # amplifica el ruido de las bandas planas y mezcla clases pequeñas como el agua
        mu, sd = x.mean(0), float(x.std()) or 1.0
        xs = (x - mu) / sd
        rng = np.random.default_rng(3)
        sample = xs[rng.choice(len(xs), size=min(len(xs), 60000), replace=False)]
        cent = _kmeans(sample, k)
        lab = np.empty(len(xs), dtype="int32")
        for i in range(0, len(xs), 200000):
            lab[i:i + 200000] = np.argmin(((xs[i:i + 200000, None, :] - cent[None, :, :]) ** 2).sum(-1), axis=1)
        # NDVI medio de cada clase (para ordenar y sugerir)
        nd = None
        if "nir" in roles and "red" in roles and roles["nir"] in use and roles["red"] in use:
            ni, ri = use.index(roles["nir"]), use.index(roles["red"])
            with np.errstate(divide="ignore", invalid="ignore"):
                nd = (x[:, ni] - x[:, ri]) / (x[:, ni] + x[:, ri])
        order = list(range(k))
        means = {}
        if nd is not None:
            for j in range(k):
                m = nd[lab == j]
                means[j] = float(np.nanmean(m)) if m.size else 0.0
            order = sorted(range(k), key=lambda j: means[j])
        remap = {j: i + 1 for i, j in enumerate(order)}
        out = np.zeros(stack.shape[:2], dtype="int32")
        out[valid] = np.vectorize(remap.get)(lab) if len(lab) else 0
        path = rkit.out_path("No supervisada %s" % lyr.name())
        from osgeo import gdal
        rkit.write_like(ds, out, path, nodata=0, dtype=gdal.GDT_Byte)
        res = QgsRasterLayer(path, "Clasificación no supervisada %s (%d clases)" % (lyr.name(), k))
        px = rkit.pixel_area_m2(ds)
        labels, colors, lines = [], [], []

        def guess(v):
            if v is None:
                return ""
            return ("agua o sombra" if v < 0.0 else "suelo desnudo, urbano o nubes" if v < 0.15 else
                    "vegetación escasa o pastizal" if v < 0.3 else "vegetación moderada o cultivo" if v < 0.5 else
                    "vegetación densa")
        palette_veg = ["#2b83ba", "#d7b5a6", "#f4e285", "#abdda4", "#66bd63", "#1a9850", "#006837", "#00441b"]
        for i in range(1, k + 1):
            j = order[i - 1]
            g = guess(means.get(j)) if means else ""
            labels.append("Clase %d%s" % (i, (" (" + g + "?)") if g else ""))
            if means:
                v = means[j]
                col = ("#2b83ba" if v < 0 else "#bdbdbd" if v < 0.15 else "#f4e285" if v < 0.3 else "#a6d96a"
                       if v < 0.5 else "#1a9850")
                colors.append(col if labels.count(labels[-1]) == 1 else palette_veg[i % len(palette_veg)])
            else:
                colors.append(CLASS_COLORS[(i - 1) % len(CLASS_COLORS)])
            n = int(np.count_nonzero(out == i))
            if means:
                lines.append("Clase %d: %s (%.1f%%), NDVI medio %.2f → ¿%s?" % (
                    i, rkit.fmt_ha(n * px / 1e4), 100.0 * n / max(1, len(lab)), means[j], g))
            else:
                lines.append("Clase %d: %s (%.1f%%)." % (i, rkit.fmt_ha(n * px / 1e4), 100.0 * n / max(1, len(lab))))
        rkit.paletted(res, list(range(1, k + 1)), labels, colors)
        _add(res)
        return {"message": "Clasifiqué '%s' en %d clases espectrales con k-means (bandas %s, sin muestras). %s "
                           "Son clases ESPECTRALES: revisa cada una sobre la imagen y nómbralas (o júntalas); para "
                           "clases temáticas con exactitud medida usa la clasificación supervisada con muestras." % (
                               lyr.name(), k, ",".join(map(str, use)), " ".join(lines)),
                "layers": [res.name()], "path": path}

    # ------------------------------------------------------------------ cambio de vegetación / deforestación
    @reg.tool("vegetation_change",
              "Compara la vegetación de dos fechas (imágenes multibanda o rásters de NDVI) para detectar "
              "deforestación, pérdida y ganancia de cobertura vegetal: NDVI de cada fecha, diferencia y clases "
              "(deforestación: era vegetación y ya no; pérdida de vigor; sin cambio; ganancia), superficie de cada "
              "una y polígonos de deforestación.",
              [Param("before", "string", "imagen o NDVI de la fecha anterior"),
               Param("after", "string", "imagen o NDVI de la fecha posterior"),
               Param("threshold", "number", "cambio mínimo de NDVI que cuenta", required=False, default=0.15),
               Param("min_area_ha", "number", "área mínima de un parche de deforestación", required=False,
                     default=0.5)],
              risk=RISK_EDIT, aliases={"antes": "before", "image1": "before", "layer1": "before", "despues": "after",
                                       "image2": "after", "layer2": "after", "umbral": "threshold"})
    def vegetation_change(before, after, threshold=0.15, min_area_ha=0.5):
        import numpy as np
        from osgeo import gdal
        b, a = _raster(before), _raster(after)
        t = float(threshold or 0.15)
        nb, ds, info_b, _, notes_b = _index_array(b, "ndvi")
        na, _ds2, info_a, _, notes_a = _index_array(a, "ndvi", ref_ds=ds)
        d = na - nb
        cls = np.zeros(d.shape, dtype="uint8")
        ok = np.isfinite(d)
        defo = ok & (nb >= 0.45) & ((na < 0.3) | (d < -0.3))
        cls[ok] = 3
        cls[ok & (d < -t)] = 2
        cls[defo] = 1
        cls[ok & (d > t)] = 4
        px = rkit.pixel_area_m2(ds)
        dpath = rkit.out_path("Diferencia NDVI %s %s" % (b.name(), a.name()))
        rkit.write_like(ds, d, dpath)
        cpath = rkit.out_path("Cambio vegetacion %s %s" % (b.name(), a.name()))
        rkit.write_like(ds, cls, cpath, nodata=0, dtype=gdal.GDT_Byte)
        dl = QgsRasterLayer(dpath, "Diferencia de NDVI (%s − %s)" % (a.name(), b.name()))
        rkit.ramp(dl, [(-0.6, "#67001f", "-0.6"), (-t, "#f4a582", "%.2f" % -t), (0.0, "#f7f7f7", "0"),
                       (t, "#a6dba0", "%.2f" % t), (0.6, "#00441b", "0.6")])
        cl = QgsRasterLayer(cpath, "Cambio de vegetación %s → %s" % (b.name(), a.name()))
        names = {1: "Deforestación (vegetación → sin vegetación)", 2: "Pérdida de vigor (NDVI bajó)",
                 3: "Sin cambio", 4: "Ganancia de vegetación"}
        rkit.paletted(cl, [1, 2, 3, 4], [names[i] for i in (1, 2, 3, 4)], ["#d7191c", "#fdae61", "#e8e8e8",
                                                                            "#1a9641"])
        _add(dl)
        _add(cl)
        areas = rkit.class_areas(cls, [1, 2, 3, 4], px)
        layers = [dl.name(), cl.name()]
        poly_msg = ""
        if areas[0][1] > 0:
            gp = rkit.polygonize(cpath, {1: names[1]}, "Deforestacion %s %s" % (b.name(), a.name()),
                                 min_area_m2=float(min_area_ha or 0) * 1e4)
            pl = QgsVectorLayer(gp + "|layername=zonas", "Deforestación %s → %s" % (b.name(), a.name()), "ogr")
            if pl.isValid() and pl.featureCount():
                from qgis.core import QgsFillSymbol, QgsSingleSymbolRenderer
                pl.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
                    {"color": "215,25,28,90", "outline_color": "#a50f15", "outline_width": "0.4"})))
                _add(pl)
                layers.append(pl.name())
                poly_msg = " Los parches de deforestación de %s ha o más están en '%s'." % (min_area_ha, pl.name())
        tpl = {1: "Deforestación: %s (%.1f%%).", 2: "Pérdida de vigor: %s (%.1f%%).", 3: "Sin cambio: %s (%.1f%%).",
               4: "Ganancia de vegetación: %s (%.1f%%)."}
        txt = " ".join(tpl[v] % (rkit.fmt_ha(ha), pct) for v, ha, pct in areas)
        notes = list(dict.fromkeys(notes_b + notes_a))
        return {"message": "Comparé el NDVI de '%s' (%s) y '%s' (%s). %s Criterios: deforestación = NDVI ≥ 0.45 "
                           "antes y < 0.3 después o una caída mayor que 0.3; pérdida o ganancia = cambio mayor que "
                           "%.2f.%s Conviene comparar imágenes de la misma época del año (lluvias o secas) para no "
                           "confundir la fenología con deforestación. %s" % (
                               b.name(), info_b or "NDVI", a.name(), info_a or "NDVI", txt, t, poly_msg,
                               " ".join(notes)), "layers": layers,
                "areas_ha": [[names[v], ha] for v, ha, _ in areas]}

    @reg.tool("vegetation_cover",
              "Cobertura vegetal dentro de un área (p. ej. la cuenca) a partir de una imagen multibanda o un NDVI: "
              "clases sin vegetación / escasa / moderada / densa, superficie y porcentaje de cada una. (Para una "
              "capa de polígonos de uso de suelo usa landuse_stats.)",
              [Param("layer", "string", "imagen multibanda o ráster de NDVI"),
               Param("area", "string", "polígono del área (cuenca, municipio…)", required=False)],
              risk=RISK_EDIT, aliases={"image": "layer", "imagen": "layer", "basin": "area", "cuenca": "area",
                                       "mask": "area", "zona": "area"})
    def vegetation_cover(layer, area=None):
        import numpy as np
        from osgeo import gdal
        lyr = qtools.resolve_layer(layer)
        if isinstance(lyr, QgsVectorLayer):
            if area:
                return reg.execute("landuse_stats", {"landuse": layer, "basin": area})
            raise ToolError("'%s' es vectorial: para la cobertura dentro de un área dime el polígono." % lyr.name())
        nd, ds, info, _, notes = _index_array(lyr, "ndvi")
        inside = np.isfinite(nd)
        aname = None
        if area:
            al = _vector(area)
            aname = al.name()
            inside &= rkit.geom_mask(ds, al) > 0
            if not inside.any():
                raise ToolError("La imagen y '%s' no se traslapan." % aname)
        cls = np.zeros(nd.shape, dtype="uint8")
        cls[inside & (nd < 0.1)] = 1
        cls[inside & (nd >= 0.1) & (nd < 0.3)] = 2
        cls[inside & (nd >= 0.3) & (nd < 0.5)] = 3
        cls[inside & (nd >= 0.5)] = 4
        names = {1: "Sin vegetación o agua (NDVI < 0.1)", 2: "Vegetación escasa (0.1–0.3)",
                 3: "Vegetación moderada (0.3–0.5)", 4: "Vegetación densa (≥ 0.5)"}
        path = rkit.out_path("Cobertura vegetal %s" % (aname or lyr.name()))
        rkit.write_like(ds, cls, path, nodata=0, dtype=gdal.GDT_Byte)
        out = QgsRasterLayer(path, "Cobertura vegetal%s" % ((" en " + aname) if aname else " " + lyr.name()))
        rkit.paletted(out, [1, 2, 3, 4], [names[i] for i in (1, 2, 3, 4)], ["#d8b365", "#f6e8c3", "#a6d96a",
                                                                            "#1a9850"])
        _add(out)
        areas = rkit.class_areas(cls, [1, 2, 3, 4], rkit.pixel_area_m2(ds))
        veg = sum(pct for v, _ha, pct in areas if v >= 2)
        dense = sum(pct for v, _ha, pct in areas if v >= 3)
        tpl = {1: "Sin vegetación o agua: %s (%.1f%%).", 2: "Vegetación escasa: %s (%.1f%%).",
               3: "Vegetación moderada: %s (%.1f%%).", 4: "Vegetación densa: %s (%.1f%%)."}
        head = ("Cobertura vegetal dentro de '%s' con el NDVI (%s)." % (aname, info or "NDVI")) if aname else \
            ("Cobertura vegetal de '%s' con el NDVI (%s)." % (lyr.name(), info or "NDVI"))
        return {"message": "%s %s En total %.1f%% tiene vegetación y %.1f%% vegetación moderada o densa. "
                           "Resultado en la capa '%s'. %s" % (head, " ".join(tpl[v] % (rkit.fmt_ha(ha), pct) for v, ha, pct in areas),
                                          veg, dense, out.name(), " ".join(notes)), "layers": [out.name()]}


    # ------------------------------------------------------------------ rugosidad del terreno
    @reg.tool("terrain_ruggedness",
              "Índice de rugosidad del terreno (TRI de Riley et al. 1999) del MDE: raíz de la suma de las "
              "diferencias de altura al cuadrado con las 8 celdas vecinas, en metros, con las clases de Riley "
              "(llano a extremadamente rugoso) y su superficie.",
              [Param("dem", "string", "MDE")],
              risk=RISK_EDIT, aliases={"mde": "dem", "layer": "dem", "raster": "dem"})
    def terrain_ruggedness(dem):
        import numpy as np
        dl = _raster(dem)
        ds = rkit.open_ds(dl)
        z = rkit.band(ds, 1)
        p = np.pad(z, 1, mode="edge")
        acc = np.zeros_like(z)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx or dy:
                    nb = p[1 + dy:1 + dy + z.shape[0], 1 + dx:1 + dx + z.shape[1]]
                    acc += np.where(np.isfinite(nb), (nb - z) ** 2, 0)
        tri = np.sqrt(acc)
        tri[~np.isfinite(z)] = np.nan
        path = rkit.out_path("Rugosidad %s" % dl.name())
        rkit.write_like(ds, tri, path)
        out = QgsRasterLayer(path, "Rugosidad del terreno (TRI) %s" % dl.name())
        breaks = [(80, "Llano", "#ffffcc"), (116, "Casi llano", "#c7e9b4"), (161, "Ligeramente rugoso", "#7fcdbb"),
                  (239, "Rugosidad intermedia", "#41b6c4"), (497, "Moderadamente rugoso", "#1d91c0"),
                  (958, "Muy rugoso", "#225ea8"), (1e9, "Extremadamente rugoso", "#0c2c84")]
        v = tri[np.isfinite(tri)]
        px = rkit.pixel_area_m2(ds) / 1e4
        stops, lines, lo = [], [], 0
        for hi, name, col in breaks:
            n = int(np.count_nonzero((v > lo) & (v <= hi) if lo else v <= hi))
            stops.append((hi if hi < 1e9 else float(v.max()) + 1, col, "%s (%s)" % (name, ("%g–%g m" % (lo, hi))
                                                                          if hi < 1e9 else "> 958 m")))
            if n:
                lines.append("Clase de Riley %s: %.1f%% (%s)." % (name, 100.0 * n / v.size, rkit.fmt_ha(n * px)))
            lo = hi
        rkit.ramp(out, stops, discrete=True)
        _add(out)
        gt = ds.GetGeoTransform()
        return {"message": "Rugosidad del terreno (TRI de Riley) de '%s' con celdas de %g m: de %.1f a %.1f m "
                           "(media %.1f m). %s Ojo: el TRI crece con el tamaño de celda; las "
                           "clases de Riley se definieron para celdas de ~1 km, así que con MDE finos casi todo "
                           "sale «llano»: compara valores entre zonas más que las clases." % (
                               dl.name(), abs(gt[1]), float(v.min()), float(v.max()), float(v.mean()),
                               " ".join(lines)), "layers": [out.name()], "path": path}

    # ------------------------------------------------------------------ zonas inundables
    @reg.tool("flood_zones",
              "Zonas susceptibles a inundación con la elevación y la cercanía a los cauces: altura de cada celda "
              "sobre el cauce más cercano (tipo HAND) y distancia al cauce. Clases alta / media / baja, superficie, "
              "y polígonos para cruzar con localidades. Necesita el MDE y la red de ríos (si no hay, primero "
              "extrae la red de drenaje).",
              [Param("dem", "string", "MDE"),
               Param("streams", "string", "ríos o red de drenaje (líneas)"),
               Param("max_height", "number", "altura sobre el cauce para susceptibilidad media (m)",
                     required=False, default=5),
               Param("max_distance", "number", "distancia al cauce para susceptibilidad media (m)", required=False,
                     default=500)],
              risk=RISK_EDIT, aliases={"mde": "dem", "rios": "streams", "rivers": "streams", "cauces": "streams",
                                       "altura": "max_height", "distancia": "max_distance"})
    def flood_zones(dem, streams, max_height=5, max_distance=500):
        import numpy as np
        from osgeo import gdal
        dl = _raster(dem)
        sl = _vector(streams)
        if dl.crs().isGeographic():
            raise ToolError("El MDE '%s' está en grados: reproyéctalo a UTM para medir distancias." % dl.name())
        h, dmax = float(max_height or 5), float(max_distance or 500)
        ds = rkit.open_ds(dl)
        z = rkit.band(ds, 1)
        riv = rkit.geom_mask(ds, sl, all_touched=True) > 0
        riv &= np.isfinite(z)
        if not riv.any():
            raise ToolError("Los ríos '%s' no caen sobre el MDE '%s'." % (sl.name(), dl.name()))
        drv = gdal.GetDriverByName("MEM")
        # elevación del cauce más cercano: se rellena desde las celdas de río (inverso de la distancia)
        e = drv.Create("", ds.RasterXSize, ds.RasterYSize, 1, gdal.GDT_Float32)
        e.SetGeoTransform(ds.GetGeoTransform())
        e.SetProjection(ds.GetProjection())
        eb = e.GetRasterBand(1)
        eb.SetNoDataValue(-9999)
        eb.WriteArray(np.where(riv, z, -9999).astype("float32"))
        gdal.FillNodata(eb, None, maxSearchDist=int(2.5 * dmax / abs(ds.GetGeoTransform()[1])) + 2,
                        smoothingIterations=0)
        zr = eb.ReadAsArray().astype("float64")
        zr[zr == -9999] = np.nan
        hand = z - zr
        # distancia al cauce
        p = drv.Create("", ds.RasterXSize, ds.RasterYSize, 1, gdal.GDT_Byte)
        p.SetGeoTransform(ds.GetGeoTransform())
        p.SetProjection(ds.GetProjection())
        p.GetRasterBand(1).WriteArray(riv.astype("uint8"))
        dist = drv.Create("", ds.RasterXSize, ds.RasterYSize, 1, gdal.GDT_Float32)
        dist.SetGeoTransform(ds.GetGeoTransform())
        dist.SetProjection(ds.GetProjection())
        gdal.ComputeProximity(p.GetRasterBand(1), dist.GetRasterBand(1), ["VALUES=1", "DISTUNITS=GEO"])
        dd = dist.GetRasterBand(1).ReadAsArray().astype("float64")
        ok = np.isfinite(z) & np.isfinite(hand)
        cls = np.zeros(z.shape, dtype="uint8")
        cls[ok & (hand <= 2 * h) & (dd <= 2 * dmax)] = 1
        cls[ok & (hand <= h) & (dd <= dmax)] = 2
        cls[ok & (hand <= 0.4 * h) & (dd <= 0.4 * dmax)] = 3
        cls[riv] = 3
        names = {3: "Alta", 2: "Media", 1: "Baja"}
        path = rkit.out_path("Zonas inundables %s" % dl.name())
        rkit.write_like(ds, cls, path, nodata=0, dtype=gdal.GDT_Byte)
        hpath = rkit.out_path("Altura sobre cauce %s" % dl.name())
        rkit.write_like(ds, np.where(ok, np.maximum(hand, 0), np.nan), hpath)
        hl = QgsRasterLayer(hpath, "Altura sobre el cauce más cercano (m)")
        rkit.ramp(hl, [(0, "#08306b", "0 m"), (h, "#6baed6", "%g m" % h), (4 * h, "#deebf7", "%g m" % (4 * h)),
                       (20 * h, "#ffffff", "%g m" % (20 * h))])
        out = QgsRasterLayer(path, "Susceptibilidad a inundación (%s)" % dl.name())
        rkit.paletted(out, [3, 2, 1], ["Alta", "Media", "Baja"], ["#08519c", "#4292c6", "#c6dbef"])
        hl.setCustomProperty("owen/hidden", True)
        _add(hl)
        project().layerTreeRoot().findLayer(hl.id()).setItemVisibilityChecked(False)
        _add(out)
        gp = rkit.polygonize(path, names, "Zonas inundables %s" % dl.name(), min_area_m2=rkit.pixel_area_m2(ds) * 4)
        pl = QgsVectorLayer(gp + "|layername=zonas", "Zonas inundables", "ogr")
        layers = [hl.name(), out.name()]
        if pl.isValid():
            from qgis.core import QgsCategorizedSymbolRenderer, QgsFillSymbol, QgsRendererCategory
            cats = [QgsRendererCategory(name, QgsFillSymbol.createSimple(
                {"color": col, "outline_color": "#08306b", "outline_width": "0.2"}), "Susceptibilidad " + name.lower())
                for name, col in (("Alta", "8,81,156,140"), ("Media", "66,146,198,120"), ("Baja", "198,219,239,110"))]
            pl.setRenderer(QgsCategorizedSymbolRenderer("nombre", cats))
            _add(pl)
            layers.append(pl.name())
        areas = rkit.class_areas(cls, [3, 2, 1], rkit.pixel_area_m2(ds))
        return {"message": "Zonas susceptibles a inundación de '%s' junto a '%s'. %s Criterios: alta = hasta "
                           "%.1f m sobre el cauce y %.0f m de él; media = %.0f m y %.0f m; baja = %.0f m y %.0f m. "
                           "Es una aproximación topográfica (no un modelo hidráulico): no considera caudales, "
                           "periodos de retorno ni obras. Los polígonos están en 'Zonas inundables' para cruzarlos "
                           "con localidades." % (
                               dl.name(), sl.name(), " ".join(
                                   {3: "Susceptibilidad alta: %s.", 2: "Susceptibilidad media: %s.",
                                    1: "Susceptibilidad baja: %s."}[v] % rkit.fmt_ha(ha) for v, ha, _p in areas),
                               0.4 * h, 0.4 * dmax, h, dmax, 2 * h, 2 * dmax), "layers": layers}

    # ------------------------------------------------------------------ proximidad
    @reg.tool("proximity_map",
              "Mapa de proximidad (distancia euclidiana) a una capa (carreteras, ríos, localidades…): ráster de "
              "distancia en metros con clases (por defecto 250, 500, 1000, 2000 y 5000 m) y superficie de cada "
              "franja.",
              [Param("layer", "string", "capa de la que se mide la distancia"),
               Param("distances", "string", "límites de las franjas en metros, p. ej. '100,500,1000'",
                     required=False),
               Param("cell_size", "number", "tamaño de celda en metros (vacío = automático)", required=False),
               Param("extent_layer", "string", "capa que define el área (vacío = la capa más un margen)",
                     required=False)],
              risk=RISK_EDIT, aliases={"input": "layer", "capa": "layer", "distancias": "distances",
                                       "breaks": "distances", "pixel": "cell_size", "area": "extent_layer",
                                       "extent": "extent_layer"})
    def proximity_map(layer, distances=None, cell_size=None, extent_layer=None):
        import numpy as np
        from osgeo import gdal, osr
        from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform
        lyr = _vector(layer)
        breaks = sorted({float(x) for x in re.findall(r"\d+(?:\.\d+)?", str(distances or ""))}) or \
            [250, 500, 1000, 2000, 5000]
        crs = lyr.crs()
        if crs.isGeographic():
            pc = project().crs()
            if pc.isValid() and not pc.isGeographic():
                crs = pc
            else:
                c = lyr.extent().center()
                c = QgsCoordinateTransform(lyr.crs(), QgsCoordinateReferenceSystem("EPSG:4326"),
                                           project()).transform(c)
                zone = int((c.x() + 180) // 6) + 1
                crs = QgsCoordinateReferenceSystem("EPSG:%d" % ((32600 if c.y() >= 0 else 32700) + zone))
        src = qtools.resolve_layer(extent_layer) if extent_layer else lyr
        ext = QgsCoordinateTransform(src.crs(), crs, project()).transformBoundingBox(src.extent())
        if not extent_layer:
            ext.grow(breaks[-1])
        w, hgt = ext.width(), ext.height()
        cs = float(cell_size) if cell_size else max(10.0, round(max(w, hgt) / 1500.0, -1) or 10.0)
        nx, ny = max(1, int(w / cs)), max(1, int(hgt / cs))
        if nx * ny > 40e6:
            raise ToolError("El área es muy grande para celdas de %g m (%d × %d). Usa un cell_size mayor." % (
                cs, nx, ny))
        drv = gdal.GetDriverByName("MEM")
        ref = drv.Create("", nx, ny, 1, gdal.GDT_Byte)
        ref.SetGeoTransform((ext.xMinimum(), cs, 0, ext.yMaximum(), 0, -cs))
        sr = osr.SpatialReference()
        sr.ImportFromWkt(crs.toWkt())
        ref.SetProjection(sr.ExportToWkt())
        m = rkit.geom_mask(ref, lyr, all_touched=True) > 0
        if not m.any():
            raise ToolError("'%s' no tiene entidades dentro del área." % lyr.name())
        ref.GetRasterBand(1).WriteArray(m.astype("uint8"))
        path = rkit.out_path("Proximidad %s" % lyr.name())
        dist = gdal.GetDriverByName("GTiff").Create(path, nx, ny, 1, gdal.GDT_Float32, ["COMPRESS=DEFLATE"])
        dist.SetGeoTransform(ref.GetGeoTransform())
        dist.SetProjection(ref.GetProjection())
        gdal.ComputeProximity(ref.GetRasterBand(1), dist.GetRasterBand(1), ["VALUES=1", "DISTUNITS=GEO"])
        if extent_layer:
            inside = rkit.geom_mask(ref, src) > 0
            b = dist.GetRasterBand(1)
            a = b.ReadAsArray()
            a[~inside] = -9999
            b.WriteArray(a)
            b.SetNoDataValue(-9999)
        dist.FlushCache()
        a = dist.GetRasterBand(1).ReadAsArray()
        dist = None
        out = QgsRasterLayer(path, "Proximidad a %s (m)" % lyr.name())
        cols = ["#7a0177", "#c51b8a", "#f768a1", "#fbb4b9", "#feebe2", "#f7f7f7", "#ffffff"]
        stops = []
        lo = 0
        for i, bk in enumerate(breaks):
            stops.append((bk, cols[min(i, len(cols) - 1)], "%g–%g m" % (lo, bk)))
            lo = bk
        stops.append((float(np.nanmax(a)) + 1, "#ffffff", "> %g m" % breaks[-1]))
        rkit.ramp(out, stops, discrete=True)
        _add(out)
        valid = a >= 0
        px = cs * cs / 1e4
        lines, lo = [], 0
        for bk in breaks:
            n = int(np.count_nonzero(valid & (a > lo if lo else a >= 0) & (a <= bk)))
            lines.append("Franja de %g a %g m: %s." % (lo, bk, rkit.fmt_ha(n * px)))
            lo = bk
        lines.append("Franja de más de %g m: %s." % (breaks[-1],
                                                      rkit.fmt_ha(np.count_nonzero(valid & (a > breaks[-1])) * px)))
        return {"message": "Mapa de proximidad a '%s' (celda de %g m, %s). %s Resultado en la capa '%s'." % (
            lyr.name(), cs, crs.authid(), " ".join(lines), out.name()), "layers": [out.name()], "path": path}

    # ------------------------------------------------------------------ susceptibilidad a deslizamientos
    GEO_SCORES = [(5, ("lutita", "arcilla", "toba", "ceniza", "piroclast", "aluvi", "coluvi", "residual", "talud",
                       "lahar", "brecha volc", "intemperiz", "limo", "qal", "qho")),
                  (4, ("arenisca", "conglomerado", "marga", "esquisto", "filita", "pizarra", "brecha", "lodolita")),
                  (2, ("caliza", "dolomia", "riolita", "andesita", "dacita", "ignimbrita", "toba soldada")),
                  (1, ("granito", "basalto", "granodiorita", "gneis", "cuarcita", "diorita", "gabro", "metamorf"))]
    VEG_SCORES = [(1, ("bosque", "selva", "manglar", "arbolado")), (2, ("matorral", "chaparral", "palmar")),
                  (3, ("pastizal", "pradera", "sabana", "vegetacion secundaria")),
                  (4, ("agricult", "cultivo", "riego", "temporal")),
                  (5, ("sin vegetacion", "desprovisto", "erosion", "urbano", "asentamiento", "banco", "suelo desnudo",
                       "zona urbana"))]

    def _text_scores(layer, field, table, default):
        from qgis.core import QgsField  # noqa: F401
        names = layer.fields().names()
        if field and field not in names:
            low = {normalize(n): n for n in names}
            field = low.get(normalize(field))
        if not field:
            pref = ("litolog", "roca", "descrip", "clave", "uso", "vegeta", "tipo", "cobertura", "nombre", "clase")
            field = next((n for p in pref for n in names if normalize(n).startswith(p) or p in normalize(n)), None)
        if not field:
            raise ToolError("¿Qué campo de '%s' describe la litología o la cobertura? Campos: %s." % (
                layer.name(), ", ".join(names)))
        scores, unknown = {}, set()
        for f in layer.getFeatures():
            t = normalize(str(f[field] or ""))
            s = next((sc for sc, words in table if any(w in t for w in words)), None)
            if s is None:
                unknown.add(str(f[field]))
                s = default
            scores[f.id()] = s
        return scores, field, unknown

    @reg.tool("landslide_susceptibility",
              "Susceptibilidad a deslizamientos (remoción en masa) por superposición ponderada de pendiente "
              "(del MDE), geología (litología de los polígonos: lutitas, tobas, aluvión… más susceptibles; granito, "
              "basalto… menos) y cobertura vegetal (NDVI de una imagen o polígonos de uso de suelo). Pesos por "
              "defecto 0.5 / 0.3 / 0.2. Clases muy baja a muy alta con superficie.",
              [Param("dem", "string", "MDE"),
               Param("geology", "string", "polígonos de geología", required=False),
               Param("geology_field", "string", "campo de litología", required=False),
               Param("vegetation", "string", "imagen/NDVI o polígonos de uso de suelo y vegetación", required=False),
               Param("vegetation_field", "string", "campo de uso de suelo", required=False),
               Param("weights", "string", "pesos pendiente, geología, vegetación, p. ej. '0.5,0.3,0.2'",
                     required=False)],
              risk=RISK_EDIT, aliases={"mde": "dem", "geologia": "geology", "litologia": "geology",
                                       "vegetacion": "vegetation", "cobertura": "vegetation", "uso_suelo": "vegetation",
                                       "landuse": "vegetation", "ndvi": "vegetation", "pesos": "weights"})
    def landslide_susceptibility(dem, geology=None, geology_field=None, vegetation=None, vegetation_field=None,
                                 weights=None):
        import numpy as np
        from osgeo import gdal
        dl = _raster(dem)
        if dl.crs().isGeographic():
            raise ToolError("El MDE '%s' está en grados: reproyéctalo a UTM para calcular la pendiente." % dl.name())
        ds = rkit.open_ds(dl)
        z = rkit.band(ds, 1)
        gt = ds.GetGeoTransform()
        gy, gx = np.gradient(np.where(np.isfinite(z), z, np.nanmean(z)), abs(gt[5]), gt[1])
        slope = np.degrees(np.arctan(np.hypot(gx, gy)))
        s_slope = np.select([slope < 5, slope < 15, slope < 25, slope < 35], [1, 2, 3, 4], 5).astype("float64")
        w = [float(x) for x in re.findall(r"\d*\.?\d+", str(weights or ""))] or [0.5, 0.3, 0.2]
        w += [0.0] * (3 - len(w))
        total = w[0] * s_slope
        wsum = w[0]
        notes, used = [], ["Pendiente con peso %.2f." % w[0]]
        if geology:
            gl = _vector(geology)
            sc, fld, unk = _text_scores(gl, geology_field, GEO_SCORES, 3)
            g = rkit.geom_mask(ds, gl, attribute=sc)
            g[g == 0] = 3
            total = total + w[1] * g
            wsum += w[1]
            used.append("Geología de '%s' (campo %s) con peso %.2f." % (gl.name(), fld, w[1]))
            if unk:
                notes.append("Litologías sin regla (valor medio 3): %s." % ", ".join(sorted(unk)[:8]))
        if vegetation:
            vl = qtools.resolve_layer(vegetation)
            if isinstance(vl, QgsRasterLayer):
                nd, _d, _i, _n, _nt = _index_array(vl, "ndvi", ref_ds=ds)
                v = np.select([nd < 0.1, nd < 0.2, nd < 0.35, nd < 0.5], [5, 4, 3, 2], 1).astype("float64")
                v[~np.isfinite(nd)] = 3
                used.append("Vegetación con el NDVI de '%s' con peso %.2f." % (vl.name(), w[2]))
            else:
                sc, fld, unk = _text_scores(vl, vegetation_field, VEG_SCORES, 3)
                v = rkit.geom_mask(ds, vl, attribute=sc)
                v[v == 0] = 3
                used.append("Uso de suelo de '%s' (campo %s) con peso %.2f." % (vl.name(), fld, w[2]))
                if unk:
                    notes.append("Coberturas sin regla (valor medio 3): %s." % ", ".join(sorted(unk)[:8]))
            total = total + w[2] * v
            wsum += w[2]
        score = total / wsum
        score[~np.isfinite(z)] = np.nan
        cls = np.zeros(z.shape, dtype="uint8")
        ok = np.isfinite(score)
        cls[ok] = np.digitize(score[ok], [1.8, 2.6, 3.4, 4.2]) + 1
        names = ["Muy baja", "Baja", "Media", "Alta", "Muy alta"]
        path = rkit.out_path("Susceptibilidad deslizamientos %s" % dl.name())
        rkit.write_like(ds, cls, path, nodata=0, dtype=gdal.GDT_Byte)
        out = QgsRasterLayer(path, "Susceptibilidad a deslizamientos")
        rkit.paletted(out, [1, 2, 3, 4, 5], names, ["#1a9641", "#a6d96a", "#ffffbf", "#fdae61", "#d7191c"])
        _add(out)
        areas = rkit.class_areas(cls, [1, 2, 3, 4, 5], rkit.pixel_area_m2(ds))
        if not geology and not vegetation:
            notes.append("Sin geología ni vegetación el resultado depende solo de la pendiente.")
        elif not geology:
            notes.append("Sin geología el resultado depende más de la pendiente.")
        elif not vegetation:
            notes.append("Sin vegetación el resultado depende más de la pendiente.")
        tpl = {1: "Susceptibilidad muy baja: %s (%.1f%%).", 2: "Susceptibilidad baja: %s (%.1f%%).",
               3: "Susceptibilidad media: %s (%.1f%%).", 4: "Susceptibilidad alta: %s (%.1f%%).",
               5: "Susceptibilidad muy alta: %s (%.1f%%)."}
        return {"message": "Susceptibilidad a deslizamientos por superposición ponderada. %s Puntajes 1–5: pendiente "
                           "<5° = 1 … >35° = 5; litologías blandas o deleznables (lutita, toba, aluvión) = 5 y rocas "
                           "sanas (granito, basalto) = 1; bosque = 1 … sin vegetación = 5. %s %s Valídala con un "
                           "inventario de deslizamientos y ajusta los pesos si hace falta." % (
                               " ".join(used), " ".join(tpl[v] % (rkit.fmt_ha(ha), p) for v, ha, p in areas),
                               " ".join(notes)), "layers": [out.name()], "path": path}

    # ------------------------------------------------------------------ cambio de uso de suelo (polígonos)
    @reg.tool("compare_periods", "Compara dos fechas de imágenes, clases ráster o polígonos y crea mapa y tabla.",
              [Param("before", "string", "capa inicial"), Param("after", "string", "capa final"),
               Param("kind", "string", "imágenes multibanda o clases de uso del suelo",
                     required=False, enum=["imagenes", "uso"])], risk=RISK_EDIT)
    def compare_periods(before, after, kind=None):
        from qgis.core import QgsFeature
        b, a = qtools.resolve_layer(before), qtools.resolve_layer(after)
        if b.id() == a.id() or not b.isValid() or not a.isValid():
            raise ToolError("Elige dos capas válidas y distintas.")
        pair = {"before": b.id(), "after": a.id()}
        if isinstance(b, QgsVectorLayer) and isinstance(a, QgsVectorLayer):
            if kind == "imagenes" or any(int(getattr(l.geometryType(), "value", l.geometryType())) != 2 for l in (b, a)):
                raise ToolError("Para uso del suelo necesito dos capas de polígonos.")
            return reg.execute("landuse_change", pair)
        if not all(isinstance(l, QgsRasterLayer) for l in (b, a)):
            raise ToolError("Compara dos imágenes o dos capas del mismo tipo de uso del suelo.")
        if all(l.bandCount() >= 4 for l in (b, a)) and kind != "uso":
            out = reg.execute("vegetation_change", pair)
        elif all(l.bandCount() == 1 for l in (b, a)) and kind != "imagenes":
            out = reg.execute("detect_change", pair)
        else:
            raise ToolError("Usa dos imágenes con rojo e infrarrojo o dos rásters clasificados de una banda.")
        tab = QgsVectorLayer("None?field=cambio:string(150)&field=area_ha:double",
                             "Cambios %s → %s" % (b.name(), a.name()), "memory")
        rows = []
        for label, area in out["areas_ha"]:
            f = QgsFeature(tab.fields())
            f.setAttributes([label, area])
            rows.append(f)
        if not tab.dataProvider().addFeatures(rows)[0]:
            raise ToolError("No se pudo generar la tabla de superficies.")
        _add(tab, mark=False)
        out["layers"].append(tab.name())
        out["message"] += " Tabla de cambios en hectáreas «%s»." % tab.name()
        return out

    @reg.tool("landuse_change",
              "Cambio de uso de suelo entre dos fechas con capas de POLÍGONOS: cruza ambas, crea una capa de "
              "cambios (uso anterior → uso actual, área en ha) simbolizada y una matriz de transiciones con las "
              "superficies. (Para rásters de clases usa detect_change.)",
              [Param("before", "string", "uso de suelo de la fecha anterior"),
               Param("after", "string", "uso de suelo de la fecha posterior"),
               Param("field", "string", "campo de la clase de uso (vacío = automático)", required=False),
               Param("field_after", "string", "campo en la capa posterior si se llama distinto", required=False)],
              risk=RISK_EDIT, aliases={"antes": "before", "layer1": "before", "despues": "after", "layer2": "after",
                                       "campo": "field"})
    def landuse_change(before, after, field=None, field_after=None):
        from qgis.core import (QgsCategorizedSymbolRenderer, QgsDistanceArea, QgsFeature, QgsField, QgsFillSymbol,
                               QgsRendererCategory)
        b, a = qtools.resolve_layer(before), qtools.resolve_layer(after)
        if isinstance(b, QgsRasterLayer) or isinstance(a, QgsRasterLayer):
            return reg.execute("detect_change", {"before": before, "after": after})

        def pick(lyr, f):
            names = lyr.fields().names()
            if f:
                m = {normalize(n): n for n in names}.get(normalize(f))
                if m:
                    return m
            pref = ("uso", "cobertura", "veget", "clase", "tipo", "descrip", "categ", "nombre")
            return next((n for p in pref for n in names if p in normalize(n)), None)
        fb = pick(b, field)
        fa = pick(a, field_after or field) or fb
        if not fb or fa not in a.fields().names():
            raise ToolError("¿Qué campo tiene el uso de suelo? '%s': %s; '%s': %s." % (
                b.name(), ", ".join(b.fields().names()), a.name(), ", ".join(a.fields().names())))
        res = rkit.run("native:intersection", {"INPUT": b, "OVERLAY": a, "INPUT_FIELDS": [fb], "OVERLAY_FIELDS": [fa],
                                               "OVERLAY_FIELDS_PREFIX": "act_", "OUTPUT": "memory:"})["OUTPUT"]
        if isinstance(res, str):
            res = QgsVectorLayer(res, "x", "ogr")
        fa2 = "act_" + fa
        da = QgsDistanceArea()
        da.setSourceCrs(res.crs(), project().transformContext())
        da.setEllipsoid(project().ellipsoid() or "EPSG:7030")
        out = QgsVectorLayer("MultiPolygon?crs=%s" % res.crs().authid(),
                             "Cambio de uso de suelo %s → %s" % (b.name(), a.name()), "memory")
        try:
            from qgis.PyQt.QtCore import QVariant
            ts, td = QVariant.String, QVariant.Double
        except (ImportError, AttributeError):
            from qgis.PyQt.QtCore import QMetaType
            ts, td = QMetaType.Type.QString, QMetaType.Type.Double
        pr = out.dataProvider()
        pr.addAttributes([QgsField("uso_ant", ts), QgsField("uso_act", ts), QgsField("cambio", ts),
                          QgsField("area_ha", td)])
        out.updateFields()
        trans, feats = {}, []
        for f in res.getFeatures():
            u0, u1 = str(f[fb] if f[fb] is not None else "—"), str(f[fa2] if f[fa2] is not None else "—")
            ha = da.measureArea(f.geometry()) / 1e4
            ch = "Sin cambio" if normalize(u0) == normalize(u1) else "%s → %s" % (u0, u1)
            trans[(u0, u1)] = trans.get((u0, u1), 0.0) + ha
            nf = QgsFeature(out.fields())
            nf.setGeometry(f.geometry())
            nf.setAttributes([u0, u1, ch, round(ha, 3)])
            feats.append(nf)
        pr.addFeatures(feats)
        out.updateExtents()
        totals = {}
        for (u0, u1), ha in trans.items():
            if normalize(u0) != normalize(u1):
                key = "%s → %s" % (u0, u1)
                totals[key] = totals.get(key, 0) + ha
        cats = [QgsRendererCategory("Sin cambio", QgsFillSymbol.createSimple(
            {"color": "#e0e0e0", "outline_color": "#bdbdbd", "outline_width": "0.1"}), "Sin cambio")]
        top = sorted(totals.items(), key=lambda kv: -kv[1])
        for i, (k, ha) in enumerate(top[:14]):
            cats.append(QgsRendererCategory(k, QgsFillSymbol.createSimple(
                {"color": CLASS_COLORS[i % len(CLASS_COLORS)], "outline_color": "#636363", "outline_width": "0.1"}),
                "%s (%s)" % (k, rkit.fmt_ha(ha))))
        out.setRenderer(QgsCategorizedSymbolRenderer("cambio", cats))
        _add(out)
        same = sum(ha for (u0, u1), ha in trans.items() if normalize(u0) == normalize(u1))
        tot = same + sum(totals.values())
        lines = "; ".join("%s: %s" % (k, rkit.fmt_ha(ha)) for k, ha in top[:8])
        # matriz de transiciones como tabla
        classes = sorted({k[0] for k in trans} | {k[1] for k in trans})
        tab = QgsVectorLayer("None", "Matriz de transiciones %s → %s" % (b.name(), a.name()), "memory")
        tab.dataProvider().addAttributes([QgsField("uso_anterior", ts)] +
                                         [QgsField(c[:60] or "sin_dato", td) for c in classes] +
                                         [QgsField("total_ha", td)])
        tab.updateFields()
        rows = []
        for u0 in classes:
            vals = [round(trans.get((u0, u1), 0.0), 2) for u1 in classes]
            nf = QgsFeature(tab.fields())
            nf.setAttributes([u0] + vals + [round(sum(vals), 2)])
            rows.append(nf)
        tab.dataProvider().addFeatures(rows)
        _add(tab, mark=False)
        return {"message": "Cambio de uso de suelo entre '%s' (%s) y '%s' (%s): de %s analizadas, %.1f%% sin "
                           "cambio y %s cambiaron. Principales transiciones: %s. Capas '%s' y '%s' (filas = uso "
                           "anterior, columnas = uso actual, en ha)." % (
                               b.name(), fb, a.name(), fa, rkit.fmt_ha(tot), 100.0 * same / tot if tot else 0,
                               rkit.fmt_ha(tot - same), lines or "ninguna", out.name(), tab.name()),
                "layers": [out.name(), tab.name()]}

    from . import change_tools
    change_tools.register(qtools)
    return reg
