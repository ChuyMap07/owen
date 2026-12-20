"""Pruebas de la descarga con cuerpos sintéticos, sin acceder a Drive ni a la red."""
from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/"training"))
from importar_fallos import descargar

base = "https://script.google.com/macros/s/prueba_local/exec"
sample = b'{"owen":"prueba","report":{"kind":"prueba"}}\n'


def reject(fn):
    try:
        fn()
    except SystemExit:
        return
    raise AssertionError("Debió rechazarse")


with TemporaryDirectory() as folder, patch("getpass.getpass", return_value="ficticio") as prompt, \
        patch("urllib.request.build_opener") as build:
    out = Path(folder)/"reportes.jsonl"
    for bad in ("http://script.google.com/macros/s/local/exec", base+"?clave=x", "https://example.org/exec"):
        reject(lambda: descargar(bad, out=out))
    reject(lambda: descargar(base, "2027-02-30", out=out))
    assert not prompt.called and not build.called
    send = build.return_value.open
    send.return_value = BytesIO(sample)
    descargar(base, "2026-01-01", out)
    req = send.call_args[0][0]
    assert req.full_url == base and req.get_method() == "POST" and "ficticio" not in str(req.headers)
    assert json.loads(req.data) == {"operacion":"descargar", "clave":"ficticio", "desde":"2026-01-01"}
    handler = build.call_args[0][0]
    follow = handler.redirect_request(req, None, 302, "", {}, "https://script.googleusercontent.com/macros/echo")
    assert follow.get_method() == "GET" and follow.data is None and not follow.headers
    for bad in ("https://example.org/", "http://script.googleusercontent.com/", "https://script.googleusercontent.com.example.org/"):
        reject(lambda: handler.redirect_request(req, None, 302, "", {}, bad))
    for body in (b'{"ok":false}', b"", sample+b"corrupto", b"<html>"):
        send.return_value = BytesIO(body)
        reject(lambda: descargar(base, out=out))
        assert out.read_text().strip() == sample.decode().strip()

if shutil.which("node"):
    subprocess.run(["node", str(root/"pruebas"/"servidor_reportes.js")], check=True)
print("OK 16 BAD 0")
