"""Escenas 3D sin ventana: terreno, edificios, página web, GLB y STL, y qué pasa donde QGIS no deja preparar su vista 3D."""
import json
import os
import struct
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import numpy as np
from osgeo import gdal, osr
from qgis.core import QgsApplication, QgsFeature, QgsGeometry, QgsProject, QgsRasterLayer, QgsRectangle, QgsVectorLayer
from owen.core import i18n, scene3d as S, settings
from owen.tools import scene3d_tools as T, scene_view
from owen.tools.qgis_tools import QgisTools
from owen.tools.registry import ToolError

i18n._STATE["lang"] = "es"
app = QgsApplication([], False)
app.initQgis()
gdal.UseExceptions()
ok = total = 0


def check(name, got, extra=""):
    global ok, total
    total += 1
    ok += bool(got)
    if not got:
        print("MAL", name, extra)


def fails(name, text, **args):
    tool = args.pop("tool", "export_3d")
    try:
        got = qt.registry.execute(tool, args)
        check(name, False, "no falló: %s" % (got,))
    except ToolError as exc:
        check(name, text in str(exc), str(exc))


with TemporaryDirectory() as folder:
    n, cell = 200, 25
    y, x = np.mgrid[0:n, 0:n]
    z = (900 + 400 * np.exp(-((x - 100) ** 2 + (y - 80) ** 2) / 1500)).astype("float32")
    z[:6, :6] = -9999                                    # un hueco en la esquina
    path = os.path.join(folder, "mde.tif")
    ds = gdal.GetDriverByName("GTiff").Create(path, n, n, 1, gdal.GDT_Float32)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(32614)
    ds.SetProjection(srs.ExportToWkt())
    ds.SetGeoTransform((500000, cell, 0, 2500000, 0, -cell))
    ds.GetRasterBand(1).SetNoDataValue(-9999)
    ds.GetRasterBand(1).WriteArray(z)
    ds = None
    project = QgsProject.instance()
    dem = QgsRasterLayer(path, "Sierra")                 # sin decir que es un MDE: se reconoce por sus datos
    project.setCrs(dem.crs())
    project.addMapLayer(dem)
    houses = QgsVectorLayer("Polygon?crs=EPSG:32614&field=pisos:integer", "Casas", "memory")
    feats = []
    for i in range(12):
        f = QgsFeature(houses.fields())
        f.setGeometry(QgsGeometry.fromRect(QgsRectangle(501000 + i * 200, 2497000, 501100 + i * 200, 2497100)))
        f.setAttributes([i + 1])
        feats.append(f)
    houses.dataProvider().addFeatures(feats)
    project.addMapLayer(houses)
    qt = QgisTools(None)
    opened = []
    with patch.object(settings, "download_dir", lambda *a, **k: folder), patch.object(T, "_open_page", opened.append):
        r = qt.registry.execute("export_3d", {"format": "todos", "area": "Sierra", "layer": "Casas", "size_mm": 200})
        files = {Path(p).suffix: Path(p) for p in r["files"]}
        check("tres archivos", set(files) == {".html", ".glb", ".stl"}, r["files"])
        check("lleva los edificios", r["buildings"] == 12, r)
        check("usa la capa como terreno", "Sierra" in r["message"], r["message"])
        # ---- STL: tamaño pedido y sólido cerrado
        raw = files[".stl"].read_bytes()
        count = struct.unpack("<I", raw[80:84])[0]
        check("STL completo", len(raw) == 84 + 50 * count, (len(raw), count))
        tri = np.frombuffer(raw[84:], dtype=np.dtype([("n", "<3f4"), ("v", "<9f4"), ("a", "<u2")]))["v"].reshape(-1, 3, 3)
        size = tri.reshape(-1, 3).max(0) - tri.reshape(-1, 3).min(0)
        check("mide 200 mm", abs(max(size[:2]) - 200) < .5, size)
        volume = np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum() / 6
        check("volumen positivo: las caras miran hacia afuera", volume > 0, volume)
        flux = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]).sum(0)
        check("sin huecos", np.abs(flux).max() < size[0] * size[1] * 1e-3, flux)
        # ---- GLB
        raw = files[".glb"].read_bytes()
        magic, version, length = struct.unpack("<4sII", raw[:12])
        jlen = struct.unpack("<I", raw[12:16])[0]
        doc = json.loads(raw[20:20 + jlen])
        check("GLB 2.0 completo", magic == b"glTF" and version == 2 and length == len(raw))
        blob = struct.unpack("<I", raw[20 + jlen:24 + jlen])[0]
        good = all(v.get("byteOffset", 0) + v["byteLength"] <= blob for v in doc["bufferViews"])
        width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
        bytes_ = {5121: 1, 5123: 2, 5125: 4, 5126: 4}
        good = good and all(a["count"] * width[a["type"]] * bytes_[a["componentType"]] + a.get("byteOffset", 0) <= doc["bufferViews"][a["bufferView"]]["byteLength"]
                            for a in doc["accessors"])
        check("GLB: cada dato cabe en su bloque", good)
        used = {k for m in doc["meshes"] for p in m["primitives"] for k in [p.get("indices"), *p["attributes"].values()] if k is not None}
        check("GLB: mallas con datos", used and max(used) < len(doc["accessors"]))
        page = files[".html"].read_text("utf-8")
        check("la página no pide nada de Internet", "https://" not in page.replace("https://www.w3.org", "") or "src=\"http" not in page)
        # ---- el terreno sin huecos
        filled = gdal.Open(str(next(Path(r["folder"]).glob("*_sin_huecos.tif")))).ReadAsArray()
        check("el hueco se rellena al nivel más bajo", filled.min() > 890, filled.min())
        # ---- seguimientos sin escena en pestaña
        r = qt.registry.execute("export_3d", {"format": "glb"})
        check("guardar lo mismo sin repetir la zona", r["buildings"] == 12 and len(r["files"]) == 1, r)
        r = qt.registry.execute("view_3d", {"area": "Sierra", "buildings": False})
        check("sin vista 3D se abre la página", bool(opened) and r["files"] and "navegador" in r["message"], r["message"])
        r = qt.registry.execute("view_3d", {"look_from": "norte", "exaggeration": 3})
        check("y los cambios se aplican a la misma zona", r["exaggeration"] == 3 and "Sierra" in r["message"], r["message"])
        check("se deshace", qt.registry.execute("undo_last_change", {})["message"] != "")
        # ---- errores claros
        fails("exageración", "de 1 a 10", exaggeration=50, area="Sierra")
        fails("lado", "desde dónde", look_from="allá", area="Sierra")
        fails("tamaño", "20 a 1000", format="stl", size_mm=5, area="Sierra")
        fails("ráster como edificios", "", layer="Sierra")
        fails("sin escena", "Primero abre", tool="relief_3d", kind="terrazas")
        check("sin escena no hay línea en el contexto", scene_view.context_line() == "")
        # ---- 3D de una capa
        if T._three_d():
            r = qt.registry.execute("style_3d", {"layer": "Casas", "height": "pisos", "color": "rojo"})
            check("levanta una capa", houses.renderer3D() is not None and "Todavía no hay" in r["message"], r)
            fails("forma que no aplica", "no aplica", tool="style_3d", layer="Casas", form="tubo")
        else:
            fails("versión anterior", "3.42", tool="style_3d", layer="Casas", height="pisos")
    project.clear()
print("RESULTADO %d/%d" % (ok, total))
