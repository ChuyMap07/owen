"""Crea (y opcionalmente añade) la entrada del catálogo para un modelo GGUF publicado.

    python training/make_catalog_entry.py copiloto-qgis-1.7b-Q4_K_M.gguf --url https://.../archivo.gguf --add
"""

import argparse
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATALOG = os.path.join(ROOT, "owen", "resources", "catalog.json")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("gguf")
    ap.add_argument("--url", required=True)
    ap.add_argument("--id", default="copiloto-qgis-1.7b")
    ap.add_argument("--name", default="Owen 1.7B — especializado en QGIS (recomendado)")
    ap.add_argument("--ram", type=int, default=6)
    ap.add_argument("--add", action="store_true", help="añadirlo a catalog.json como modelo por defecto")
    ap.add_argument("--tool-api", type=int, default=1, choices=(1, 2),
                    help="2 si se entrenó con generate_dataset.py --tool-api 2 (herramientas generales, v8+)")
    ap.add_argument("--min-plugin", default=None,
                    help="versión mínima del complemento que necesita el modelo (por omisión, la de owen/metadata.txt)")
    ap.add_argument("--assistant", default="owen",
                    help="de quién es el modelo (owen/core/persona.py): «maria» lo ofrece junto al de Owen, sin sustituirlo")
    ap.add_argument("--desc", default="Qwen3 1.7B entrenado con ejemplos de Owen: entiende mejor las herramientas de QGIS.")
    args = ap.parse_args()
    import sys
    sys.path.insert(0, ROOT)
    from owen.core import persona
    if args.assistant not in persona.KNOWN:
        ap.error("No conozco a «%s»; agrégalo en owen/core/persona.py." % args.assistant)
    if args.assistant != "owen" and not os.path.basename(args.url).lower().startswith(args.assistant + "-"):
        ap.error("El archivo debe empezar con «%s-»: así se distingue del modelo de Owen al borrar versiones viejas."
                 % args.assistant)
    entry = {"id": args.id, "name": args.name, "url": args.url, "file": os.path.basename(args.url.split("?")[0]),
             "sha256": sha256(args.gguf), "size_gb": round(os.path.getsize(args.gguf) / 1e9, 2),
             "ram_gb": args.ram, "ctx": 8192, "license": "Apache-2.0",
             "desc": args.desc}
    if args.assistant != "owen":
        entry["assistant"] = args.assistant
    import re
    with open(os.path.join(ROOT, "owen", "metadata.txt"), encoding="utf-8") as fh:
        current = re.search(r"^version=(.+)$", fh.read(), re.M).group(1).strip()
    entry["min_plugin"] = args.min_plugin or current     # versiones más viejas avisan «actualiza el complemento»
    if args.tool_api >= 2:
        entry["tool_api"] = args.tool_api      # Owen le muestra las herramientas generales (core/toolset.py)
    print(json.dumps(entry, ensure_ascii=False, indent=2))
    if args.add:
        with open(CATALOG, encoding="utf-8") as fh:
            cat = json.load(fh)
        cat["models"] = [m for m in cat["models"] if m["id"] != args.id]
        cat["models"].insert(0, entry)
        if args.assistant == "owen":
            cat["default_model"] = args.id
        else:
            others = [a for a in cat.get("assistants", []) if a.get("key") != args.assistant]
            cat["assistants"] = others + [{"key": args.assistant, "model": args.id}]
        cat["catalog_version"] = cat.get("catalog_version", 0) + 1
        with open(CATALOG, "w", encoding="utf-8") as fh:
            json.dump(cat, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        print("catalog.json actualizado (versión %d)." % cat["catalog_version"])


if __name__ == "__main__":
    main()
