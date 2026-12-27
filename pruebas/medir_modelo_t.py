"""La prueba de rendimiento arma peticiones válidas sin arrancar el servidor ni abrir un GGUF."""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts import medir_modelo as measure


for api in (0, 1, 2):
    messages, schema = measure.request(api)
    assert messages[-1]["content"] == measure.PROMPT and schema["type"] == "object"

fake = SimpleNamespace(memory_info=lambda: SimpleNamespace(rss=20 * 1048576, peak_wset=25 * 1048576))
with patch.object(measure.SERVER, "_proc", SimpleNamespace(pid=123)), patch.dict(
        sys.modules, {"psutil": SimpleNamespace(Process=lambda pid: fake)}):
    assert measure.server_memory() == (20, 25)
with patch.dict(sys.modules, {"psutil": None}), patch.object(measure.SERVER, "stop") as stop, patch.object(
        measure.LlamaCppProvider, "chat", return_value='{"steps":[{"tool":"download_data"}]}'):
    rows = list(measure.bench(Path("motor"), Path("modelo"), 2, 1))
    assert [row[3] for row in rows] == ["fría", "caliente"]
    assert all(row[8:11] == ("download_data", "", "") for row in rows)
    stop.assert_called_once()
with patch.object(measure.LlamaCppProvider, "chat", side_effect=AssertionError("Se invocó el modelo")):
    for mode in ("reglas", "híbrido"):
        rows = list(measure.bench(Path(__file__), Path(__file__), 2, 1, mode, True))
        assert all(row[-3:] == (mode, "rules", 1) for row in rows), rows
print("OK 9 BAD 0")
