"""Traducción: que no falte ningún texto y que cada idioma conserve los datos (`{nombre}`, `%s`)."""

import ast
import json
import os
import re
import subprocess
import sys

import pytest

from owen.simbologia import i18n

ROOT = os.path.join(os.path.dirname(__file__), "..", "..", "owen", "simbologia")
PACKAGES = ("", "animacion", "simbologia_3d")
OTHERS = ("en", "pt", "fr")
#: Textos en español que no se muestran: marcas internas guardadas en los proyectos.
INTERNAL = {"/*sa:orden de clases*/"}


def package_of(path):
    first = os.path.relpath(path, ROOT).split(os.sep)[0]
    return first if first in PACKAGES else ""


def sources():
    for folder, _dirs, files in os.walk(ROOT):
        for name in sorted(files):
            if name.endswith(".py") and os.path.basename(folder) != "i18n":
                yield os.path.join(folder, name)


def parse(path):
    with open(path, encoding="utf-8") as file:
        return ast.parse(file.read())


def used_texts():
    """Textos dentro de ``tr("…")`` de cada paquete."""
    found = {package: set() for package in PACKAGES}
    for path in sources():
        for node in ast.walk(parse(path)):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr":
                assert isinstance(node.args[0], ast.Constant), f"{path}:{node.lineno}: tr() necesita un texto fijo, no una f-string"
                found[package_of(path)].add(node.args[0].value)
    return found


def catalog(package, language):
    with open(os.path.join(ROOT, package, "i18n", language + ".json"), encoding="utf-8") as file:
        return json.load(file)


@pytest.mark.parametrize("language", OTHERS)
@pytest.mark.parametrize("package", PACKAGES)
def test_catalog_is_complete(package, language):
    texts, used = catalog(package, language), used_texts()[package]
    assert sorted(used - set(texts)) == [], "sin traducir"
    assert sorted(set(texts) - used) == [], "ya no se usan"


@pytest.mark.parametrize("language", OTHERS)
@pytest.mark.parametrize("package", PACKAGES)
def test_placeholders_and_spaces_survive(package, language):
    def marks(text):
        return sorted(re.findall(r"\{[^{}]*\}|%[sdr]", text)), text[:1].isspace(), text[-1:].isspace(), text.count("\n")

    wrong = [source for source, text in catalog(package, language).items() if not text.strip() or marks(source)[:3] != marks(text)[:3]]
    assert wrong == []


def test_no_spanish_text_outside_tr():
    """Avisa si alguien agrega un texto con acentos o eñe y olvida ``tr()``."""
    loose = []
    for path in sources():
        tree = parse(path)
        skip = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
                skip.add(node.value)
            elif isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr":
                skip.update(node.args)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node not in skip and node.value not in INTERNAL:
                if re.search("[áéíóúñ¿¡«]", node.value):
                    loose.append(f"{os.path.relpath(path, ROOT)}:{node.lineno}: {node.value[:60]}")
    assert loose == []


def test_same_module_in_every_package():
    copies = set()
    for package in PACKAGES:
        with open(os.path.join(ROOT, package, "i18n", "__init__.py"), encoding="utf-8") as file:
            copies.add(file.read())
    assert len(copies) == 1


@pytest.mark.parametrize("locale, expected", [("es_MX", "es"), ("en_US", "en"), ("pt_BR", "pt"), ("pt-PT", "pt"), ("fr", "fr"), ("de_DE", "en")])
def test_language_from_locale(monkeypatch, locale, expected):
    monkeypatch.setenv(i18n.VARIABLE, locale)
    assert i18n.language() == expected


def test_unknown_text_stays_in_spanish():
    assert i18n.tr("Texto que no existe") == "Texto que no existe"


CHECK = """
import os, sys, tempfile
sys.path[:0] = [{root!r}, {tests!r}]
from qgis.core import QgsApplication, QgsProject
app = QgsApplication([], True)
app.initQgis()
from conftest import make_layer, make_raster, too_wide
from owen.simbologia.ui.dock import SymbologyDock
from owen.simbologia.ui.panel_unique import UniqueValuesPanel
layers = [make_layer(kind) for kind in ("Point", "LineString", "Polygon")] + [make_raster(os.path.join(tempfile.mkdtemp(), "a.tif"), 3)]
wide = set()
for layer in layers:
    QgsProject.instance().addMapLayer(layer)
    dock = SymbologyDock(None)
    dock.set_layer(layer)
    for index in range(dock.renderer_combo.count()):
        dock.renderer_combo.setCurrentIndex(index)
        wide.update((dock.renderer_combo.itemText(index), str(found)) for found in too_wide(dock))
    wide.update((key, tool.minimumSizeHint().width()) for key, tool in dock.tools.items() if tool.minimumSizeHint().width() > 360)
print(UniqueValuesPanel.title, sorted(wide, key=str))
sys.stdout.flush()
os._exit(1 if wide else 0)
"""


@pytest.mark.parametrize("language, title", [("en", "Unique values"), ("pt", "Valores únicos"), ("fr", "Valeurs uniques")])
def test_panel_opens_and_fits_in_every_language(language, title):
    """Todos los tipos y herramientas en otro idioma: abren, están traducidos y caben en el ancho del panel."""
    pytest.importorskip("qgis.core")
    tests = os.path.dirname(os.path.abspath(__file__))
    code = CHECK.format(root=os.path.dirname(os.path.dirname(tests)), tests=tests)
    env = dict(os.environ, SIMBOLOGIA_IDIOMA=language, PYTHONIOENCODING="utf-8")
    result = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-3000:]
    assert title in result.stdout
