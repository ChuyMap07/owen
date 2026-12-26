"""Imágenes en el chat: un modelo de visión local (Qwen2.5-VL 3B, con llama.cpp) mira la imagen pegada o
arrastrada y contesta. Se descarga una vez (~3 GB) de Hugging Face y funciona sin Internet.
"""

import base64
import glob
import json
import os
import urllib.request

VISION_REPO = "ggml-org/Qwen2.5-VL-3B-Instruct-GGUF:Q4_K_M"
APPROX_BYTES = 2.9e9
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif")
SYSTEM = ("Eres Owen, un asistente experto en SIG y QGIS. Contesta en español, claro y breve. Si la imagen es un mapa, "
          "una captura de QGIS, un error, una gráfica o una tabla, lee con cuidado el texto que aparece (títulos, "
          "leyenda, coordenadas, mensajes) y úsalo en tu respuesta. Si no se distingue algo, dilo; no inventes.")


def cache_dir():
    from . import settings
    path = os.path.join(settings.data_dir(), "vision")
    os.makedirs(path, exist_ok=True)
    return path


def local_files():
    """(modelo, mmproj) ya descargados, o (None, None)."""
    files = glob.glob(os.path.join(cache_dir(), "**", "*.gguf"), recursive=True)
    files = [f for f in files if os.path.getsize(f) > 10_000_000 and "qwen2.5-vl" in f.lower()]
    mmproj = next((f for f in files if "mmproj" in os.path.basename(f).lower()), None)
    model = next((f for f in files if "mmproj" not in os.path.basename(f).lower()), None)
    return (model, mmproj) if model and mmproj else (None, None)


def ready():
    return local_files()[0] is not None


def downloaded_bytes():
    total = 0
    for r, _d, fs in os.walk(cache_dir()):
        for f in fs:
            try:
                total += os.path.getsize(os.path.join(r, f))
            except OSError:
                pass
    return total


def _server(installer, log_dir, timeout=300):
    from ..providers.llamacpp import VISION_SERVER
    model, mmproj = local_files()
    if model:
        return VISION_SERVER.ensure(installer.server_path(), model, 8192, log_dir, mmproj=mmproj, timeout=timeout,
                                    log_name="vision-server.log")
    # primera vez: llama-server lo descarga de Hugging Face a la carpeta de Owen
    return VISION_SERVER.ensure(installer.server_path(), None, 8192, log_dir, hf=VISION_REPO,
                                env={"LLAMA_CACHE": cache_dir()}, timeout=4 * 3600, log_name="vision-server.log")


def prepare(installer, log_dir):
    """Descarga (si falta) y carga el modelo de visión."""
    return _server(installer, log_dir)


def stop():
    from ..providers.llamacpp import VISION_SERVER
    VISION_SERVER.stop()


def image_data_url(path, max_side=1280):
    """La imagen como data URL PNG, reducida a `max_side` px (menos tokens, más rápido)."""
    try:
        from qgis.PyQt.QtCore import QBuffer, QByteArray, QIODevice, Qt
        from qgis.PyQt.QtGui import QImage
        img = QImage(path)
        if not img.isNull():
            if max(img.width(), img.height()) > max_side:
                keep = getattr(Qt, "KeepAspectRatio", None) or Qt.AspectRatioMode.KeepAspectRatio
                smooth = getattr(Qt, "SmoothTransformation", None) or Qt.TransformationMode.SmoothTransformation
                img = img.scaled(max_side, max_side, keep, smooth)
            ba = QByteArray()
            buf = QBuffer(ba)
            mode = getattr(QIODevice, "WriteOnly", None) or QIODevice.OpenModeFlag.WriteOnly
            buf.open(mode)
            img.save(buf, "PNG")
            return "data:image/png;base64," + base64.b64encode(bytes(ba)).decode("ascii")
    except Exception:  # noqa: BLE001 - sin Qt: se manda tal cual
        pass
    ext = os.path.splitext(path)[1].lower().lstrip(".") or "png"
    with open(path, "rb") as fh:
        return "data:image/%s;base64,%s" % ("jpeg" if ext == "jpg" else ext, base64.b64encode(fh.read()).decode())


_ANSWER_IN = {"en": "English", "pt": "Portuguese (Português)", "fr": "French (Français)"}


def system_prompt(lang="es", name="Owen"):
    if lang in _ANSWER_IN:
        return ("You are %s, an assistant expert in GIS and QGIS. Answer in %s, clearly and briefly. If the image "
                "is a map, a QGIS screenshot, an error, a chart or a table, carefully read the text it shows (titles, "
                "legend, coordinates, messages) and use it in your answer. If something can't be made out, say so; "
                "don't make things up." % (name, _ANSWER_IN[lang]))
    return SYSTEM.replace("Eres Owen,", "Eres %s," % name, 1)


def ask(installer, log_dir, images, question, context="", lang="es", name="Owen"):
    """Pregunta al modelo de visión sobre `images` (rutas). Devuelve el texto de la respuesta."""
    port = _server(installer, log_dir)
    content = [{"type": "text", "text": (question or ("Describe this image." if lang in _ANSWER_IN else "Describe esta imagen.")) +
                ("\n\nContexto del proyecto de QGIS (por si ayuda):\n" + context[:1500] if context else "")}]
    for p in images[:4]:
        content.append({"type": "image_url", "image_url": {"url": image_data_url(p)}})
    payload = {"messages": [{"role": "system", "content": system_prompt(lang, name)}, {"role": "user", "content": content}],
               "temperature": 0.2, "max_tokens": 800}
    req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port,
                                 data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=900) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return (data["choices"][0]["message"].get("content") or "").strip()
