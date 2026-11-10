"""Preferencias del complemento (QgsSettings)."""

from qgis.core import QgsSettings

from ..providers.mock import MockProvider
from ..providers.ollama import DEFAULT_PROFILE, DEFAULT_URL, PROFILES, OllamaProvider

_PREFIX = "copiloto/"


def get(key, default=None):
    return QgsSettings().value(_PREFIX + key, default)


def set_(key, value):
    QgsSettings().setValue(_PREFIX + key, value)


def provider_name():
    return get("provider", "ollama")


def model_name():
    return get("model", "") or PROFILES[get("profile", DEFAULT_PROFILE) or DEFAULT_PROFILE]["model"]


def ollama_url():
    return get("ollama_url", DEFAULT_URL) or DEFAULT_URL


def first_run_done():
    return str(get("first_run_done", "false")).lower() == "true"


def make_provider():
    if provider_name() == "mock":
        return MockProvider()
    return OllamaProvider(model_name(), ollama_url())
