"""ArcGIS Pro como lector de último recurso (2.57.0): si está instalado en el equipo, su Python convierte lo que QGIS no puede
leer (DWG y DGN de cualquier versión, geodatabases móviles y personales). Puro, sin QGIS."""

import json
import os
import subprocess  # nosec B404 - sólo el Python de ArcGIS Pro que ya está instalado
import tempfile

SCRIPT = r'''
import json, os, sys
import arcpy
arcpy.env.overwriteOutput = True
job = json.load(open(sys.argv[1], encoding="utf-8"))
folder, name = os.path.split(job["out"])
if not arcpy.Exists(job["out"]):
    arcpy.management.CreateFileGDB(folder, name)
if job["do"] == "cad":
    arcpy.conversion.CADToGeodatabase([job["path"]], job["out"], job["dataset"], 1000)
else:
    arcpy.env.workspace = job["path"]
    for fc in (arcpy.ListFeatureClasses() or []) + [f for d in (arcpy.ListDatasets("", "Feature") or [])
                                                    for f in (arcpy.ListFeatureClasses(feature_dataset=d) or [])]:
        arcpy.conversion.ExportFeatures(fc, os.path.join(job["out"], fc.split(".")[-1]))
    for table in arcpy.ListTables() or []:
        arcpy.conversion.ExportTable(table, os.path.join(job["out"], table.split(".")[-1]))
print("OWEN_LISTO")
'''


class BridgeError(Exception):
    pass


def python():
    """propy.bat de ArcGIS Pro, o None."""
    for var, sub in (("ProgramFiles", ("ArcGIS", "Pro")), ("LOCALAPPDATA", ("Programs", "ArcGIS", "Pro"))):
        root = os.environ.get(var)
        if root:
            exe = os.path.join(root, *sub, "bin", "Python", "Scripts", "propy.bat")
            if os.path.isfile(exe):
                return exe
    return None


def available():
    return python() is not None


def _run(job, timeout=900):
    exe = python()
    if not exe:
        raise BridgeError("ArcGIS Pro no está instalado en este equipo.")
    # El Python de ArcGIS no debe heredar las rutas de QGIS (cargaría su GDAL y su Qt).
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(("PYTHON", "GDAL", "PROJ", "QT", "QGIS", "OSGEO", "GEOTIFF", "O4W"))}
    system = os.environ.get("SystemRoot", r"C:\Windows")
    env["PATH"] = os.pathsep.join([os.path.join(system, "System32"), system])
    with tempfile.TemporaryDirectory() as tmp:
        script, data = os.path.join(tmp, "puente.py"), os.path.join(tmp, "trabajo.json")
        with open(script, "w", encoding="utf-8") as fh:
            fh.write(SCRIPT)
        with open(data, "w", encoding="utf-8") as fh:
            json.dump(job, fh)
        try:
            r = subprocess.run([exe, script, data], capture_output=True, timeout=timeout, env=env, cwd=tmp,  # nosec B603
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError) as exc:
            raise BridgeError("ArcGIS Pro no respondió (%s)." % exc)
        out = (r.stdout or b"").decode("utf-8", "replace")
        if "OWEN_LISTO" not in out:
            err = ((r.stderr or b"").decode("utf-8", "replace").strip().splitlines() or ["sin detalle"])[-1]
            raise BridgeError("ArcGIS Pro no pudo convertirlo: %s" % err[:200])
    return job["out"]


def _target(path, folder):
    os.makedirs(folder, exist_ok=True)
    stem, i = "".join(c if c.isalnum() else "_" for c in os.path.splitext(os.path.basename(path))[0]), 1
    out = os.path.join(folder, stem + ".gdb")
    while os.path.exists(out):
        i += 1
        out = os.path.join(folder, "%s_%d.gdb" % (stem, i))
    return out, ("p_" + stem)[:60]


def cad_to_gdb(path, folder):
    out, dataset = _target(path, folder)
    return _run({"do": "cad", "path": path, "out": out, "dataset": dataset})


def workspace_to_gdb(path, folder):
    out, _dataset = _target(path, folder)
    return _run({"do": "workspace", "path": path, "out": out})
