import json
import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from copiloto.core.schema import RESPONSE_SCHEMA, parse_response  # noqa: E402
from copiloto.installer import manager  # noqa: E402
from copiloto.installer.manager import InstallError, Installer, download  # noqa: E402
from copiloto.installer.system import recommend_model  # noqa: E402
from copiloto.providers.llamacpp import SERVER, LlamaCppProvider  # noqa: E402

CATALOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "copiloto", "resources", "catalog.json")

FAKE_SERVER = r'''#!/usr/bin/env python3
import json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
port = int(sys.argv[sys.argv.index("--port") + 1])
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)
    def do_GET(self): self._send({"status": "ok"})
    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert req["response_format"]["type"] == "json_schema"
        assert req["chat_template_kwargs"] == {"enable_thinking": False}
        content = '<think>x</think>{"action":"answer","message":"modelo local ok"}'
        self._send({"choices": [{"message": {"content": content}}]})
HTTPServer(("127.0.0.1", port), H).serve_forever()
'''


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.inst = Installer(self.tmp.name, CATALOG, os.path.join(self.tmp.name, "bundled"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_catalog(self):
        ids = [m["id"] for m in self.inst.models()]
        self.assertIn(self.inst.default_model_id(), ids)
        for m in self.inst.models():
            for key in ("file", "size_gb", "ram_gb", "license"):
                self.assertIn(key, m)
            self.assertTrue("repo" in m or ("url" in m and len(m.get("sha256", "")) == 64), m["id"])

    def test_recommend_for_8gb(self):
        default = self.inst.default_model_id()
        self.assertEqual(default, "copiloto-qgis-1.7b")
        self.assertEqual(recommend_model(self.inst.models(), 8, default), "copiloto-qgis-1.7b")
        self.assertEqual(recommend_model(self.inst.models(), 4, default), "qwen3-0.6b")
        self.assertEqual(recommend_model(self.inst.models(), 32, default), "copiloto-qgis-1.7b")
        self.assertEqual(recommend_model(self.inst.models(), 32), "qwen3-4b-2507")
        self.assertEqual(recommend_model(self.inst.models(), 2, default), "qwen3-0.6b")

    def test_pick_asset(self):
        tag = self.inst.catalog()["runtime"]["tag"]
        assets = [{"name": "llama-%s-bin-win-cuda-12.4-x64.zip" % tag},
                  {"name": "llama-%s-bin-win-cpu-x64.zip" % tag},
                  {"name": "llama-%s-bin-ubuntu-x64.tar.gz" % tag},
                  {"name": "llama-%s-bin-macos-arm64.tar.gz" % tag}]
        self.assertIn("win-cpu-x64", self.inst.pick_asset(assets, "windows-x64")["name"])
        self.assertIn("ubuntu-x64", self.inst.pick_asset(assets, "linux-x64")["name"])
        self.assertIn("macos-arm64", self.inst.pick_asset(assets, "macos-arm64")["name"])
        with self.assertRaises(InstallError):
            self.inst.pick_asset(assets, "macos-x64")

    def test_user_catalog_newer_wins(self):
        newer = dict(self.inst.catalog(), catalog_version=99,
                     models=[{"id": "nuevo", "name": "Nuevo", "repo": "r", "file": "f.gguf",
                              "size_gb": 1, "ram_gb": 4, "license": "x", "desc": ""}])
        with open(self.inst.user_catalog, "w") as fh:
            json.dump(newer, fh)
        self.assertEqual(Installer(self.tmp.name, CATALOG).models()[0]["id"], "nuevo")

    def test_download_verify_and_extract(self):
        src = os.path.join(self.tmp.name, "src.zip")
        with zipfile.ZipFile(src, "w") as zf:
            zf.writestr("build/bin/llama-server", "#!/bin/sh\n")
            zf.writestr("build/bin/libggml.so", "x")
        sha = manager.sha256_file(src)
        url = "file://" + src
        dest = os.path.join(self.tmp.name, "dl", "a.zip")
        with self.assertRaises(InstallError):
            download(url, dest, sha256="0" * 64)
        self.assertFalse(os.path.exists(dest))
        seen = []
        download(url, dest, progress=lambda *a: seen.append(a), sha256=sha, label="motor")
        self.assertTrue(os.path.exists(dest) and seen)
        server = manager._extract(dest, os.path.join(self.tmp.name, "rt"))
        self.assertTrue(os.access(server, os.X_OK))

    def test_cancel(self):
        src = os.path.join(self.tmp.name, "big.bin")
        with open(src, "wb") as fh:
            fh.write(os.urandom(manager.CHUNK * 3))
        with self.assertRaises(manager.Cancelled):
            download("file://" + src, os.path.join(self.tmp.name, "o.bin"), should_cancel=lambda: True)

    def test_model_from_url_requires_sha(self):
        src = os.path.join(self.tmp.name, "m.gguf")
        with open(src, "wb") as fh:
            fh.write(b"GGUF" + os.urandom(1000))
        entry = {"id": "propio", "name": "Propio", "url": "file://" + src, "file": "m.gguf", "size_gb": 0.1,
                 "ram_gb": 4, "license": "x", "desc": ""}
        cat = dict(self.inst.catalog(), catalog_version=50, models=[dict(entry)])
        with open(self.inst.user_catalog, "w") as fh:
            json.dump(cat, fh)
        inst = Installer(self.tmp.name, CATALOG)
        with self.assertRaises(InstallError):
            inst.install_model("propio")
        cat["models"][0]["sha256"] = manager.sha256_file(src)
        with open(self.inst.user_catalog, "w") as fh:
            json.dump(cat, fh)
        inst = Installer(self.tmp.name, CATALOG)
        inst.install_model("propio")
        self.assertTrue(inst.model_installed("propio"))

    def test_import_local_file(self):
        src = os.path.join(self.tmp.name, "local.gguf")
        with open(src, "wb") as fh:
            fh.write(b"GGUF" + os.urandom(500))
        mid = self.inst.default_model_id()
        if self.inst.model(mid).get("sha256"):
            self.assertFalse(self.inst.import_model(mid, src))  # hash distinto: no copia
            self.assertFalse(self.inst.model_installed(mid))
            self.assertFalse(self.inst.import_model(mid, src, force=True))
        else:
            self.assertTrue(self.inst.import_model(mid, src))
        self.assertTrue(self.inst.model_installed(mid))

    def test_local_model_used_in_place(self):
        """«Desde archivo…»: el .gguf se usa donde está, como modelo nuevo; no reemplaza ni copia nada."""
        folder = os.path.join(self.tmp.name, "Documentos", "Owen")
        os.makedirs(folder)
        src = os.path.join(folder, "owen-1.7b-v2-Q4_K_M.gguf")
        with open(src, "wb") as fh:
            fh.write(b"GGUF" + os.urandom(500))
        before = [m["id"] for m in self.inst.models()]
        mid = self.inst.add_local_model(src)
        self.assertEqual(mid, "archivo-owen-1-7b-v2-q4-k-m")
        self.assertEqual([m["id"] for m in self.inst.models()], before + [mid])  # la v1 sigue en la lista
        self.assertEqual(self.inst.model_path(mid), src)
        self.assertTrue(self.inst.model_installed(mid))
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "models")))  # no se copió
        self.assertIn("Mi modelo", self.inst.model(mid)["name"])
        # Persiste para la próxima sesión y no se duplica si se vuelve a elegir
        again = Installer(self.tmp.name, CATALOG)
        self.assertEqual(again.add_local_model(src), mid)
        self.assertEqual(len(again.local_models()), 1)
        # Quitar de la lista no borra el archivo del usuario
        again.delete_model(mid)
        self.assertTrue(os.path.exists(src))
        self.assertEqual(again.local_models(), [])
        with self.assertRaises(InstallError):
            self.inst.add_local_model(os.path.join(folder, "no-existe.gguf"))

    def test_bundled_offline(self):
        model = self.inst.model(self.inst.default_model_id())
        os.makedirs(os.path.join(self.tmp.name, "bundled", "models"))
        open(os.path.join(self.tmp.name, "bundled", "models", model["file"]), "w").close()
        self.assertTrue(self.inst.model_installed(model["id"]))


@unittest.skipIf(os.name == "nt", "servidor falso con shebang sólo en POSIX")
class LocalProviderTests(unittest.TestCase):
    def test_fake_llama_server(self):
        with tempfile.TemporaryDirectory() as tmp:
            inst = Installer(tmp, CATALOG)
            rt = os.path.join(tmp, "runtime", inst.catalog()["runtime"]["tag"])
            os.makedirs(rt)
            server = os.path.join(rt, "llama-server")
            with open(server, "w") as fh:
                fh.write(FAKE_SERVER.replace("/usr/bin/env python3", sys.executable))
            os.chmod(server, 0o755)
            mid = inst.default_model_id()
            os.makedirs(os.path.join(tmp, "models"))
            open(inst.model_path(mid), "w").close()
            prov = LlamaCppProvider(inst, mid, os.path.join(tmp, "logs"))
            self.assertTrue(prov.status()[0])
            try:
                out = prov.chat([{"role": "user", "content": "hola"}], RESPONSE_SCHEMA)
                self.assertEqual(parse_response(out).message, "modelo local ok")
                self.assertTrue(SERVER.running())
            finally:
                prov.shutdown()
            self.assertFalse(SERVER.running())


if __name__ == "__main__":
    unittest.main()
