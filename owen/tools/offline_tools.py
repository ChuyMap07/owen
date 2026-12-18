"""Descargas para trabajo sin red. Reutiliza los límites, cachés y reintentos de cada fuente."""
from ..core import inegi, marco, smn
from .registry import Param, ToolError


def prepare(reg, state, notify, cancelled):
    codes = [str(state).zfill(2)] if str(state).isdigit() else marco.states_in(state)
    if len(codes) != 1 or not marco.state(codes[0]) or codes[0] == "00":
        raise ToolError("Indica un solo estado de México para el paquete sin conexión.")
    key = codes[0]
    label = marco.state(key)["short"]
    counts = {"cartas": 0, "estaciones": 0, "recortes": 0}
    errors, folders, layers = [], [], []

    def call(name, **args):
        if cancelled():
            return {}
        try:
            res = reg.execute(name, args)
        except ToolError as exc:
            errors.append(str(exc))
            return {}
        for item in res.get("errors", []):
            errors.append("%s · %s" % (item.get("code") or item.get("station"), item["error"]))
        for path in res.get("folders", []) + res.get("files", []) + [res.get("folder")]:
            if path and path not in folders:
                folders.append(path)
        layers.extend(res.get("layers", []))
        return res

    def batches(items, size, tool, param, field, title, start, span):
        for i in range(0, len(items), size):
            if cancelled():
                break
            notify(start + span * i / len(items), "%s · %s %d/%d" % (label, title, i+1, len(items)))
            group = items[i:i+size]
            result = call(tool, **{param: group})
            done = len(result.get(field, []))
            counts[title] += done
            if result and done != len(group) and not result.get("errors") and not cancelled():
                errors.append("%s, lote desde %d. Se obtuvieron %d de %d." % (title, i+1, done, len(group)))

    notify(0, "Marco Geoestadístico · " + label)
    boundary = call("download_marco_geo", states=[key], levels=["estados"], load=True)
    if not layers and not cancelled():
        raise ToolError("\n".join(errors) or "No se encontró el contorno estatal del Marco.")
    if layers:
        area = boundary["layers"][0]
        charts = call("inegi_charts_for_area", area=area).get("codes", [])
        batches(charts, inegi.MAX_CHARTS, "download_inegi_charts", "codes", "charts", "cartas", 5, 35)
        if not cancelled():
            notify(40, "Estaciones del SMN · " + label)
            call("download_smn_stations")
            stations = call("smn_stations_for_area", area=area).get("stations", [])
            batches(stations, smn.MAX_STATIONS, "download_smn_data", "stations", "stations", "estaciones", 42, 33)
        if not cancelled():
            notify(75, "Continuo de Elevaciones Mexicano · " + label)
            counts["recortes"] = len(call("download_cem", state=key, load=False).get("files", []))
    status = "Detenido" if cancelled() else "Parcial" if errors or not all(counts.values()) else "Completo"
    lines = ["%s · %s" % (label, status), "Marco Geoestadístico · %d capa(s)" % len(layers),
             "INEGI · %d cartas | SMN · %d estaciones | CEM · %d recortes" % tuple(counts.values())]
    lines += folders + errors[:8]
    if len(errors) > 8:
        lines.append("Otros errores · %d" % (len(errors)-8))
    if not cancelled():
        notify(100, lines[0])
    return {"message": "\n".join(lines), "layers": layers, "counts": counts, "paths": folders,
            "errors": errors, "cancelled": bool(cancelled())}


def register(qtools):
    @qtools.registry.tool("prepare_offline_data",
                          "Prepara Marco, cartas INEGI, datos de estaciones SMN y recorte CEM de un estado. "
                          "La primera descarga del CEM nacional puede superar 9 GB.",
                          [Param("state", "string", "nombre o clave del estado")], risk="edit",
                          aliases={"estado": "state"})
    def prepare_offline_data(state):
        from . import background
        return prepare(qtools.registry, state, background._notify, background.cancel_requested)
