"""Informes ficticios en un perfil temporal sin QGIS, correo ni tráfico externo."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from owen import core

with TemporaryDirectory() as folder:
    prefs = {}
    settings = SimpleNamespace(get=prefs.get, set_=prefs.__setitem__, data_dir=lambda: folder)
    with patch.object(core, "settings", settings, create=True):
        from owen.core import share
    cases = [
        {"access_token": "FICTICIO"}, {"headers": {"Authorization": "Bearer FICTICIO"}},
        [{"refreshToken": "FICTICIO"}], "Authorization: Bearer FICTICIO", "Basic FICTICIO==",
        "token=FICTICIO&nombre=carta", 'password="dos palabras FICTICIO"', "X-API-Key: FICTICIO",
        "postgresql://usuario:FICTICIO@localhost/base", "Cookie: a=123; b=FICTICIO",
        "FICTICIO@example.test", r"C:\FICTICIO\mapa.qgz", '{"client_secret": "FICTICIO"}',
        "contraseña='FICTICIO con espacios'", {"secret": ["FICTICIO"]},
    ]
    for case in cases:
        assert "FICTICIO" not in str(share.anonymize(case)), case
    assert share.anonymize({"layer": "Oaxaca", "max_tokens": 700}) == {"layer": "Oaxaca", "max_tokens": 700}
    with patch.object(share, "flush_async"), patch.object(share, "_post", return_value=True) as post:
        assert not share.submit({"messages": cases}) and share.pending() == 0
        share.set_enabled(True)
        assert share.submit({"messages": cases}) and share.pending() == 1
        path = Path(share._queue_path())
        assert "FICTICIO" not in path.read_text(encoding="utf-8")
        with path.open("a", encoding="utf-8") as out:
            print(json.dumps({"report": {"token": "FICTICIO"}}), file=out)
        share.set_enabled(False)
        assert share.flush() == (0, 2) and not post.called
        share.set_enabled(True)
        post.return_value = False
        assert share.flush() == (0, 2)
        post.return_value = True
        assert share.flush() == (2, 0)
        assert "FICTICIO" not in str(post.call_args_list)
    print("OK", len(cases) + 8, "BAD 0")
