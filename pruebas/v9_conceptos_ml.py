from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"training"))
from course_templates import QUESTION_FORMS, CONCEPTS, _QLANG
from owen.core.concepts import match, translations
from owen.providers.rules import parse_intent

for text in ("¿Qué significan las siglas SRC en QGIS? Responde en una frase.", "¿Qué es un SRC?",
             "Qué significa SRC en QGIS", "¿Qué significa el término CRS?"):
    intent, response = parse_intent(text)
    assert intent == "concept" and "sistema de referencia de coordenadas" in response["message"], text
    assert all(response["message"] in translations(code) for code in ("en", "pt", "fr"))
for text in ("¿Cuál es el SRC de la capa activa?", "¿Qué es un SRC proyectado para calcular áreas?",
             "¿Qué significa SRC y cómo lo cambio?", "Reproyecta Parcelas al SRC del proyecto"):
    assert "sistema de referencia de coordenadas" not in (match(text) or ""), text

for concept in CONCEPTS:
    forms = QUESTION_FORMS[concept["id"]]
    assert forms and len(forms) <= len(_QLANG)
    for i, q in enumerate(forms):
        assert q.strip() and concept.get(_QLANG[i]), (concept["id"], i)
print("OK %d BAD 0" % len(CONCEPTS))
