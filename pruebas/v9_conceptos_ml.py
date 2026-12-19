from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"training"))
from course_templates import QUESTION_FORMS, CONCEPTS, _QLANG
for concept in CONCEPTS:
    forms = QUESTION_FORMS[concept["id"]]
    assert forms and len(forms) <= len(_QLANG)
    for i, q in enumerate(forms):
        assert q.strip() and concept.get(_QLANG[i]), (concept["id"], i)
print("OK %d BAD 0" % len(CONCEPTS))
