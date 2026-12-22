"""Las categorías son excluyentes. Ni claves ni valores se devuelven al chat."""
from owen.core import version_diff as d
from owen.core.i18n import translate_text
from owen.providers.rules import parse_intent
from owen.providers.version_rules import version_intent
from owen.tools.registry import ToolError

before = d.index([("01", "secreto", b"1"), ("02", None, b""), ("03", 0, b"3"),
                  ("04", "A", b"4"), ("05", 4, b"5")])
after = d.index([("1", "", b"1"), ("02", "NULL", b""), ("03", 0, b"4"),
                 ("04", "a", b"5"), ("05", 4, b"5")])
changes = d.compare(before, after)
report = d.summary(changes, 5, True)
assert len(changes) == 5 and list(report["counts"].values()) == [1]*6
assert "secreto" not in str(report) and "01" not in str(report)
assert changes[0].status == "baja" and changes[0].wkb == b"1"
assert d.compare(after, after) == []
assert not d.compare({}, {}) and len(d.compare({}, before)) == 5
assert d.summary(d.compare(after, {}), 5, False)["counts"]["baja"] == 5
for bad in [[(x, 1, b"")] for x in (None, "", " ", "a ", True, 1.0)] + [
        [(1, "", b"")]*2, [(0, float("nan"), b"")], [(0, float("inf"), b"")],
        [(i, 1, b"") for i in range(d.MAX_ROWS+1)], [(1, "", b"a"*(d.MAX_BYTES+1))]]:
    try:
        d.index(bad)
        raise AssertionError
    except ToolError:
        pass

ctx = ("Capas:\n- Enero [id=a] vector/Point, campos: FOLIO:String, estado:String\n"
       "- Junio [id=b] vector/Point, campos: FOLIO:String, estado:String")
requests = ["Compara versiones Enero con Junio por folio, campo estado",
            "Altas y bajas entre Enero y Junio por folio campo estado",
            "Compare versions Enero with Junio by folio field estado",
            "Comparar versões Enero com Junio por folio campo estado",
            "Comparer les versions Enero avec Junio par folio champ estado"]
for request in requests:
    intent, plan = parse_intent(request, ctx)
    assert intent == "plan" and plan["steps"] == [
        dict(tool="compare_versions", args=dict(before="a", after="b", key="FOLIO", field="estado"))], plan
for request in ["Compara versiones", "Compara versiones Enero con Junio por folio",
                requests[0].replace("Junio", "Enero"), requests[0].replace("estado", "folio"),
                requests[0].replace("estado", "otro")]:
    assert parse_intent(request, ctx)[0] == "ask_info"
assert parse_intent(requests[0], ctx + "\n- Enero [id=c] vector/Point")[0] == "ask_info"
for other in ("compara dos periodos", "revisa la union de a con b", "compara el ndvi de a con b"):
    assert not version_intent(other, other, ctx)
for request in ("Mapa de cambios entre Enero y Junio por folio, campo estado",
                "Map changes between Enero and Junio by folio field estado",
                "Mapa de mudanças entre Enero e Junio por folio campo estado",
                "Carte des changements entre Enero et Junio par folio champ estado"):
    intent, plan = parse_intent(request, ctx)
    assert intent == "plan" and plan["steps"][0]["tool"] == "map_version_changes", plan
assert not version_intent("", "mapa de cambios entre las imagenes a y b", ctx)
for code in ("en", "pt", "fr"):
    for line in report["message"].splitlines():
        assert translate_text(line, code) != line, line
print("OK 1 BAD 0")
