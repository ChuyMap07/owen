"""Preguntas de descubrimiento y órdenes explícitas para una opción de complemento."""
import re

from .course_layers import _ask, _plan

PLUGIN = r"(?:complemento|plugin|extension)"


def plugin_intent(text, n, context=None):
    n = n.strip("¿?¡!. ")
    if not re.search(r"\b" + PLUGIN + r"s?\b", n):
        return None
    args = {}
    use = re.fullmatch(r"(?:usa|utiliza|abre|ejecuta|use|open|utilise|ouvre) (?:el |o |le |the )?" + PLUGIN +
                       r" (.+?) (?:para|to|pour|:)\s*(.+)", n)
    if not use:
        use = re.fullmatch(r"(?:abre|usa|ejecuta|open|use|ouvre) (?:el |the )?" + PLUGIN + r" (.+?):\s*(.+)", n)
    if use:
        plugin, option = (v.strip(' «»"') for v in use.groups())
        if not plugin or not option:
            return _ask("Indica el complemento y una opción concreta.")
        return _plan("Revisaré la opción «%s» de %s. Si es una acción de menú puede ejecutarse de inmediato."
                     % (option, plugin), [{"tool": "open_plugin_tool", "args": dict(plugin=plugin, option=option)}])
    about = re.fullmatch(r"(?:que (?:puede )?ha(?:ce|cer)|para que sirve|que opciones tiene|describe|explora|"
                         r"what does|explore|decris|o que faz) (?:el |o |le |the )?" + PLUGIN + r" (.+?)(?: do)?", n)
    search = re.fullmatch(r"(?:que |cuales de mis |busca |buscar |mis |what |find |quais |quels )?" + PLUGIN +
                          r"s? (?:instalados? )?(?:para|pueden|sirven para|for|pour) (.+)", n)
    if about:
        args["plugin"] = about[1].strip(' «»"')
    elif search:
        args["query"] = search[1].strip(' «»"')
    elif not re.fullmatch(r"(?:(?:que|cuales|lista|listar|ver|muestra|muestrame|explora|list|show|what|"
                          r"mostra|liste) )?(?:(?:son |tengo )?(?:mis|los|my|meus|mes|installed) )?" +
                          PLUGIN + r"s(?: (?:de qgis|tengo|hay|instalados|activos|inactivos|instales|do i have|installed))*", n):
        return None
    if not args and n.endswith((" activos", " inactivos")):
        args["active"] = n.endswith(" activos")
    return _plan("Consulto los complementos instalados y sus opciones en QGIS.",
                 [{"tool": "list_plugins", "args": args}])
