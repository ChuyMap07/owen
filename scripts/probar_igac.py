"""Prueba de red opcional con el Python de QGIS. Crea una descarga temporal independiente."""
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from owen.tools.country_tools import download_sheet, _layer_count


def main():
    with tempfile.TemporaryDirectory(prefix="owen_igac_") as root:
        start = time.monotonic()
        data = download_sheet("co", "245", root, ["curvas", "rios"],
                              notify=lambda _, message: print(message, flush=True))
        seconds = time.monotonic() - start
        if data["failed"]:
            raise RuntimeError(data["failed"])
        counts = {k: _layer_count(data["gpkg"], k) for k in ("curvas_l", "rios_l", "rios_a")}
        if not all(counts.values()) or counts["rios_l"] + counts["rios_a"] != data["themes"]["rios"]:
            raise RuntimeError("Plancha incompleta. %s" % counts)
        print("IGAC 245 · %.1f s · %s" % (seconds, counts))


if __name__ == "__main__":
    main()
