"""Con quién se habla en el chat: Owen (el búho, el modelo de siempre) o María (un modelo más grande). Puro, sin QGIS.

El complemento se llama Owen siempre. Lo que cambia con el modelo elegido es el nombre y el logo del chat y de su pestaña.
Para cambiarle el nombre o el logo a María basta con tocar `KNOWN`; su clave («maria») no cambia, porque con ella empiezan
los archivos de su modelo.

Un asistente sólo se puede elegir si el catálogo trae su modelo publicado:

    "assistants": [{"key": "maria", "model": "maria-4b-v1", "desc": "…"}]

y la entrada de ese modelo lleva "assistant": "maria". Sin eso no aparece en ninguna parte. Las versiones del complemento
anteriores a ésta no leen esa lista y siguen con `default_model`, que es siempre el de Owen.
"""

import re
from collections import namedtuple

# logo: archivo de owen/resources (el búho se dibuja solo; los demás llevan su carpeta con las capas del retrato). calls: cómo le habla la gente, sin acentos ni mayúsculas.
Persona = namedtuple("Persona", "key name logo desc calls")

OWEN = Persona("owen", "Owen", "owen.svg", "Ligero y rápido", ("owen",))
KNOWN = {
    "owen": OWEN,
    "maria": Persona("maria", "María", "maria/icono.png", "Más capaz y más lenta", ("maria",)),
}


def offered(catalog):
    """{clave: id de su modelo}, en orden: Owen y los que el catálogo ya publicó."""
    models = {m.get("id"): m for m in catalog.get("models") or [] if isinstance(m, dict)}
    out = {"owen": catalog.get("default_model")}
    extra = catalog.get("assistants")
    for a in extra if isinstance(extra, list) else []:
        key, model = (a.get("key"), a.get("model")) if isinstance(a, dict) else (None, None)
        if key != "owen" and key in KNOWN and (models.get(model) or {}).get("assistant") == key:
            out[key] = model
    return out


def owner(catalog, file):
    """De quién es un archivo de modelo: lo dice su entrada del catálogo o, si ya no está, cómo empieza su nombre."""
    name = file[:-5] if file.endswith(".part") else file
    for m in catalog.get("models") or []:
        if m.get("file") == name:
            return m.get("assistant") if m.get("assistant") in KNOWN else "owen"
    return next((k for k in KNOWN if k != "owen" and name.lower().startswith(k + "-")), "owen")


_NAME = re.compile(r"(?<![\w/\\«“\"'.])Owen(?![\w/\\»”\"'])")
_PLUGIN = re.compile(r"(?:manual|complemento|plugin|complément|manuel|versi[oó]n|version|versão|menú?|carpeta|›|→)"
                     r"(?: (?:de|do|d'|of|for))? $", re.I)


def voice(text, who):
    """Un mensaje escrito para Owen, dicho por `who`. Lo que nombra al complemento (su manual, su versión, sus carpetas)
    y lo que va entre comillas o como código se queda igual."""
    if who.key == "owen" or not text or "Owen" not in text:
        return text
    parts = re.split(r"(```.*?```|`[^`\n]*`)", text, flags=re.S)
    for i in range(0, len(parts), 2):
        part = parts[i]
        parts[i] = _NAME.sub(lambda m, part=part: m.group(0) if _PLUGIN.search(part[:m.start()]) else who.name, part)
    return "".join(parts)


_GREET = r"(?:hola|oye|oiga|hey|ok|hello|hi|ol[aá]|oi|salut|bonjour|buenos d[ií]as|buenas(?: tardes| noches)?)"


def without_call(text, who):
    """«María, descarga la carta…» → «descarga la carta…». Las reglas conocen el nombre de Owen; el de los demás es
    también un nombre de lugar o de persona, así que sólo se quita cuando es claro que se le está hablando."""
    if who.key == "owen" or not text:
        return text
    names = "|".join("".join({"a": "[aá]", "e": "[eé]", "i": "[ií]", "o": "[oó]", "u": "[uú]"}.get(c, re.escape(c))
                             for c in name) for name in who.calls)
    m = re.match(r"\s*[¡¿]?\s*(?P<greet>%s[\s,]+)?(?:%s)(?P<end>\s*[,:;.!]+\s*|\s+|\s*$)" % (_GREET, names), text, re.I)
    if not m:
        return text
    rest, end = text[m.end():], m.group("end")
    if not rest.strip():
        return (m.group("greet") or text).strip(" ,")
    if m.group("greet") or end.strip() or _ORDER.match(rest):
        return rest
    return text


# Sin saludo ni coma («María haz un mapa») sólo se quita si lo que sigue es una orden o una pregunta.
_ORDER = re.compile(r"(?:me |puedes |podr[ií]as |quiero |necesito |ay[uú]dame|haz|hazme|pon|ponle|pinta|crea|calcula|descarga|baja|"
                    r"carga|abre|quita|borra|muestra|mu[eé]strame|busca|selecciona|cu[aá]nt|cu[aá]l|qu[eé] |c[oó]mo |d[oó]nde |"
                    r"dame|dime|recorta|exporta|guarda|cambia|revisa|deshaz)", re.I)
