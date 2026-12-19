"""Una solicitud explícita de paquete completo. Nunca por una descarga temática."""
import re
from ..core import marco
from ..core.text import normalize

_REQUEST = re.compile(
    r"^(?:por favor )?(?:(?:baja(?:me)?|descarga(?:me)?|trae(?:me)?) todo (?:lo |los datos )?(?:de|para) |"
    r"(?:(?:prepara|arma|crea|descarga) (?:un |el )?)?(?:paquete|datos) (?:sin conexion|offline) (?:de|para) |"
    r"(?:download (?:everything|all data)|prepare (?:an? )?offline (?:data )?package) (?:for|from|in) |"
    r"(?:baixe tudo (?:de|do)|prepare um pacote offline para|telecharge tout (?:de|du)) )"
    r"(.+?)(?: (?:para trabajar )?sin (?:internet|conexion))?[.?!]*$")


def offline_intent(text, n, context=None):
    m = _REQUEST.fullmatch(n.strip())
    if not m:
        return None
    place = re.sub(r"^(?:el )?estado de (?!mexico$)", "", m.group(1))
    states = marco.states_in(place)
    if not states and not re.search(r"\b(?:paquete|pacote|package|sin conexion|offline)\b", n):
        # «descarga todo lo de F14B24»: sin estado ni palabra de paquete, es otra fuente (INEGI, SGM…).
        return None
    if len(states) != 1:
        return "ask_info", {"message": "¿Para qué estado de México preparo el paquete sin conexión?"}
    key = states[0]
    state = marco.state(key)
    # Evitar que un nombre de municipio, una negación o un filtro active una descarga estatal.
    names = next((aliases for c, _, _, aliases in marco.STATES if c == key), ())
    if place not in {normalize(x) for x in [state["name"], state["short"], *names]}:
        return None
    return "plan", {"message": "Preparo el Marco, cartas de INEGI, estaciones del SMN y CEM de %s. "
                    "El CEM nacional puede superar 9 GB la primera vez." % state["short"],
                    "steps": [{"tool": "prepare_offline_data", "args": {"state": key}}]}


def to_spanish_phrase(text, context=None):
    result = offline_intent(text, normalize(text), context)
    if result and result[0] == "plan":
        return "baja todo lo de " + marco.state(result[1]["steps"][0]["args"]["state"])["short"]
