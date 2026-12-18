"""Configuración de servicios públicos. Solo se sustituyen rutas y capas conocidas."""
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
import time
from urllib.parse import urlsplit
import urllib.request

URL = "https://raw.githubusercontent.com/ChuyMap07/owen-modelos/main/fuentes.json"
FILE = Path(__file__).resolve().parents[1] / "resources" / "fuentes.json"
LIMIT = 256 * 1024
DAY = 86400


def _url(value, origin):
    u = urlsplit(value)
    if (u.scheme != "https" or u.netloc != urlsplit(origin).netloc or not u.netloc
            or u.query or u.fragment or len(value) > 1024 or "\\" in value or ".." in value):
        raise ValueError("Dirección de servicio inválida")


def _apply(data, base):
    if data["version"] != 1 or set(data["countries"]) != set(base):
        raise ValueError("Versión o países no compatibles")
    result = {}
    for key, original in base.items():
        new = data["countries"][key]
        country = dict(original)
        if set(new["themes"]) != set(original["themes"]):
            raise ValueError("Lista de temas incompleta")
        origin = original["server"]
        _url(new["server"], origin)
        country["server"] = new["server"]
        country["themes"] = {}
        for name, entries in new["themes"].items():
            if not isinstance(entries, list) or not 1 <= len(entries) <= 32:
                raise ValueError("Lista de capas inválida")
            layers = []
            for kind, target in entries:
                if kind != original["themes"][name][0][0]:
                    raise ValueError("Tipo de fuente incompatible")
                if kind == "wfs":
                    if not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,180}", target):
                        raise ValueError("Nombre WFS inválido")
                else:
                    _url(target, origin)
                layers.append((kind, target))
            country["themes"][name] = layers
        index = dict(original["index"])
        other = new["index"]
        if index["kind"] != other["kind"]:
            raise ValueError("Tipo de índice incompatible")
        if index["kind"] != "grid":
            if index["kind"] == "wfs":
                _url(other["url"], origin)
                index["url"] = other["url"]
            layers = []
            if len(other["layers"]) != len(index["layers"]):
                raise ValueError("Faltan capas del índice")
            for (target, scale), (_, old_scale) in zip(other["layers"], index["layers"]):
                if scale != old_scale:
                    raise ValueError("Escala incompatible")
                if index["kind"] == "arcgis":
                    _url(target, origin)
                elif not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,180}", target):
                    raise ValueError("Capa del índice inválida")
                layers.append((target, scale))
            index["layers"] = layers
        country["index"] = index
        result[key] = country
    return result


def bundled():
    data = json.loads(FILE.read_text(encoding="utf-8"))
    return _apply(data, data["countries"])


def _download():
    with urllib.request.urlopen(URL, timeout=10) as response:  # nosec B310 - URL constante
        return response.read(LIMIT + 1)


def _validated(raw, base):
    if len(raw) > LIMIT:
        raise ValueError("Catálogo excesivo")
    return _apply(json.loads(raw.decode("utf-8")), base)


def load(folder, refresh=False, fetch=_download):
    """Reutiliza la última copia válida incluso si la comprobación diaria falla."""
    cache = Path(folder) / "fuentes.json"
    stamp = cache.with_suffix(".check")
    base = result = bundled()
    errors = (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError)
    try:
        with cache.open("rb") as stream:
            result = _validated(stream.read(LIMIT + 1), base)
    except errors:
        pass
    if not refresh:
        return result
    tmp = None
    try:
        if stamp.exists() and 0 <= time.time() - stamp.stat().st_mtime < DAY:
            return result
        cache.parent.mkdir(parents=True, exist_ok=True)
        stamp.touch()
        raw = fetch()
        updated = _validated(raw, base)
        with NamedTemporaryFile(dir=str(cache.parent), delete=False) as temp:
            tmp = Path(temp.name)
            temp.write(raw)
        os.replace(str(tmp), str(cache))
        tmp = None
        return updated
    except errors:
        return result
    finally:
        if tmp is not None:
            try:
                tmp.unlink()
            except OSError:
                pass
