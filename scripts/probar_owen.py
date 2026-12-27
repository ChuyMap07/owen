"""Comprobación corta para ejecutar con el Python de QGIS desde Probar_Owen.cmd."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
TESTS = [
    ("Planes y filtros", "proximidad_t.py"),
    ("Cambios de distancia y pasos pendientes", "seguimiento_espacial_t.py"),
    ("Conceptos de cartografía", "v9_conceptos_ml.py"),
    ("Elección del índice y las bandas", "indices_t.py"),
    ("Puntos, distancias y deshacer en QGIS", "qgis_local/proximidad_t.py"),
    ("Reflectancia y diez índices en QGIS", "qgis_local/reflectancia_t.py"),
]


def main():
    failed = []
    for i, (label, file) in enumerate(TESTS, 1):
        print(f"\n[{i}/{len(TESTS)}] {label}", flush=True)
        with TemporaryDirectory(prefix="owen_") as profile:
            env = dict(os.environ, APPDATA=profile, LOCALAPPDATA=profile, QGIS_CUSTOM_CONFIG_PATH=profile,
                       OWEN_PLUGINS=str(ROOT), QT_QPA_PLATFORM="offscreen", PYTHONDONTWRITEBYTECODE="1",
                       PYTHONPATH=os.pathsep.join([str(ROOT), os.environ.get("PYTHONPATH", "")]))
            try:
                subprocess.run([sys.executable, str(ROOT / "pruebas" / file)], cwd=profile,
                               check=True, env=env, timeout=300)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
                print(f"Falló la prueba de {label}. {error}", flush=True)
                failed.append(label)
    if failed:
        print("\nRevisa los mensajes de las pruebas que fallaron. " + ", ".join(failed))
        return 1
    print(f"\nTodo correcto. Pasaron las {len(TESTS)} pruebas con esta copia de Owen.")
    print("Estas pruebas usan reglas y datos simulados. No evalúan el modelo de lenguaje.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
