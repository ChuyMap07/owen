"""Calibración por banda e índices. GDAL lee DN sin aplicar GetScale/GetOffset."""
import math
import re
from pathlib import Path
from xml.etree import ElementTree as ET

from .registry import ToolError

USGS = "https://www.usgs.gov/faqs/how-do-i-use-a-scale-factor-landsat-level-2-science-products"
TOA = "https://www.usgs.gov/landsat-missions/using-usgs-landsat-level-1-data-product/"
ESA = "https://sentiwiki.copernicus.eu/web/s2-products"
S2 = ("1", "2", "3", "4", "5", "6", "7", "8", "8A", "9", "10", "11", "12")
_MAX_XML = 16000000


def _parse_xml(raw):
    """Leer por eventos con Qt, sin resolver recursos externos ni admitir DTD."""
    from qgis.PyQt.QtCore import QByteArray, QXmlStreamReader
    if len(raw) > _MAX_XML:
        raise ToolError("XML de metadatos demasiado grande.")
    reader = QXmlStreamReader(QByteArray(raw) if isinstance(raw, bytes) else raw)
    tree = ET.TreeBuilder()
    while not reader.atEnd():
        reader.readNext()
        if reader.isDTD() or reader.isEntityReference():
            raise ToolError("El XML contiene una definición de documento no admitida.")
        if reader.isStartElement():
            tree.start(str(reader.name()), {str(a.name()): str(a.value()) for a in reader.attributes()})
        elif reader.isEndElement():
            tree.end(str(reader.name()))
        elif reader.isCharacters() and not reader.isWhitespace():
            tree.data(str(reader.text()))
    if reader.hasError():
        raise ToolError("No pude leer el XML del producto.")
    return tree.close()


def _xml(path):
    try:
        with path.open("rb") as source:
            root = _parse_xml(source.read(_MAX_XML + 1))
        return [(e.tag.split("}")[-1], e.attrib, (e.text or "").strip())
                for e in root.iter()]
    except OSError as exc:
        raise ToolError("No pude leer el XML del producto.") from exc


def _file(ds, band):
    path = Path(ds.GetDescription())
    if path.suffix.lower() == ".vrt":
        # Las pilas de Owen tienen una fuente por banda. No elegir una escena de un mosaico.
        sources = list((band.GetMetadata("vrt_sources") or {}).values())
        if len(sources) == 1:
            src = _parse_xml(sources[0]).find("SourceFilename")
            if src is not None and src.text:
                path = path.parent / src.text if src.get("relativeToVRT") == "1" else Path(src.text)
    return path


def _landsat(path, scene, number, level):
    # Los coeficientes L1 incluidos en un MTL L2 no se aplican a SR.
    if level == "L2":
        return 0.0000275, -0.2, USGS
    fields = {}
    for ext in (".txt", ".TXT", ".xml", ".XML"):
        mtl = path.with_name(scene + "_MTL" + ext)
        if not mtl.is_file():
            continue
        if ext.lower() == ".xml":
            fields = {k: v for k, _, v in _xml(mtl)}
        else:
            fields = dict(re.findall(r'(?m)^\s*(\w+)\s*=\s*"?([^"\s]+)', mtl.read_text(errors="replace")))
        break
    try:
        sun = float(fields["SUN_ELEVATION"])
        if not 0 < sun <= 90:
            raise ValueError
        sin = math.sin(math.radians(sun))
        return (float(fields["REFLECTANCE_MULT_BAND_" + number]) / sin,
                float(fields["REFLECTANCE_ADD_BAND_" + number]) / sin, TOA)
    except (KeyError, ValueError) as exc:
        raise ToolError("Landsat L1 requiere el MTL de la escena con coeficientes y elevación solar.") from exc


