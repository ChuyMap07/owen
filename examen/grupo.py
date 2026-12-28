"""Una décima parte de las variantes, siempre con el ejecutor oficial y en una carpeta nueva."""
import json
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from examen.variantes import series


def grupo(numero):
    casos = series()
    if not 1 <= numero <= 10 or len(casos) != 1000 or len({q.id for q in casos}) != 1000:
        raise ValueError("Se requieren diez grupos de cien variantes únicas.")
    return casos[(numero - 1) * 100:numero * 100]


def main(numero):
    casos = grupo(numero)
    with tempfile.TemporaryDirectory() as carpeta:
        subprocess.run([sys.executable, str(ROOT / "examen" / "correr.py"), "reglas", "--variantes",
                        "--procesos", "2", "--solo", ",".join(q.id for q in casos),
                        "--salida", carpeta], check=True)
        resultados = {}
        for q in casos:
            r = json.loads((Path(carpeta) / (q.id + ".json")).read_text(encoding="utf8"))
            if (r["id"] != q.id or len(r["turnos"]) != 1 + len(q.previas)
                    or r.get("pendiente") or r.get("nota") == "tardó demasiado"):
                raise RuntimeError("Ejecución incompleta en " + q.id)
            resultados[q.id] = r["ok"]
        totales = Counter(q.grupo for q in casos)
        aciertos = Counter(q.grupo for q in casos if resultados[q.id])
        print("GRUPO_OWEN", json.dumps({"grupo": numero, "totales": totales, "aciertos": aciertos,
                                        "fallos": [k for k, ok in resultados.items() if not ok]}))


if __name__ == "__main__":
    main(int(sys.argv[1]))
