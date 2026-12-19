from bateria import CTX
from owen.providers.rules import parse_intent

for phrase, mode, minutes in [("área a 5, 10 y 15 minutos caminando desde localidades", "pie", [5, 10, 15]),
                              ("isócrona de 20 minutos en coche", "auto", [20])]:
    kind, plan = parse_intent(phrase, CTX)
    assert kind == "plan", plan
    assert plan["steps"][0] == dict(tool="travel_time_area", args=dict(point="loc", network="car", mode=mode,
                                                                     minutes=minutes)), plan
assert parse_intent("isócronas a pie", "")[0] == "ask_info"
print("OK 5 BAD 0")
