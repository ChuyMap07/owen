"""Proveedor local basado en Ollama (http://localhost:11434).

Usa sólo la biblioteca estándar para no tocar el Python de QGIS/OSGeo4W.
"""

import json
import urllib.error
import urllib.request

from .base import ModelProvider, ProviderError

DEFAULT_URL = "http://localhost:11434"
DOWNLOAD_PAGE = "https://ollama.com/download"

# Perfiles de modelo. Tamaños orientativos (descarga cuantizada); se deben medir en el equipo real.
PROFILES = {
    "ligero": {"model": "qwen3:4b", "size_gb": 2.6, "ram_gb": 8,
               "desc": "Rápido, para peticiones sencillas."},
    "equilibrado": {"model": "qwen3:8b", "size_gb": 5.2, "ram_gb": 16,
                    "desc": "Mejor planificación de varios pasos; más memoria y latencia."},
}
DEFAULT_PROFILE = "ligero"


def _opener():
    # Ignora proxies del sistema: el servidor es local.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


class OllamaProvider(ModelProvider):
    name = "ollama"
    label = "Ollama (local)"

    def __init__(self, model, base_url=DEFAULT_URL, timeout=300, num_ctx=8192, temperature=0.1):
        self.model = model
        self.base_url = (base_url or DEFAULT_URL).rstrip("/")
        self.timeout = timeout
        self.num_ctx = num_ctx
        self.temperature = temperature
        self._send_think = True

    # -- HTTP --------------------------------------------------------------
    def _request(self, path, payload=None, method=None, timeout=None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.base_url + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        return _opener().open(req, timeout=timeout or self.timeout)

    def _json(self, path, payload=None, method=None, timeout=None):
        try:
            with self._request(path, payload, method, timeout) as resp:
                return json.loads(resp.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            try:
                body = json.loads(body).get("error", body)
            except ValueError:
                pass
            raise ProviderError("Ollama respondió %s: %s" % (exc.code, body))
        except (urllib.error.URLError, OSError) as exc:
            raise ProviderError("No se pudo conectar con Ollama en %s (%s). "
                                "¿Está instalado y en ejecución?" % (self.base_url, exc))

    # -- API pública ---------------------------------------------------------
    def is_running(self):
        try:
            self._json("/api/version", timeout=3)
            return True
        except ProviderError:
            return False

    def version(self):
        return self._json("/api/version", timeout=3).get("version", "?")

    def installed_models(self):
        data = self._json("/api/tags", timeout=5)
        return [m.get("name", "") for m in data.get("models", [])]

    def has_model(self, model=None):
        model = model or self.model
        names = self.installed_models()
        if ":" not in model:
            model += ":latest"
        return model in names

    def status(self):
        if not self.is_running():
            return False, "Ollama no está en ejecución o no está instalado."
        try:
            if not self.has_model():
                return False, "Falta descargar el modelo '%s'." % self.model
        except ProviderError as exc:
            return False, str(exc)
        return True, "Modelo '%s' listo (local)." % self.model

    def chat(self, messages, schema=None):
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": self.temperature, "num_ctx": self.num_ctx},
        }
        if schema is not None:
            payload["format"] = schema
        if self._send_think:
            payload["think"] = False  # sin razonamiento largo: respuestas más rápidas
        try:
            data = self._json("/api/chat", payload)
        except ProviderError as exc:
            # Modelos o versiones sin soporte de "think": reintentar sin él.
            if self._send_think and "think" in str(exc).lower():
                self._send_think = False
                return self.chat(messages, schema)
            raise
        return (data.get("message") or {}).get("content", "")

    def pull(self, model=None, progress=None, should_cancel=None):
        """Descarga un modelo. progress(completado, total, estado). Reanuda si se interrumpió."""
        model = model or self.model
        try:
            resp = self._request("/api/pull", {"model": model, "stream": True}, timeout=60)
        except urllib.error.HTTPError as exc:
            raise ProviderError("Ollama respondió %s al descargar: %s"
                                % (exc.code, exc.read().decode("utf-8", "replace")))
        except (urllib.error.URLError, OSError) as exc:
            raise ProviderError("No se pudo conectar con Ollama: %s" % exc)
        with resp:
            for line in resp:
                if should_cancel and should_cancel():
                    raise ProviderError("Descarga cancelada. Se puede reanudar más tarde.")
                line = line.strip()
                if not line:
                    continue
                event = json.loads(line.decode("utf-8"))
                if "error" in event:
                    raise ProviderError("Error al descargar: %s" % event["error"])
                if progress:
                    progress(event.get("completed", 0), event.get("total", 0), event.get("status", ""))
                if event.get("status") == "success":
                    return True
        return False

    def delete(self, model=None):
        self._json("/api/delete", {"model": model or self.model}, method="DELETE")
