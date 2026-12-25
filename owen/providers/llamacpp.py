"""Proveedor local integrado: arranca llama-server (llama.cpp) en 127.0.0.1 y le habla por HTTP.

El servidor se inicia la primera vez que se necesita (en el hilo del trabajador, no en la
interfaz) y se detiene al cerrar QGIS o al descargar el complemento.
"""

import json
import os
import re
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request

from ..core import child_process
from ..installer.system import cpu_threads
from .base import ModelProvider, ProviderError

_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _opener():
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))  # siempre local


def _fast_args():
    """Lectura de instrucciones más rápida: todos los hilos del procesador para leer el prompt (-tb), y
    reaprovechar trozos ya leídos aunque cambie lo de en medio (--cache-reuse). La caché de prompts en RAM
    se limita a 1 GB (por defecto llama-server permite 8 GB, demasiado en equipos de 8 GB de RAM)."""
    return ["-tb", str(max(cpu_threads(), os.cpu_count() or 1)), "--cache-reuse", "256", "--cache-ram", "1024"]


FAST_ARGS = _fast_args()


class LlamaServer:
    """Proceso llama-server compartido (uno por sesión de QGIS)."""

    def __init__(self):
        self._proc = None
        self._key = None
        self.port = None
        self._lock = threading.Lock()
        self.log_path = None
        self.cache_dir = None
        self.restored = None

    def running(self):
        return self._proc is not None and self._proc.poll() is None

    def ensure(self, server_path, model_path, ctx, log_dir, mmproj=None, hf=None, env=None, timeout=180,
               log_name="llama-server.log"):
        """Arranca (o reutiliza) llama-server. `mmproj`: proyector de imágenes (modelos de visión); `hf`:
        «usuario/repo:cuant» para que llama-server lo descargue de Hugging Face (con `env` LLAMA_CACHE)."""
        with self._lock:
            key = (server_path, model_path, ctx, mmproj, hf)
            if self.running() and self._key == key:
                return self.port
            self.stop()
            child_process.close_orphans(server_path)      # de sesiones de QGIS que se cerraron de golpe
            self.port = _free_port()
            os.makedirs(log_dir, exist_ok=True)
            self.log_path = os.path.join(log_dir, log_name)
            model_args = ["-hf", hf] if hf else ["-m", model_path]
            if mmproj and not hf:
                model_args += ["--mmproj", mmproj]
            args = [server_path] + model_args + ["--host", "127.0.0.1", "--port", str(self.port),
                                                 "-c", str(ctx), "-t", str(cpu_threads()), "--no-webui",
                                                 "--parallel", "1"]
            if not (mmproj or hf):
                args += ["--reasoning-budget", "0"] + FAST_ARGS
                self.cache_dir = os.path.join(log_dir, "kv")
                os.makedirs(self.cache_dir, exist_ok=True)
                args += ["--slot-save-path", self.cache_dir]
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            log = open(self.log_path, "w", encoding="utf-8", errors="replace")
            full_env = dict(os.environ)
            if os.name != "nt":
                # Linux y macOS: las bibliotecas del motor (.so/.dylib) vienen junto a llama-server.
                here = os.path.dirname(server_path)
                for var in ("LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH"):
                    full_env[var] = here + (os.pathsep + full_env[var] if full_env.get(var) else "")
            if env:
                full_env.update(env)
            try:
                self._proc = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT,
                                              cwd=os.path.dirname(server_path), creationflags=flags, env=full_env)
            except OSError as exc:
                log.close()
                raise ProviderError("No se pudo iniciar el motor local: %s" % exc)
            child_process.tie(self._proc)
            self._log = log
            self._key = key
            self._wait_ready(timeout)
            return self.port

    def _wait_ready(self, timeout=180):
        deadline = time.time() + timeout
        url = "http://127.0.0.1:%d/health" % self.port
        while time.time() < deadline:
            if self._proc.poll() is not None:
                raise ProviderError(self._exit_reason())
            try:
                with _opener().open(url, timeout=2) as resp:
                    if resp.status == 200:
                        return
            except (urllib.error.URLError, OSError):
                pass
            time.sleep(0.5)
        self.stop()
        raise ProviderError("El motor local tardó demasiado en cargar el modelo.")

    def _exit_reason(self):
        try:
            if getattr(self, "_log", None) is not None:
                self._log.flush()
            with open(self.log_path, encoding="utf-8", errors="replace") as fh:
                text = fh.read()[-20000:].lower()
        except OSError:
            text = ""
        net = ("proxy connection failed", "failed to download", "could not resolve", "connection refused",
               "httplib failed", "curl error", "ssl", "timed out", "network is unreachable")
        if any(k in text for k in net):
            return ("No se pudo descargar el modelo: no hay conexión a Internet o un proxy/firewall bloquea "
                    "huggingface.co. Revisa tu conexión e inténtalo de nuevo. Detalles en %s" % self.log_path)
        if "no space" in text or "disk full" in text:
            return "No hay espacio suficiente en disco para el modelo. Detalles en %s" % self.log_path
        if "out of memory" in text or "failed to allocate" in text or "bad_alloc" in text:
            return "No hay memoria suficiente para cargar el modelo. Cierra programas e inténtalo de nuevo."
        return ("El motor local se cerró al cargar el modelo (¿memoria insuficiente?). "
                "Detalles en %s" % self.log_path)

    def stop(self):
        if self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(5)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self._proc = None
        self._key = None
        if getattr(self, "_log", None) is not None:
            self._log.close()
            self._log = None