def _sentinel(path, number):
    for root in (path.parent, *list(path.parents)[1:7]):
        for level in ("2A", "1C"):
            xml = root / ("MTD_MSIL" + level + ".xml")
            if not xml.is_file():
                continue
            entries = _xml(xml)
            data = {k: v for k, _, v in entries}
            tag, key = ("BOA_ADD_OFFSET", "BOA_QUANTIFICATION_VALUE") if level == "2A" else (
                "RADIO_ADD_OFFSET", "QUANTIFICATION_VALUE")
            offsets = {attr.get("band_id"): val for k, attr, val in entries if k == tag}
            try:
                q = float(data[key])
                if not q > 0:
                    raise ValueError
                need = offsets or float(data.get("PROCESSING_BASELINE", "0")) >= 4
                off = float(offsets[str(S2.index(number))]) if need else 0
            except (ValueError, KeyError) as exc:
                raise ToolError("Faltan la cuantificación o los desplazamientos de Sentinel-2.") from exc
            return 1 / q, off / q, "Sentinel-2 L" + level, ESA
        if root.name.endswith(".SAFE"):
            break
    raise ToolError("Conserva el XML MTD_MSIL2A o MTD_MSIL1C junto al producto Sentinel-2 o indica escala y offset en GDAL.")


def _qa(path, scene, sentinel, ds):
    from osgeo import gdal
    if not scene:
        return None
    if sentinel:
        dirs = [path.parent]
        if path.parent.name in ("R10m", "R20m", "R60m"):
            dirs += [path.parent.parent / "R20m", path.parent.parent / "R60m"]
        paths = (d / (scene + "_SCL" + res + ext) for d in dirs
                 for res in ("_20m", "_60m", "") for ext in (".jp2", ".tif", ".TIF"))
    else:
        paths = (path.with_name(scene + "_QA_PIXEL" + ext) for ext in (".TIF", ".tif", ".tiff"))
    candidate = next((p for p in paths if p.is_file()), None)
    if not candidate:
        return None
    qa = gdal.Open(str(candidate))
    if qa is None:
        raise ToolError("No pude abrir la máscara de calidad.")
    if not same_grid(qa, ds):
        from . import rkit
        if not sentinel or ds.GetGeoTransform()[2] or ds.GetGeoTransform()[4]:
            raise ToolError("La máscara no coincide con la malla de la imagen.")
        qa = rkit.warp_like(qa, ds, "near")
        if qa is None or not same_grid(qa, ds):
            raise ToolError("No pude alinear SCL.")
    return qa


def same_grid(a, b):
    from osgeo import osr
    return (a.RasterXSize == b.RasterXSize and a.RasterYSize == b.RasterYSize
            and all(abs(x - y) < 1e-8 for x, y in zip(a.GetGeoTransform(), b.GetGeoTransform()))
            and a.GetProjection() and b.GetProjection()
            and osr.SpatialReference(wkt=a.GetProjection()).IsSame(osr.SpatialReference(wkt=b.GetProjection())))


