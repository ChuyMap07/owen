"""Mezcla las traducciones de scripts/tr_*.py en owen/resources/i18n/{en,pt,fr}.json (ordenado, una entrada por
línea). No sobrescribe entradas existentes salvo con --force."""
import glob, importlib.util, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
I18N = os.path.join(HERE, "..", "owen", "resources", "i18n")
force = "--force" in sys.argv
rows = []
for f in sorted(glob.glob(os.path.join(HERE, "tr_*.py"))):
    spec = importlib.util.spec_from_file_location(os.path.basename(f)[:-3], f)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    rows += m.T
def ph(s):
    return sorted(re.findall(r"%[-+0 #]*\d*(?:\.\d+)?[sdifgr]", s.replace("%%", "")))
bad = [r for r in rows if any(ph(r[0]) != ph(t) for t in r[1:])]
for r in bad:
    print("MARCADORES DISTINTOS:", r[0][:80])
if bad:
    sys.exit(1)
# piezas que se pegan con un espacio delante («… mensaje. Exporté…»): también sin el espacio, porque el
# traductor separa las oraciones y las recorta
extra = []
for r in rows:
    if r[0][:1] == " " and r[0].strip():
        extra.append(tuple(x.strip() for x in r))
rows += extra
import subprocess
for i, code in enumerate(("en", "pt", "fr"), 1):
    p = os.path.join(I18N, code + ".json")
    d = json.load(open(p, encoding="utf-8"))
    try:        # lo que ya estaba en el último commit no se toca (aunque se pida --force)
        old = json.loads(subprocess.run(["git", "show", "HEAD:owen/resources/i18n/%s.json" % code],
                                        cwd=os.path.join(HERE, ".."), capture_output=True, text=True).stdout)
    except ValueError:
        old = {}
    n = 0
    for r in rows:
        if (r[0] not in d) or (force and r[0] not in old and d[r[0]] != r[i]):
            d[r[0]] = r[i]
            n += 1
    with open(p, "w", encoding="utf-8") as fh:
        fh.write("{\n" + ",\n".join("%s: %s" % (json.dumps(k, ensure_ascii=False), json.dumps(v, ensure_ascii=False))
                                    for k, v in sorted(d.items())) + "\n}\n")
    print(code, "+%d" % n, "total", len(d))
