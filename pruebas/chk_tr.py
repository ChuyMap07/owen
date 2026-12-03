import json, re, sys
from owen.core import i18n
SP = re.compile(r"\b(?:de la|del|los|las|con|para|capa|capas|campo|cuenca|pendiente|clases|registros|polígonos|que|está|están|por|una|sin|entre|cada|también|Hice|Calculé|Clasifiqué|Cargué|Exporté|Convertí|Quité|Resumí|Ejecuté|Importé|Encontré|Revisé|Comparé|Dibujé|Escribí|mide|tramos|orden|ninguna|vegetación|zonas|alta|baja|media|densidad)\b")
msgs=[json.loads(l) for l in open("/tmp/allmsgs.txt")]
lang=sys.argv[1]
if lang=="pt":
    SP=re.compile(r"\b(?:del|los|las|con|capa|capas|cuenca|pendiente|está|están|también|Hice|Calculé|Clasifiqué|Cargué|Exporté|Convertí|Quité|Resumí|Ejecuté|Importé|Encontré|Revisé|Comparé|Dibujé|Escribí|ninguna|vegetación|zonas|Sin|una|mide|tramos|orden)\b")
bad=0
for m in msgs:
    t=i18n.translate_text(m,lang)
    # quitar lo citado (nombres de capas)
    clean=re.sub(r"'[^']*'|«[^»]*»|```.*?```", "", t, flags=re.S)
    hits=SP.findall(clean)
    if hits:
        bad+=1
        print("--", hits[:6]); print("   ", t[:400].replace("\n"," | "))
print(lang, "con español:", bad, "de", len(msgs))
