"""Instalación integrada del motor (llama.cpp) y de los modelos, sin Ollama ni claves.

- Descargas reanudables (archivo .part + cabecera Range).
- Verificación SHA-256: del motor con el «digest» que publica GitHub y del modelo con el
  hash LFS que publica Hugging Face.
- Si la carpeta del complemento trae ``bundled/runtime`` o ``bundled/models`` (paquete
  sin conexión), se usan directamente y no se descarga nada.
- El catálogo de modelos (catalog.json) puede actualizarse sin actualizar el complemento.

Sólo biblioteca estándar; no toca el Python de QGIS.
"""

import hashlib
import json
import os
import re
import shutil
import stat
import tarfile
import urllib.request
import zipfile

from ..core import persona
from .system import platform_key

USER_AGENT = "Owen-QGIS-plugin"
GITHUB_RELEASE = "https://api.github.com/repos/{repo}/releases/tags/{tag}"
HF_TREE = "https://huggingface.co/api/models/{repo}/tree/main"
HF_FILE = "https://huggingface.co/{repo}/resolve/main/{file}"
CATALOG_URL = "https://raw.githubusercontent.com/ChuyMap07/owen-modelos/main/catalog.json"  # repositorio público
SERVER_NAMES = ("llama-server.exe", "llama-server")
CHUNK = 1024 * 256


class InstallError(Exception):
    pass


class Cancelled(InstallError):
    pass


def _https(url):
    """Solo se descarga por https (nunca file:// ni http sin cifrar)."""
    if not str(url).lower().startswith("https://"):
        raise InstallError("Dirección de descarga no permitida: %s" % url)
    return url