SERVER = LlamaServer()
VISION_SERVER = LlamaServer()   # modelo de visión (imágenes), aparte del de texto


class LlamaCppProvider(ModelProvider):
    name = "local"

    def __init__(self, installer, model_id, log_dir, temperature=0.1, max_tokens=700):
        self.installer = installer
        self.model_id = model_id
        self.log_dir = log_dir
        self.temperature = temperature
        self.max_tokens = max_tokens
        try:
            entry = installer.model(model_id)
            self.label = entry["name"]
            self.ctx = int(entry.get("ctx", 4096))
        except Exception:  # noqa: BLE001
            self.label, self.ctx = model_id, 4096

    def status(self):
        if not self.installer.runtime_installed():
            return False, "Falta instalar el motor local."
        try:
            if not self.installer.model_installed(self.model_id):
                return False, "Falta descargar el modelo."
        except Exception as exc:  # noqa: BLE001
            return False, str(exc)
        return True, "%s (local, sin Internet)" % self.label

    def chat(self, messages, schema=None):
        port = SERVER.ensure(self.installer.server_path(), self.installer.model_path(self.model_id),
                             self.ctx, self.log_dir)
        payload = {
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        if schema is not None:
            payload["response_format"] = {"type": "json_schema",
                                          "json_schema": {"name": "respuesta", "schema": schema}}
        req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port,
                                     data=json.dumps(payload).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        try:
            with _opener().open(req, timeout=600) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise ProviderError("El motor local respondió %s: %s"
                                % (exc.code, exc.read().decode("utf-8", "replace")[:300]))
        except (urllib.error.URLError, OSError) as exc:
            raise ProviderError("Se perdió la conexión con el motor local: %s" % exc)
        content = data["choices"][0]["message"].get("content") or ""
        return _THINK.sub("", content).strip()

    # ---------------------------------------------------------------- precalentado
    def _cache_name(self):
        base = os.path.basename(self.installer.model_path(self.model_id) or self.model_id)
        return re.sub(r"[^A-Za-z0-9_.-]", "_", base) + ".prefijo.bin"

    def _slot(self, port, action, name):
        req = urllib.request.Request("http://127.0.0.1:%d/slots/0?action=%s" % (port, action),
                                     data=json.dumps({"filename": name}).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        with _opener().open(req, timeout=120) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")

    def prewarm(self, messages):
        """Arranca el motor y deja leídas las instrucciones fijas de Owen antes de la primera pregunta.

        La primera vez las lee (≈1 min en CPU) y guarda el resultado en disco; en las siguientes sesiones de
        QGIS sólo lo recupera (unos segundos). Se llama en segundo plano: si falla, no pasa nada."""
        port = SERVER.ensure(self.installer.server_path(), self.installer.model_path(self.model_id),
                             self.ctx, self.log_dir)
        name = self._cache_name()
        path = os.path.join(SERVER.cache_dir or "", name)
        if SERVER.cache_dir and os.path.exists(path) and SERVER.restored != (port, name):
            SERVER.restored = (port, name)       # una sola vez por arranque del motor
            try:
                self._slot(port, "restore", name)
            except Exception:  # noqa: BLE001 - archivo viejo o de otra versión del motor: se rehace
                try:
                    os.remove(path)
                except OSError:
                    pass
        if not messages:            # sólo arrancar y recuperar lo guardado
            return 0
        payload = {"messages": messages, "max_tokens": 1, "temperature": 0.1,
                   "chat_template_kwargs": {"enable_thinking": False}}
        req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port,
                                     data=json.dumps(payload).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        with _opener().open(req, timeout=600) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        new = (data.get("timings") or {}).get("prompt_n", 0)
        if SERVER.cache_dir and (new > 64 or not os.path.exists(path)):
            try:
                self._slot(port, "save", name)
            except Exception:  # noqa: BLE001
                pass
        return new

    def shutdown(self):
        SERVER.stop()