class Reader:
    def __init__(self, ds, n, role):
        from osgeo import gdal
        self.ds = ds
        self.band = b = ds.GetRasterBand(n)
        path = _file(ds, b)
        match = re.match(r"(.+?)_(SR_)?B(\d{1,2}A?)(?:_\d+m)?$", path.stem, re.I)
        scene, sr, number = match.groups() if match else (re.sub("_owen$", "", path.stem), None, str(n))
        number = number.upper().lstrip("0")
        ls = re.match(r"^L[COET]0([45789])_(L[12])", scene, re.I)
        self.s2 = bool(re.match(r"^(S2[ABC]_|T\d{2}[A-Z]{3}_)", scene, re.I))
        self.scene = scene if ls or self.s2 or sr else None
        level = ls[2].upper() if ls else ("L2" if sr else "")
        source = ""
        self.product = "sin identificar"
        if self.s2:
            self.product = "Sentinel-2"
        if ls or sr:
            self.product = "Landsat " + level + (" TOA" if level == "L1" else " SR")
            if level == "L2" and ls and not re.search(r"_02_(T1|T2|RT)$", scene, re.I):
                raise ToolError("Confirma que sea reflectancia Landsat Collection 2.")
            if match and ls:
                roles = ("blue green red nir swir1 thermal swir2" if int(ls[1]) < 8
                         else "coastal blue green red nir swir1 swir2")
                if dict(zip(roles.split(), range(1, 8))).get(role) != int(number):
                    raise ToolError("La banda B%s no corresponde a %s en esta escena." % (number, role))
        if self.s2 and match:
            if number not in dict(blue=["2"], green=["3"], red=["4"], nir=["8", "8A"],
                                  swir1=["11"], swir2=["12"]).get(role, []):
                raise ToolError("Banda Sentinel-2 incorrecta para %s." % role)
        scale, offset = b.GetScale(), b.GetOffset()
        floating = b.DataType in (gdal.GDT_Float32, gdal.GDT_Float64)
        self.fill = bool(self.scene and not floating)
        self.unknown_dn = self.assumed_reflectance = False
        if scale not in (None, 1) or offset not in (None, 0):
            self.scale, self.offset = (1 if scale is None else scale), offset or 0
            source = "escala GDAL"
        elif floating:
            self.assumed_reflectance = True
            self.scale, self.offset, source = 1, 0, "flotante sin recalibrar"
        elif level:
            self.scale, self.offset, source = _landsat(path, scene, number, level)
        elif self.s2:
            if not match:
                raise ToolError("Usa bandas Sentinel-2 originales o una pila con escala y desplazamiento GDAL.")
            self.scale, self.offset, self.product, source = _sentinel(path, number)
        else:
            self.unknown_dn = True
            self.scale, self.offset, source = 1, 0, "sin escala conocida; se usan valores originales"
        if not math.isfinite(self.scale) or self.scale <= 0 or not math.isfinite(self.offset):
            raise ToolError("Calibración inválida.")
        self.qa = _qa(path, self.scene, self.s2, ds)
        mask = ("SCL" if self.s2 else "QA_PIXEL") if self.qa else "sin máscara de nubes"
        self.note = "%s=%d · %s · ×%g %+g · %s · %s" % (role, n, self.product, self.scale, self.offset, source, mask)

    def read(self, win):
        import numpy as np
        b = self.band
        a = b.ReadAsArray(*win).astype("float64")
        if b.GetNoDataValue() is not None:
            a[a == b.GetNoDataValue()] = np.nan
        if b.GetMaskFlags() != 1:
            a[b.GetMaskBand().ReadAsArray(*win) == 0] = np.nan
        if self.fill:
            a[a == 0] = np.nan
        if self.qa:
            q = self.qa.GetRasterBand(1).ReadAsArray(*win)
            invalid = np.isin(q, [0, 1, 3, 8, 9, 10]) if self.s2 else (q & 31) != 0
            a[invalid] = np.nan
        # Aplica el mismo control de magnitud aunque se haya perdido el nombre de la escena.
        if (self.scene or self.assumed_reflectance) and self.scale == 1 and self.offset == 0 and np.any(np.abs(a) > 2):
            raise ToolError("La imagen parece contener DN flotantes. Especifica escala y offset en GDAL.")
        return a * self.scale + self.offset


