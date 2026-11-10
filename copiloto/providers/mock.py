"""Proveedor simulado basado en reglas.

Sirve para desarrollar y probar el ciclo completo sin descargar ningún modelo.
Sólo entiende unas pocas órdenes ("pinta X de verde", "acércate a X", "qué capas hay",
"deshaz"), pero habla el mismo protocolo JSON que el modelo real.
"""

import json
import re

from ..core.text import normalize, parse_color
from .base import ModelProvider

_PAINT = re.compile(r"\b(?:pinta|pintar|colorea|colorear|resalta|resaltar|marca|marcar)\s+(?:a\s+|el\s+|la\s+|los\s+|las\s+)?"
                    r"(?P<what>.+?)\s+(?:de|en)\s+(?:color\s+)?(?P<color>#?[\w ]+?)\s*[.!]?$")
_ZOOM = re.compile(r"\b(?:acercate|acerca|zoom|ve|ir|llevame|muestrame|centra)\b(?:\s+(?:a|en|al))?\s+(?:la\s+|el\s+)?(?P<what>.+?)\s*[.!]?$")
_SELECT = re.compile(r"\bselecciona(?:r)?\s+(?:a\s+|el\s+|la\s+)?(?P<what>.+?)\s*[.!]?$")


def _dump(action, message, steps=None):
    data = {"action": action, "message": message}
    if steps is not None:
        data["steps"] = steps
    return json.dumps(data, ensure_ascii=False)


class MockProvider(ModelProvider):
    name = "mock"
    label = "Simulado (sin modelo, para pruebas)"

    def status(self):
        return True, "Modo simulado: sólo órdenes básicas."

    def chat(self, messages, schema=None):
        history = [m for m in messages if m["role"] != "system"]
        last = history[-1]["content"] if history else ""
        if last.startswith("RESULTADOS DE HERRAMIENTAS"):
            return self._after_results(history, last)
        if last.startswith("ERROR DE FORMATO"):
            return _dump("answer", "No pude interpretar la petición.")
        return self._from_request(last)

    # -- interpretación inicial ----------------------------------------------
    def _from_request(self, text):
        n = normalize(text)
        m = _PAINT.search(n)
        if m and parse_color(m.group("color")):
            return _dump("tools", "Busco '%s' en las capas." % m.group("what"),
                         [{"tool": "find_features", "args": {"text": m.group("what")}}])
        if re.search(r"\b(deshaz|deshacer|revierte|revertir)\b", n):
            return _dump("tools", "Restauro el estilo anterior.",
                         [{"tool": "undo_last_change", "args": {}}])
        if re.search(r"\bcapas?\b", n):
            return _dump("tools", "Consulto las capas del proyecto.", [{"tool": "list_layers", "args": {}}])
        for rx in (_ZOOM, _SELECT):
            m = rx.search(n)
            if m:
                return _dump("tools", "Busco '%s'." % m.group("what"),
                             [{"tool": "find_features", "args": {"text": m.group("what")}}])
        return _dump("answer", "Estoy en modo simulado y sólo entiendo órdenes como "
                               "«pinta México de verde», «acércate a Jalisco», «selecciona Oaxaca», "
                               "«qué capas hay» o «deshaz». Configura un modelo local para peticiones libres.")

    # -- tras ejecutar herramientas --------------------------------------------
    def _after_results(self, history, last):
        results = json.loads(last.split("\n", 1)[1]) if "\n" in last else []
        request = next((normalize(m["content"]) for m in reversed(history)
                        if m["role"] == "user" and not m["content"].startswith(("RESULTADOS", "ERROR", "El usuario"))), "")
        if not results:
            return _dump("answer", "No hubo resultados.")
        res = results[-1]
        if not res.get("ok"):
            return _dump("answer", "No se pudo completar: %s" % res.get("error"))
        tool, data = res.get("tool"), res.get("result")
        if tool == "list_layers":
            names = ", ".join(l["name"] for l in data.get("layers", [])) or "ninguna"
            return _dump("answer", "Capas del proyecto: %s." % names)
        if tool == "find_features":
            matches = data.get("matches", [])
            if not matches:
                return _dump("answer", "No encontré coincidencias en las capas vectoriales del proyecto.")
            best = matches[0]
            # Rival = coincidencia casi igual de buena en otra capa o con otro valor
            # (el mismo valor repetido en otro campo de la misma capa no cuenta).
            rivals = [m for m in matches[1:] if m["score"] >= best["score"] - 0.05
                      and (m["layer_id"] != best["layer_id"] or m["value"] != best["value"])]
            if rivals:
                opts = "; ".join("«%s» en %s.%s" % (m["value"], m["layer"], m["field"])
                                 for m in [best] + rivals[:4])
                return _dump("ask", "Encontré varias coincidencias: %s. ¿Cuál quieres?" % opts)
            target = {"layer": best["layer_id"], "field": best["field"], "values": [best["value"]]}
            m = _PAINT.search(request)
            if m:
                args = dict(target, color=m.group("color").strip())
                return _dump("tools", "Pintaré «%s» (%s.%s) de %s." % (
                    best["value"], best["layer"], best["field"], m.group("color").strip()),
                    [{"tool": "color_features", "args": args},
                     {"tool": "zoom_to_features", "args": dict(target)}])
            if _SELECT.search(request):
                return _dump("tools", "Selecciono «%s»." % best["value"],
                             [{"tool": "select_features", "args": dict(target)}])
            return _dump("tools", "Me acerco a «%s»." % best["value"],
                         [{"tool": "zoom_to_features", "args": dict(target)}])
        msgs = [r["result"].get("message") for r in results
                if r.get("ok") and isinstance(r.get("result"), dict) and r["result"].get("message")]
        return _dump("answer", " ".join(msgs) or "Hecho.")
