"""Herramientas generales (una con un parámetro en lugar de varias parecidas) y recetas.

Ver `core/toolset.py`: aquí sólo se registran. Ejecutan las herramientas de siempre, así que se comportan
igual; normalmente el plan ya las cambió por la herramienta vieja antes de ejecutarlas (`toolset.expand`).
"""

from ..core import recipes as _recipes
from ..core import toolset
from .registry import Param, Tool, ToolError


class GeneralTool(Tool):
    """Como Tool, pero acepta el selector con otra grafía («Brasil», «estaciones», «norte») antes del enum."""

    def validate(self, args):
        sel = toolset.GENERAL[self.name]["select"]
        if isinstance(args, dict) and isinstance(args.get(sel), str):
            value = toolset.normalize_selector(self.name, args[sel])
            args = dict(args)
            if value is None:
                args.pop(sel)
            elif value in toolset.GENERAL[self.name]["routes"]:
                args[sel] = value
        return Tool.validate(self, args)


def _params(general):
    return [Param(n, t, d, required=req, default=dflt, enum=enum)
            for n, t, d, req, dflt, enum in toolset.GENERAL[general]["params"]]


def register(qtools):
    reg = qtools.registry

    def dispatcher(general):
        def run(**clean):
            try:
                routes = toolset.route(general, clean)
                value = toolset.normalize_selector(general, clean.get(toolset.GENERAL[general]["select"]))
                calls = [(old, toolset.check_params(old, legacy, {p.name for p in reg.get(old).params},
                                                     general, value)) for old, legacy in routes]
            except toolset.RouteError as exc:
                raise ToolError(str(exc))
            if len(calls) == 1:
                return reg.execute(*calls[0])
            out, lines = {}, []
            for old, legacy in calls:          # list_downloads sin fuente: todas, sin fallar por una
                try:
                    res = reg.execute(old, legacy)
                except ToolError as exc:
                    res = {"message": str(exc)}
                out[old] = res
                msg = res.get("message") if isinstance(res, dict) else None
                if msg:
                    lines.append(msg)
            out["message"] = "\n".join(lines)
            return out
        return run

    for general, spec in toolset.GENERAL.items():
        reg.register(GeneralTool(general, spec["description"], _params(general), spec["risk"], dispatcher(general)))

    @reg.tool("list_recipes",
              "Recetas guardadas: flujos de varios pasos que se hacen con run_recipe (nombre, qué hacen y qué "
              "necesitan).", [])
    def list_recipes():
        cat = _recipes.catalog()
        return {"recipes": cat, "message": "Recetas: " + "; ".join("%s (%s)" % (r["name"], r["title"]) for r in cat)}

    @reg.tool("run_recipe",
              "Ejecuta una receta (flujo de varios pasos guardado): pendientes_carta, sombreado_carta, "
              "mapa_base_carta (codes = clave de INEGI), geologia_carta (clave del SGM), clima_estacion (clave de "
              "estación), practica_alumnos (text = título del layout), curvas_de_mde (layer = MDE; "
              "options.interval). list_recipes da la lista completa.",
              [Param("name", "string", "nombre de la receta"),
               Param("codes", "array", "claves (carta, hoja o estación)", required=False),
               Param("layer", "string", "capa", required=False),
               Param("text", "string", "título o texto", required=False),
               Param("options", "object", "otros valores de la receta, p. ej. {\"interval\": 10}", required=False)],
              risk="edit")
    def run_recipe(name, codes=None, layer=None, text=None, options=None):
        try:
            steps = _recipes.expand(name, codes, layer, text, options)
        except _recipes.RecipeError as exc:
            raise ToolError(str(exc))
        done = []
        for s in steps:                       # normalmente el plan ya la desarmó; esto es por si acaso
            res = reg.execute(s["tool"], s["args"])
            msg = res.get("message") if isinstance(res, dict) else None
            done.append("%s: %s" % (s["tool"], msg or "listo"))
        return {"message": "\n".join(done)}

    from . import procedure_tools
    procedure_tools.register(qtools)
