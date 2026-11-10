"""Preferencias, rutas de datos y construcción del proveedor."""

import os

from qgis.core import QgsApplication, QgsSettings

from ..installer.manager import Installer
from ..installer.system import recommend_model, total_ram_gb
from ..providers.hybrid import HybridProvider
from ..providers.llamacpp import LlamaCppProvider
from ..providers.ollama import DEFAULT_URL, OllamaProvider
from ..providers.rules import RulesProvider
from .feedback import FailureLog
from .memory import ExampleMemory

_PREFIX = "copiloto/"
PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MODE_LOCAL = "local"     # motor integrado llama.cpp (recomendado)
MODE_RULES = "rules"     # sólo reglas, 0 MB
MODE_OLLAMA = "ollama"   # avanzado: Ollama ya instalado por el usuario


def get(key, default=None):
    return QgsSettings().value(_PREFIX + key, default)


def set_(key, value):
    QgsSettings().setValue(_PREFIX + key, value)


def data_dir():
    return os.path.join(QgsApplication.qgisSettingsDirPath(), "copiloto")


def installer():
    return Installer(data_dir(), os.path.join(PLUGIN_DIR, "resources", "catalog.json"),
                     os.path.join(PLUGIN_DIR, "bundled"))


def memory():
    return ExampleMemory(os.path.join(data_dir(), "memoria.jsonl"))


def failures():
    return FailureLog(os.path.join(data_dir(), "fallos.jsonl"))


def selftest_path():
    return os.path.join(PLUGIN_DIR, "resources", "autoexamen.jsonl")


def mode():
    return get("mode", MODE_LOCAL) or MODE_LOCAL


def model_id(inst=None):
    inst = inst or installer()
    chosen = get("model_id", "")
    ids = [m["id"] for m in inst.models()]
    if chosen in ids:
        return chosen
    return recommend_model(inst.models(), total_ram_gb(), inst.default_model_id()) or inst.default_model_id()


def ollama_url():
    return get("ollama_url", DEFAULT_URL) or DEFAULT_URL


def ollama_model():
    return get("ollama_model", "qwen3:1.7b") or "qwen3:1.7b"


def learning_enabled():
    return str(get("learning", "true")).lower() == "true"


def code_enabled():
    return str(get("allow_code", "false")).lower() == "true"


def first_run_done():
    return str(get("first_run_done", "false")).lower() == "true"


def make_provider():
    rules = RulesProvider()
    m = mode()
    if m == MODE_RULES:
        return HybridProvider(rules, None)
    if m == MODE_OLLAMA:
        return HybridProvider(rules, OllamaProvider(ollama_model(), ollama_url()))
    inst = installer()
    return HybridProvider(rules, LlamaCppProvider(inst, model_id(inst), os.path.join(data_dir(), "logs")))
