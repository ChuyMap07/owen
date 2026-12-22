"""Permisos, privacidad y vigencia del control remoto, sin conexión a Telegram."""
from types import SimpleNamespace
from owen.core import mobile, remote
from owen.core.schema import Step

now = [2000]


def message(s, text, who=15):
    return s.receive({"update_id": s.last+1, "message": {
        "chat": {"id": who, "type": "private"}, "from": {"id": who, "is_bot": False},
        "date": now[0], "text": text}})


s = mobile.Session(lambda: now[0])
assert message(s, "/vincular "+s.code) == "pair" and s.approve()
assert not s.remote_until and message(s, "/aprobar abc") == "help"
w = mobile.Session(lambda: now[0], whatsapp=True)
assert w.receive({"update_id": 1, "date": now[0], "text": "/vincular "+w.code}) == "pair"
assert w.approve(remote=True, share_answers=True, folder="/tmp") and not w.remote_until and not w.share_answers
s = mobile.Session(lambda: now[0])
assert message(s, "/vincular "+s.code) == "pair"
assert s.approve(remote=True) and s.remote_until == now[0]+3600 and not s.share_answers
assert not message(s, "/aprobar 123", who=16)
assert message(s, "/mapa") == "no_map"
s.share_map = True
assert not message(s, "/mapa", who=16)
assert message(s, "/mapa") == "map"
assert message(s, "/aprobar 123") == "approve"
assert message(s, "Lista las capas") == "queued"
assert message(s, "/cancelar") == "clear" and not s.orders
for tool in ("run_processing", "run_pyqgis", "undo_last_change", "remove_layer", "execute_sql", "otro"):
    try:
        remote.prepare(None, Step(tool, {}), None)
        raise AssertionError
    except ValueError:
        pass
dummy = SimpleNamespace(registry=SimpleNamespace(get=lambda _: SimpleNamespace(validate=lambda a: a)),
                        project=SimpleNamespace(fileName=lambda: ""))
plan = remote.Proposal(dummy, [Step("list_layers", {})], s)
assert plan.valid(dummy) and not plan.code and not plan.authorize("/aprobar ")
plan.code = "a27ff6aa"
assert not plan.authorize("/aprobar x") and plan.authorize(plan.prompt().splitlines()[-1])
assert not plan.authorize("/aprobar a27ff6aa")
assert remote.answer("Hola", True) == "Hola"
for text in ("C:\\Users\\perfil", "https://host.example", "token = ejemplo", "x"*40, "a\u202e", "/aprobar 123"):
    assert remote.answer(text, True) == remote.answer("Hola", False)
assert "privado" not in remote.summary("count_features", {"count": 6, "message": "privado"})
assert "privado" not in remote.summary("find_features", {"matches": [{"value": "privado"}]})
assert "privado" not in remote.summary("list_layers", {"layers": [{"name": "/home/privado"}]})
now[0] += 3600
assert message(s, "hola") is None and s.closed and not plan.valid(dummy)
assert not s.share_map
print("OK 1 BAD 0")
