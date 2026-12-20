"""Exportación por cable en un proceso independiente. El conversor usa QgsProject.instance()."""
import os
from pathlib import Path
import subprocess  # nosec B404 - intérprete local de QGIS y programa fijo
import sys
from tempfile import TemporaryDirectory


def package(source, project_id):
    """Empaqueta sólo el proyecto que acaba de crear Owen. Conservar siempre el original."""
    from qgis.core import QgsApplication
    import qgis
    from ..core.pyexe import qgis_python
    from .source_tools import _in_thread

    plugin = sys.modules.get("qfieldsync")
    if not plugin or not getattr(plugin, "__file__", None):
        return None, ""
    note = "QFieldSync no pudo validar la exportación. Usa la carpeta portátil original."
    wheels = list(Path(plugin.__file__).parent.glob("libqfieldsync*.whl"))
    if len(wheels) != 1:
        return None, note
    destination = source.with_name(source.name+"_QFieldSync")
    if destination.exists():
        return None, note

    def run():
        exe = qgis_python()
        if not exe:
            return False
        # No se carga el perfil del usuario ni los demás complementos.
        with TemporaryDirectory(prefix="owen-qfield-") as profile:
            args = [exe, "-I", str(Path(__file__).resolve()), str(Path(qgis.__file__).resolve().parents[1]),
                    QgsApplication.prefixPath(), str(wheels[0].resolve()), str(source), str(destination), profile]
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QGIS_CUSTOM_CONFIG_PATH=profile)
            result = subprocess.run(args, env=env, cwd=profile, timeout=150,  # nosec B603
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return result.returncode == 0

    try:
        if _in_thread(run) and (destination/"campo.json").is_file():
            import json
            data = json.loads((destination/"campo.json").read_text(encoding="utf8"))
            if data.get("id") == project_id:
                return destination, "QFieldSync preparó una copia independiente por cable."
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None, note


def convert(python_dir, prefix, wheel, origin, output, profile):
    """El proyecto activo en este intérprete secundario sólo contiene archivos del paquete."""
    import shutil
    sys.path[:0] = [python_dir, wheel]
    from qgis.core import QgsApplication, QgsProject
    QgsApplication.setPrefixPath(prefix, True)
    app = QgsApplication([], False, profile)
    app.initQgis()
    try:
        from libqfieldsync.layer import LayerSource, SyncAction
        from libqfieldsync.offline_converter import OfflineConverter, ExportType
        from libqfieldsync.offliners import QgisCoreOffliner
        from libqfieldsync.project import ProjectConfig
        origin = Path(origin).resolve()
        output = Path(output).resolve()
        project = QgsProject.instance()
        if not project.read(str(origin/"campo.qgz")):
            raise ValueError("No se pudo leer el proyecto portátil.")
        count = len(project.mapLayers())
        for layer in project.mapLayers().values():
            path = Path(layer.source().split("|")[0]).resolve()
            if not layer.isValid() or path.parent != origin or LayerSource(layer).action != SyncAction.COPY:
                raise ValueError("Se esperaba una capa local para copiar.")
        output.mkdir()
        target = output/"campo.qgz"
        converter = OfflineConverter(project, str(target), "", project.crs(), ["DCIM"], QgisCoreOffliner(),
                                     ExportType.Cable, create_basemap=False)
        converter.convert(reload_original_project=False)
        # El paquete es independiente. No conservar la ruta privada del equipo en el proyecto.
        ProjectConfig(project).original_project_path = ""
        if not project.write(str(target)):
            raise ValueError("No se pudo guardar el proyecto de salida.")
        project.clear()
        if not project.read(str(target)) or count != len(project.mapLayers()) or not (output/"captura.gpkg").is_file():
            raise ValueError("Paquete incompleto.")
        for layer in project.mapLayers().values():
            path = Path(layer.source().split("|")[0]).resolve()
            if not layer.isValid() or path.parent != output:
                raise ValueError("Quedó una dependencia de la carpeta original.")
        (output/"DCIM").mkdir(exist_ok=True)
        for name in ("base.png", "fuentes.txt", "campo.json"):
            if (origin/name).is_file():
                shutil.copyfile(origin/name, output/name)
    finally:
        QgsProject.instance().clear()
        app.exitQgis()


if __name__ == "__main__":
    convert(*sys.argv[1:])