def calculate(index, inputs):
    import numpy as np
    from . import rkit
    readers = {role: Reader(ds, n, role) for role, (ds, n) in inputs.items()}
    ref = next(iter(readers.values())).ds
    grid = ref.GetGeoTransform(can_return_null=True)
    if not ref.GetProjection() or not grid or not np.isfinite(grid).all() or grid[1]*grid[5] == grid[2]*grid[4]:
        raise ToolError("Falta el SRC o la georreferenciación de la imagen.")
    if any(not same_grid(ref, r.ds) for r in readers.values()):
        raise ToolError("Las bandas difieren en SRC, resolución o alineación. Alinéalas antes de calcular.")
    if len({r.scene for r in readers.values()}) > 1:
        raise ToolError("Las bandas no pertenecen a la misma escena.")
    notes = [r.note for r in readers.values()]
    if len({r.product for r in readers.values()}) > 1:
        raise ToolError("Las bandas no comparten el mismo producto.")
    if len({r.unknown_dn for r in readers.values()}) > 1:
        raise ToolError("Faltan factores de escala en algunas bandas.")
    if any(r.unknown_dn for r in readers.values()):
        notes.append("Resultado provisional. Verifica que las bandas tengan escala común y desplazamiento cero.")
    elif any(r.assumed_reflectance for r in readers.values()):
        notes.append("Resultado provisional. Confirma que las bandas flotantes sin escala ya contienen reflectancia.")
    result = np.empty((ref.RasterYSize, ref.RasterXSize), dtype="float32")
    extremes = 0
    for y in range(0, ref.RasterYSize, 256):
        win = (0, y, ref.RasterXSize, min(256, ref.RasterYSize - y))
        arrays = [r.read(win) for r in readers.values()]
        x, z = arrays[:2]
        if index in ("evi", "savi"):
            for reader, a in zip(readers.values(), arrays):
                unusual = np.count_nonzero(np.abs(a) > 2)
                if unusual and (reader.unknown_dn or reader.assumed_reflectance):
                    raise ToolError("EVI y SAVI requieren reflectancia. Falta una escala fiable.")
                extremes += unusual
        num, den = x - z, x + z
        if index == "savi":
            num, den = 1.5 * num, den + 0.5
        elif index == "evi":
            num, den = 2.5 * num, x + 6 * z - 7.5 * arrays[2] + 1
        elif index == "bsi":
            p, q = x + z, arrays[2] + arrays[3]
            num, den = p - q, p + q
        with np.errstate(invalid="ignore", divide="ignore", over="ignore"):
            a = np.divide(num, den, out=np.full_like(num, np.nan), where=np.abs(den) > 1e-12)
            result[y:y + win[-1]] = a
    result[~np.isfinite(result)] = np.nan
    if not np.any(np.isfinite(result)):
        raise ToolError("El índice salió vacío. Revisa máscaras, bandas y denominadores.")
    if extremes:
        notes.append("Hay %d valores de banda con reflectancia calibrada fuera de [-2, 2]. Revisa la calidad de esos píxeles." % extremes)
    if np.nanmin(result) < -1 or np.nanmax(result) > 1:
        notes.append("Hay valores fuera de [-1, 1]. Revisa reflectancias y denominadores. Se conservan sin recorte.")
    return result, notes


def record(path, index, notes):
    from osgeo import gdal
    ds = gdal.Open(path, gdal.GA_Update)
    ds.SetMetadataItem("OWEN_INDEX", index.upper())
    if index == "savi":
        ds.SetMetadataItem("OWEN_CONSTANTS", "L=0.5")
    elif index == "evi":
        ds.SetMetadataItem("OWEN_CONSTANTS", "G=2.5 C1=6 C2=7.5 L=1")
    ds.SetMetadataItem("OWEN_METHOD", " | ".join(notes))
    ds.FlushCache()


def aligned(data, ds, target):
    """Alinear el índice calculado, nunca interpolar DN ni la máscara de nubes."""
    import numpy as np
    from osgeo import gdal
    from . import rkit
    if target is None or same_grid(ds, target):
        return data
    if not target.GetProjection() or target.GetGeoTransform()[2] or target.GetGeoTransform()[4]:
        raise ToolError("La malla de destino debe tener SRC y estar orientada al norte.")
    tmp = gdal.GetDriverByName("MEM").Create("", ds.RasterXSize, ds.RasterYSize, 1, gdal.GDT_Float32)
    tmp.SetGeoTransform(ds.GetGeoTransform())
    tmp.SetProjection(ds.GetProjection())
    b = tmp.GetRasterBand(1)
    b.SetNoDataValue(-9999)
    b.WriteArray(np.where(np.isfinite(data), data, -9999))
    out = rkit.warp_like(tmp, target, "near")
    if not out or not same_grid(out, target):
        raise ToolError("No pude alinear el índice.")
    result = rkit.band(out, 1)
    if not np.isfinite(result).any():
        raise ToolError("Las capas no tienen píxeles útiles en común.")
    return result


def compatible(methods):
    if any(" TOA" in v or "Sentinel-2 L1C" in v for v in methods) and any(
            "L2 SR" in v or "Sentinel-2 L2A" in v for v in methods):
        raise ToolError("No mezcles reflectancia de superficie y de techo de la atmósfera.")