def _get_json(url, timeout=30):
    _https(url)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310 - solo URLs https fijas o validadas
            return json.loads(resp.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise InstallError("No se pudo consultar %s: %s" % (url.split("/")[2], exc))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def download(url, dest, progress=None, should_cancel=None, sha256=None, label=""):
    """Descarga reanudable con verificación opcional de SHA-256."""
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    part = dest + ".part"
    have = os.path.getsize(part) if os.path.exists(part) else 0
    headers = {"User-Agent": USER_AGENT}
    if have and url.startswith("http"):
        headers["Range"] = "bytes=%d-" % have
    req = urllib.request.Request(_https(url), headers=headers)
    try:
        resp = urllib.request.urlopen(req, timeout=60)  # nosec B310 - solo URLs https fijas o validadas
    except Exception as exc:  # noqa: BLE001
        raise InstallError("No se pudo descargar %s: %s" % (label or url, exc))
    with resp:
        status = getattr(resp, "status", 200)
        if have and status != 206:
            have = 0  # el servidor no admite reanudar: empezar de cero
        length = resp.headers.get("Content-Length")
        total = have + int(length) if length and length.isdigit() else 0
        done = have
        with open(part, "ab" if have else "wb") as out:
            while True:
                if should_cancel and should_cancel():
                    raise Cancelled("Descarga cancelada; se reanudará la próxima vez.")
                block = resp.read(CHUNK)
                if not block:
                    break
                out.write(block)
                done += len(block)
                if progress:
                    progress(label, done, total)
    if total and done < total:
        raise InstallError("Descarga incompleta de %s (%d de %d bytes). Vuelve a intentarlo para reanudar."
                           % (label, done, total))
    if sha256:
        if progress:
            progress("Verificando %s…" % label, 0, 0)
        actual = sha256_file(part)
        if actual.lower() != sha256.lower():
            os.remove(part)
            raise InstallError("La verificación de integridad de %s falló (hash distinto). "
                               "Se borró el archivo; vuelve a intentarlo." % label)
    os.replace(part, dest)
    return dest


def _find_server(root):
    if not root or not os.path.isdir(root):
        return None
    for base, _dirs, files in os.walk(root):
        for name in SERVER_NAMES:
            if name in files:
                return os.path.join(base, name)
    return None


def _inside(root, path):
    root = os.path.realpath(root)
    path = os.path.realpath(path)
    return path == root or path.startswith(root + os.sep)


def _extract(archive, target):
    """Descomprime el motor archivo por archivo, sin permitir rutas que salgan de la carpeta (../, absolutas)
    ni enlaces que apunten fuera."""
    if os.path.isdir(target):
        shutil.rmtree(target)
    os.makedirs(target)
    if archive.endswith(".zip"):
        with zipfile.ZipFile(archive) as zf:
            for info in zf.infolist():
                dest = os.path.join(target, info.filename)
                if not _inside(target, dest):
                    raise InstallError("Archivo del motor con rutas no válidas.")
                if info.is_dir():
                    os.makedirs(dest, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with zf.open(info) as src, open(dest, "wb") as out:
                    shutil.copyfileobj(src, out)
                mode = (info.external_attr >> 16) & 0o777
                if mode and os.name != "nt":
                    os.chmod(dest, mode)
    else:
        links = []
        with tarfile.open(archive) as tf:
            for member in tf.getmembers():
                dest = os.path.join(target, member.name)
                if not _inside(target, dest):
                    raise InstallError("Archivo del motor con rutas no válidas.")
                if member.isdir():
                    os.makedirs(dest, exist_ok=True)
                elif member.isfile():
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    src = tf.extractfile(member)
                    with src, open(dest, "wb") as out:
                        shutil.copyfileobj(src, out)
                    os.chmod(dest, member.mode & 0o755 or 0o644)
                elif member.issym() or member.islnk():
                    links.append(member)        # bibliotecas .so/.dylib con versiones (libx.so -> libx.so.0)
        for member in links:
            dest = os.path.join(target, member.name)
            base = os.path.dirname(dest) if member.issym() else target
            link_target = os.path.join(base, member.linkname)
            if not _inside(target, link_target):
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if os.path.lexists(dest):
                os.remove(dest)
            if member.issym():
                os.symlink(member.linkname, dest)
            elif os.path.exists(link_target):
                shutil.copy2(link_target, dest)
    server = _find_server(target)
    if server is None:
        raise InstallError("El paquete del motor no contiene llama-server.")
    if not server.endswith(".exe"):
        os.chmod(server, os.stat(server).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return server


class Installer:
    def __init__(self, data_dir, bundled_catalog, bundled_dir=None, models_dir=None):
        self.data_dir = data_dir
        # Los modelos (1 GB cada uno) pueden vivir en otra carpeta (p. ej. en D: junto a las descargas) para no
        # llenar el disco del sistema; la carpeta de siempre (<perfil>/owen/models) se sigue leyendo.
        self.legacy_models_dir = os.path.join(data_dir, "models")
        self.models_dir = models_dir or self.legacy_models_dir
        self.bundled_catalog = bundled_catalog
        self.bundled_dir = bundled_dir
        self._catalog = None

    # ------------------------------------------------------------ catálogo
    @property
    def user_catalog(self):
        return os.path.join(self.data_dir, "catalog.json")

    def catalog(self):
        if self._catalog is None:
            with open(self.bundled_catalog, encoding="utf-8") as fh:
                cat = json.load(fh)
            if os.path.exists(self.user_catalog):
                try:
                    with open(self.user_catalog, encoding="utf-8") as fh:
                        user = json.load(fh)
                    if user.get("catalog_version", 0) >= cat.get("catalog_version", 0):
                        cat = user
                except (OSError, ValueError):
                    pass
            self._catalog = cat
        return self._catalog

    def models(self):
        return self.catalog().get("models", []) + self.local_models()

    # -------------------------------------------- modelos propios (archivo)
    @property
    def _local_file(self):
        return os.path.join(self.data_dir, "local_models.json")

    def local_models(self):
        """Modelos .gguf elegidos con «Desde archivo…»: se usan desde su carpeta, sin copiarlos."""
        try:
            with open(self._local_file, encoding="utf-8") as fh:
                items = json.load(fh)
        except (OSError, ValueError):
            return []
        return [m for m in items if isinstance(m, dict) and m.get("id") and m.get("path")]

    def _save_local(self, items):
        os.makedirs(self.data_dir, exist_ok=True)
        with open(self._local_file, "w", encoding="utf-8") as fh:
            json.dump(items, fh, ensure_ascii=False, indent=2)

    def add_local_model(self, path):
        """Registra un .gguf de la computadora como modelo propio (sin copiarlo). Devuelve su id."""
        path = os.path.abspath(path)
        if not os.path.isfile(path) or not path.lower().endswith(".gguf"):
            raise InstallError("Elige un archivo .gguf que exista.")
        base = os.path.splitext(os.path.basename(path))[0]
        slug = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-") or "modelo"
        items = [m for m in self.local_models() if os.path.abspath(m["path"]) != path]
        ids = {m["id"] for m in self.catalog().get("models", [])} | {m["id"] for m in items}
        model_id, n = "archivo-" + slug, 2
        while model_id in ids:
            model_id, n = "archivo-%s-%d" % (slug, n), n + 1
        size = os.path.getsize(path) / 1e9
        items.append({"id": model_id, "name": "Mi modelo: %s" % base, "path": path,
                      "file": os.path.basename(path), "size_gb": round(size, 2),
                      "ram_gb": 6 if size < 2 else 8, "ctx": 8192, "license": "según el modelo base",
                      "desc": "Modelo .gguf de tu computadora, usado desde %s (no se copia: no lo muevas ni lo "
                              "borres)." % os.path.dirname(path), "local": True})
        self._save_local(items)
        self._catalog = None
        return model_id

    def remove_local_model(self, model_id):
        """Quita un modelo propio de la lista (el archivo .gguf no se borra)."""
        self._save_local([m for m in self.local_models() if m["id"] != model_id])

    def model(self, model_id):
        for m in self.models():
            if m["id"] == model_id:
                return m
        raise InstallError("Modelo desconocido: %s" % model_id)

    def default_model_id(self):
        return self.catalog().get("default_model") or self.models()[0]["id"]

    # ------------------------------------------- modelo oficial (entrenado)
    def official_ids(self):
        """{asistente: id de su modelo publicado}: siempre Owen y, cuando exista, María (core/persona.py)."""
        return dict(persona.offered(self.catalog()), owen=self.default_model_id())

    def official_id(self, who="owen"):
        """El modelo entrenado que se publica en el catálogo («default_model» es el de Owen)."""
        ids = self.official_ids()
        return ids.get(who) or ids["owen"]

    def assistant_of(self, model_id):
        return persona.owner(self.catalog(), self.model(model_id).get("file") or "")

    def has_assistant(self, who):
        """¿Está instalada alguna versión del modelo de este asistente? (aunque ya haya una más nueva)"""
        return self.model_installed(self.official_id(who)) or bool(
            [p for p in self.installed_others(self.official_id(who)) if p.endswith(".gguf")])

    def installed_others(self, keep_id=None):
        """Otros archivos de modelo del mismo asistente que `keep_id` en la carpeta de Owen (sus versiones anteriores).
        El modelo de otro asistente nunca cuenta: actualizar a Owen no debe borrar el de María, ni al revés."""
        keep_id = keep_id or self.official_id()
        who = self.assistant_of(keep_id)
        keep_path = os.path.normcase(os.path.abspath(self.model_path(keep_id)))
        out = []
        for folder in self._model_folders():
            try:
                names = os.listdir(folder)
            except OSError:
                continue
            for n in names:
                path = os.path.join(folder, n)
                norm = os.path.normcase(os.path.abspath(path))
                if (n.endswith(".gguf") or n.endswith(".gguf.part")) and norm not in (keep_path, keep_path + ".part") \
                        and persona.owner(self.catalog(), n) == who:
                    out.append(path)
        return out

    def _model_folders(self):
        return list(dict.fromkeys([self.models_dir, self.legacy_models_dir]))

    def move_models(self, progress=None):
        """Pasa los modelos de la carpeta de siempre a `models_dir` (otra unidad) sin cortar el que está en uso:
        primero copia a «.moving» y lo renombra; la copia vieja se borra cuando ya no está abierta (Windows no deja
        borrar un archivo que el motor tiene abierto: entonces se reintenta la próxima vez que abra QGIS).
        Devuelve (movidos, liberados_bytes)."""
        if os.path.normcase(os.path.abspath(self.models_dir)) == os.path.normcase(os.path.abspath(self.legacy_models_dir)):
            return [], 0
        try:
            names = [n for n in os.listdir(self.legacy_models_dir) if n.endswith(".gguf")]
        except OSError:
            return [], 0
        moved, freed = [], 0
        for n in names:
            src, dst = os.path.join(self.legacy_models_dir, n), os.path.join(self.models_dir, n)
            size = os.path.getsize(src)
            if not (os.path.exists(dst) and os.path.getsize(dst) == size):
                os.makedirs(self.models_dir, exist_ok=True)
                if shutil.disk_usage(self.models_dir).free < size + 200 * 1024 * 1024:
                    continue
                if progress:
                    progress(n)
                shutil.copyfile(src, dst + ".moving")
                if os.path.getsize(dst + ".moving") != size:
                    os.remove(dst + ".moving")
                    continue
                os.replace(dst + ".moving", dst)
                moved.append(n)
            try:
                os.remove(src)
                freed += size
            except OSError:
                pass                       # abierto por el motor: se borra al volver a abrir QGIS
        return moved, freed

    def update_pending(self, who="owen"):
        """True si hay un modelo oficial nuevo sin instalar y el usuario ya tenía otro (una versión anterior)."""
        return not self.model_installed(self.official_id(who)) and self.has_assistant(who)

    def remove_others(self, keep_id=None):
        """Borra los modelos anteriores (sólo los de la carpeta de Owen) y olvida los «Desde archivo…»."""
        removed = []
        for path in self.installed_others(keep_id):
            try:
                os.remove(path)
                removed.append(os.path.basename(path))
            except OSError:
                pass
        if self.local_models():
            self._save_local([])
            self._catalog = None
        return removed

    def update_catalog(self, url=CATALOG_URL):
        """Descarga el catálogo publicado. Devuelve True si había uno más nuevo."""
        remote = _get_json(url)
        if not isinstance(remote.get("models"), list) or "runtime" not in remote:
            raise InstallError("El catálogo descargado no es válido.")
        if remote.get("catalog_version", 0) <= self.catalog().get("catalog_version", 0):
            return False
        os.makedirs(self.data_dir, exist_ok=True)
        with open(self.user_catalog, "w", encoding="utf-8") as fh:
            json.dump(remote, fh, ensure_ascii=False, indent=2)
        self._catalog = None
        return True

    # --------------------------------------------------------------- motor
    def _runtime_dir(self):
        return os.path.join(self.data_dir, "runtime", self.catalog()["runtime"]["tag"])

    def server_path(self):
        bundled = os.path.join(self.bundled_dir, "runtime") if self.bundled_dir else None
        return _find_server(bundled) or _find_server(self._runtime_dir())

    def runtime_installed(self):
        return self.server_path() is not None

    def pick_asset(self, assets, key=None):
        pattern = self.catalog()["runtime"]["assets"].get(key or platform_key())
        if not pattern:
            raise InstallError("No hay motor precompilado para este sistema (%s)." % (key or platform_key()))
        rx = re.compile(pattern)
        for asset in assets:
            if rx.search(asset["name"]):
                return asset
        raise InstallError("La versión %s del motor no tiene paquete para %s."
                           % (self.catalog()["runtime"]["tag"], key or platform_key()))

    def install_runtime(self, progress=None, should_cancel=None):
        rt = self.catalog()["runtime"]
        release = _get_json(GITHUB_RELEASE.format(repo=rt["repo"], tag=rt["tag"]))
        asset = self.pick_asset(release.get("assets", []))
        digest = asset.get("digest") or ""
        sha = digest.split(":", 1)[1] if digest.startswith("sha256:") else None
        archive = os.path.join(self.data_dir, "downloads", asset["name"])
        download(asset["browser_download_url"], archive, progress, should_cancel, sha, "motor llama.cpp")
        if progress:
            progress("Instalando motor…", 0, 0)
        server = _extract(archive, self._runtime_dir())
        os.remove(archive)
        return server

    # -------------------------------------------------------------- modelos
    def model_path(self, model_id):
        entry = self.model(model_id)
        if entry.get("path"):
            return entry["path"]
        file = entry["file"]
        if self.bundled_dir:
            bundled = os.path.join(self.bundled_dir, "models", file)
            if os.path.exists(bundled):
                return bundled
        for folder in self._model_folders():
            if os.path.exists(os.path.join(folder, file)):
                return os.path.join(folder, file)
        return os.path.join(self.models_dir, file)

    def model_installed(self, model_id):
        return os.path.exists(self.model_path(model_id))

    def _expected_sha(self, entry):
        if entry.get("sha256"):
            return entry["sha256"]
        try:
            tree = _get_json(HF_TREE.format(repo=entry["repo"]))
        except InstallError:
            return None
        for item in tree:
            if item.get("path") == entry["file"]:
                return (item.get("lfs") or {}).get("oid")
        raise InstallError("El archivo %s ya no existe en %s. Actualiza el catálogo." % (entry["file"], entry["repo"]))

    def install_model(self, model_id, progress=None, should_cancel=None):
        entry = self.model(model_id)
        dest = os.path.join(self.models_dir, entry["file"])
        if entry.get("url"):
            # Modelos publicados fuera de Hugging Face (p. ej. GitHub Releases): el hash es obligatorio.
            if not entry.get("sha256"):
                raise InstallError("El catálogo no trae el SHA-256 de %s; no lo descargo sin verificar." % entry["name"])
            path = download(entry["url"], dest, progress, should_cancel, entry["sha256"], entry["name"])
        else:
            sha = self._expected_sha(entry)
            url = HF_FILE.format(repo=entry["repo"], file=entry["file"])
            path = download(url, dest, progress, should_cancel, sha, entry["name"])
        if model_id in self.official_ids().values():
            # La versión nueva ya está completa y verificada: la anterior sobra, se instale desde donde se instale.
            # Si el motor aún la tiene abierta (Windows no deja borrarla) se borra al abrir QGIS otra vez.
            self.remove_others(model_id)
        return path

    def cleanup_old_models(self):
        """Al abrir QGIS: si el modelo oficial está instalado, borra versiones anteriores que hayan quedado."""
        removed = []
        for official in self.official_ids().values():
            if official and self.model_installed(official) and self.installed_others(official):
                removed += self.remove_others(official)
        return removed

    def import_model(self, model_id, source, progress=None, force=False):
        """Copia un .gguf local (p. ej. descargado de Google Drive) como el modelo indicado.

        Devuelve True si el SHA-256 coincide con el catálogo (o el catálogo no trae hash).
        Si no coincide y force=False, no copia nada y devuelve False.
        """
        entry = self.model(model_id)
        if not os.path.isfile(source):
            raise InstallError("No existe el archivo %s." % source)
        if progress:
            progress("Verificando archivo…", 0, 0)
        expected = entry.get("sha256")
        ok = not expected or sha256_file(source).lower() == expected.lower()
        if not ok and not force:
            return False
        dest = os.path.join(self.models_dir, entry["file"])
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if progress:
            progress("Copiando modelo…", 0, 0)
        shutil.copyfile(source, dest + ".part")
        os.replace(dest + ".part", dest)
        return ok

    def delete_model(self, model_id):
        if self.model(model_id).get("local"):
            self.remove_local_model(model_id)  # sólo de la lista: el archivo es del usuario
            return
        for folder in self._model_folders():
            path = os.path.join(folder, self.model(model_id)["file"])
            for p in (path, path + ".part"):
                if os.path.exists(p):
                    os.remove(p)

    def install(self, model_id, progress=None, should_cancel=None):
        """Instala lo que falte (motor y modelo)."""
        if not self.runtime_installed():
            self.install_runtime(progress, should_cancel)
        if not self.model_installed(model_id):
            self.install_model(model_id, progress, should_cancel)
