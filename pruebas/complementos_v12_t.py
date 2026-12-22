"""Frases, homónimos y opciones que no se deben ejecutar."""
from unittest.mock import patch
from owen.providers.rules import parse_intent
from owen.providers.workflow_rules import plugin_option_intent
from owen.tools.plugin_catalog import filter_catalog, resolve, ToolError

for text, args in [("¿Qué plugins tengo instalados?", {}), ("List installed plugins", {}),
                   ("Lista mis complementos inactivos", dict(active=False)),
                   ("Qué puede hacer el complemento Mi Plugin", dict(plugin="mi plugin")),
                   ("Busca complementos para curvas", dict(query="curvas"))]:
    kind, plan = parse_intent(text)
    assert kind == "plan" and plan["steps"] == [dict(tool="list_plugins", args=args)], plan
for text in ("Usa el complemento Prueba para demo:rutas", "Abre el plugin Prueba: demo:rutas"):
    kind, plan = parse_intent(text)
    assert kind == "plan" and plan["steps"] == [dict(tool="open_plugin_tool",
                                                    args=dict(plugin="prueba", option="demo:rutas"))], plan
option = dict(id="uno:ruta", name="Rutas", enabled=True)
entries = [dict(key="uno", name="Prueba", active=True, about="Caminos", tools=[
    option, dict(option, id="dos:ruta"), dict(option, id="x:otro", name="Otro", enabled=False)]),
    dict(key="dos", name="Prueba", active=False, about="Vacío", tools=[])]
assert resolve(entries, "uno", "uno:ruta")[1] is option
assert len(filter_catalog(entries, query="rutas")) == 1
for plugin, label in (("Prueba", "uno:ruta"), ("uno", "rutas"), ("uno", "otro"), ("dos", "uno:ruta"),
                      ("uno", "tres:ruta"), ("no existe", "uno:ruta")):
    try:
        resolve(entries, plugin, label)
        raise AssertionError
    except ToolError:
        pass
actions = [dict(ruta=k+" › Abrir", texto="Abrir", complemento=k, activa=True) for k in ("Red Uno", "Red Dos")]
with patch("owen.tools.app_tools.collect_actions", return_value=actions):
    assert plugin_option_intent("", "desde el complemento red, abrir", "")[0] == "ask_info"
print("OK 1 BAD 0")
