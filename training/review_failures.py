"""Resume un archivo de fallos exportado desde Copiloto («Exportar fallos…»).

    python training/review_failures.py copiloto_fallos.jsonl

Sirve para decidir qué lecciones nuevas crear: cada caso corregido se añade a
training/casos_reales.jsonl (formato de entrenamiento) y entra en el próximo entrenamiento.
"""

import json
import sys
from collections import Counter, defaultdict


def main(path):
    items = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    print("%d casos\n" % len(items))
    by_kind = defaultdict(list)
    for it in items:
        by_kind[it["kind"]].append(it)
    for kind, group in sorted(by_kind.items(), key=lambda kv: -len(kv[1])):
        print("== %s (%d)" % (kind, len(group)))
        for it in group[:15]:
            extra = it.get("comment") or ""
            det = it.get("detail") or {}
            if isinstance(det, dict):
                extra = extra or det.get("error") or det.get("problema") or det.get("tipo") or ""
            print("  - %s%s" % (it["request"][:90], ("  → " + str(extra)[:90]) if extra else ""))
        print()
    tools = Counter(d.get("tool") for it in items if isinstance(it.get("detail"), dict)
                    for d in [it["detail"]] if d.get("tool"))
    if tools:
        print("Herramientas con más errores:", ", ".join("%s (%d)" % kv for kv in tools.most_common(8)))


if __name__ == "__main__":
    main(sys.argv[1])
