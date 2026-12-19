"""Fuente de datos: Marco Geoestadístico de INEGI (estados, municipios, localidades, AGEB) y su carga al mapa.

- download_marco_geo: estados y/o municipios (y localidades, AGEB, manzanas…) de cualquier estado, o de todo el país,
  siempre de la edición más reciente que INEGI tenga publicada (core/marco.latest la busca cada vez). Si ya está
  descargada esa edición, no se vuelve a bajar: sólo se cargan las capas.
- list_marco_downloads: qué estados ya están en la carpeta.
"""

import os
import time

from .registry import Param, ToolError


def _root():
    from .source_tools import ask_download_dir
    root = ask_download_dir()
    if not root:
        raise ToolError("No descargué nada: falta elegir la carpeta de descargas.")
    return os.path.normpath(root)


def _style(lyr, level):
    """Polígonos sin relleno (se ve lo de abajo): estados con borde grueso, municipios delgado."""
    from qgis.core import QgsFillSymbol, QgsSingleSymbolRenderer
    try:
        if lyr.geometryType() != 2 and str(lyr.geometryType()).split(".")[-1] != "Polygon":
            return
    except Exception:  # noqa: BLE001
        return
    props = {"estados": {"color": "0,0,0,0", "outline_color": "60,60,60,255", "outline_width": "0.6"},
             "municipios": {"color": "0,0,0,0", "outline_color": "110,110,110,255", "outline_width": "0.26"},
             "ageb": {"color": "0,0,0,0", "outline_color": "150,120,90,255", "outline_width": "0.2"},
             "localidades": {"color": "230,200,160,120", "outline_color": "160,110,60,255", "outline_width": "0.2"},
             "manzanas": {"color": "235,225,210,160", "outline_color": "170,150,120,255",
                          "outline_width": "0.1"}}.get(level)
    if props:
        lyr.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(props)))


def load_items(items, qtools=None):
    """items = [(shp, nombre, nivel)] → capas sueltas arriba de la lista, sin duplicar (mismo nombre y archivo)."""
    from qgis.core import QgsProject, QgsVectorLayer
    proj = QgsProject.instance()
    tree = proj.layerTreeRoot()
    loaded, bad = [], []
    pos = 0
    for shp, name, level in items:
        old = [n for n in tree.findLayers() if n.name() == name and n.layer() is not None and
               os.path.normcase(n.layer().source().split("|")[0]) == os.path.normcase(shp)]
        if old:
            loaded.append((old[0].layerId(), name, False))
            continue
        lyr = QgsVectorLayer(shp, name, "ogr")
        if not lyr.isValid():
            bad.append(name)
            continue
        if not lyr.crs().authid() and "ITRF2008 / LCC" in lyr.crs().description():
            from qgis.core import QgsCoordinateReferenceSystem
            lyr.setCrs(QgsCoordinateReferenceSystem("EPSG:6372"))     # el .prj del Marco es la LCC de INEGI
        _style(lyr, level)
        proj.addMapLayer(lyr, False)
        tree.insertLayer(pos, lyr)
        pos += 1
        if qtools is not None:
            lid = lyr.id()
            qtools._push_undo("capa '%s'" % name, lambda lid=lid: QgsProject.instance().removeMapLayer(lid))
        loaded.append((lyr.id(), name, True))
    return loaded, bad


def register(qtools):
    from . import offline_tools
    offline_tools.register(qtools)
    reg = qtools.registry

    def _states(states):
        from ..core import marco
        if not states:
            return []
        if isinstance(states, str):
            states = [states]
        out, unknown = [], []
        for s in states:
            s = str(s).strip()
            if not s:
                continue
            found = [s.zfill(2)] if s.isdigit() and marco.state(s) else marco.states_in(s)
            if found:
                out += [c for c in found if c not in out]
            elif marco.plain(s) in ("mexico", "nacional", "todo el pais", "pais", "republica mexicana", "00",
                                    "national", "country", "pais inteiro", "tout le pays"):
                out.append("00")
            else:
                unknown.append(s)
        if unknown and not out:
            raise ToolError("No reconozco el estado «%s». Escríbelo como en el mapa (p. ej. «Nuevo León», "
                            "«Estado de México», «CDMX»)." % ", ".join(unknown))
        return out

    def _levels(levels):
        from ..core import marco
        if not levels:
            return []
        if isinstance(levels, str):
            levels = [levels]
        out = []
        for lv in levels:
            key = marco.plain(lv)
            got = [key] if key in marco.LEVELS else marco.levels_in(lv)
            if not got and key in ("todo", "todas", "all", "tudo", "tout"):
                got = ["estados", "municipios", "localidades", "rurales", "ageb"]
            out += [g for g in got if g not in out]
        return out

    @reg.tool("download_marco_geo",
              "Descarga de INEGI el Marco Geoestadístico (la división en estados y municipios que usa el censo) de "
              "la edición MÁS RECIENTE publicada, y carga al mapa los niveles pedidos: estados, municipios, "
              "localidades, localidades rurales (puntos), AGEB, manzanas o ejes viales. Por estado (cualquiera de "
              "los 32, por nombre o clave) o de todo el país (estados, municipios, localidades y AGEB). Si ya está descargada esa "
              "edición no la vuelve a bajar. Queda en «INEGI_Marco_Geoestadistico/<edición>/<CVE>_<Estado>».",
              [Param("states", "array", "estados por nombre o clave («Tamaulipas», «Nuevo León», «28»); vacío o "
                                        "«México» = todo el país", required=False),
               Param("levels", "array", "qué capas: estados, municipios, localidades, rurales, ageb, manzanas, ejes",
                     required=False, default=["municipios"]),
               Param("load", "boolean", "cargarlas al mapa", required=False, default=True)],
              risk="read",
              aliases={"estado": "states", "estados": "states", "state": "states", "entidad": "states",
                       "entidades": "states", "niveles": "levels", "nivel": "levels", "capas": "levels",
                       "what": "levels", "level": "levels", "layers": "levels", "cargar": "load"})
    def download_marco_geo(states=None, levels=None, load=True):
        from ..core import marco
        from . import background
        from .source_tools import _in_thread
        cves = _states(states)
        lv = _levels(levels) or (["estados"] if not cves or cves == ["00"] else ["municipios"])
        if not cves:
            cves = ["00"]
        national_only = [l for l in lv if l in ("manzanas", "ejes")]
        if "00" in cves and national_only:
            raise ToolError("De todo el país no vienen manzanas ni ejes viales (el Marco nacional completo pesa ~3 GB). "
                            "Dime de qué estado quieres %s." % ", ".join(marco.LEVELS[l][1].lower()
                                                                        for l in national_only))
        root = _root()
        t0 = time.time()
        background._notify(2, "Busco en INEGI la edición más reciente del Marco Geoestadístico…")
        offline = ""
        try:
            edition = _in_thread(lambda: marco.latest())
        except marco.inegi.InegiError as exc:
            edition = None
            offline = str(exc)
        have = {d["cve"]: d for d in marco.downloaded(root)}
        lines, loaded_ids, errors, folders = [], [], [], {}
        for k, cve in enumerate(cves):
            name = "todo el país" if cve == "00" else marco.state(cve)["short"]
            if edition is None:
                if cve in have:
                    folders[cve] = (have[cve]["folder"], have[cve]["title"], True)
                    continue
                errors.append("%s: no pude consultar INEGI (%s)." % (name, offline))
                continue
            mb = (edition["files"].get(cve) or {}).get("mb")
            base, span = 5 + 85.0 * k / len(cves), 85.0 / len(cves)

            def prog(got, total, base=base, span=span, name=name):
                background._notify(base + span * (got / float(total) if total else 0.5),
                                   "Bajo el Marco Geoestadístico de %s (%.0f de %s MB)…" % (
                                       name, got / 1048576.0, "%.0f" % (total / 1048576.0) if total else "?"))
            background._notify(base, "Bajo el Marco Geoestadístico de %s%s…" % (
                name, (" (%.0f MB)" % mb) if mb else ""))
            try:
                res = _in_thread(lambda cve=cve, prog=prog: marco.download(
                    edition, cve, root, progress=prog, cancelled=background.cancel_requested))
            except marco.inegi.Cancelled:
                errors.append("Detenido antes de terminar %s." % name)
                break
            except (marco.inegi.InegiError, OSError) as exc:
                if cve in have:
                    folders[cve] = (have[cve]["folder"], have[cve]["title"], True)
                    errors.append("%s: no pude bajar la edición nueva (%s); uso la que ya tenías." % (name, exc))
                else:
                    errors.append("%s: %s" % (name, exc))
                continue
            folders[cve] = (res["folder"], edition["title"], res["already"])
        items, missing = [], []
        for cve, (folder, title, already) in folders.items():
            sname = "México" if cve == "00" else marco.state(cve)["short"]
            for level in lv:
                shp = marco.layer_file(folder, cve, level)
                if shp:
                    label = "Estado" if level == "estados" and cve != "00" else marco.LEVELS[level][1]
                    items.append((shp, "%s de %s" % (label, sname), level))
                else:
                    missing.append("%s de %s" % (marco.LEVELS[level][1].lower(), sname))
        loaded = []
        if str(load).lower() not in ("false", "0", "no") and items:
            order = {k: i for i, k in enumerate(marco.ORDER)}
            items.sort(key=lambda it: order.get(it[2], 99))
            loaded, bad = load_items(items, qtools)
            missing += bad
            loaded_ids = [i for i, _n, _new in loaded]
        if not folders:
            raise ToolError(" ".join(errors) or "No pude bajar el Marco Geoestadístico.")
        if edition is not None:
            lines.append("Marco Geoestadístico de INEGI, edición más reciente: **%s** (publicada %s)." % (
                edition["title"], edition["published"] or edition["edition"]))
        else:
            lines.append("No pude consultar INEGI; usé lo que ya tenías descargado.")
        for cve, (folder, title, already) in folders.items():
            sname = "todo el país" if cve == "00" else marco.state(cve)["short"]
            lines.append("- %s: %s — %s" % (sname, "ya estaba descargado" if already else "descargado", folder))
        if loaded:
            lines.append("Capas en el mapa: %s." % ", ".join("«%s»%s" % (n, "" if new else " (ya estaba)")
                                                             for _i, n, new in loaded))
        if missing:
            lines.append("No encontré: %s." % ", ".join(missing))
        lines += ["- " + e for e in errors]
        if edition is not None:
            lines.append("Ficha en INEGI: %s" % edition["page_url"])
        return {"message": "\n".join(lines), "layers": loaded_ids, "edition": edition and edition["title"],
                "folders": [f for f, _t, _a in folders.values()], "seconds": round(time.time() - t0, 1)}

    @reg.tool("list_marco_downloads",
              "Lista los estados del Marco Geoestadístico de INEGI que ya están en la carpeta de descargas y su "
              "edición.", [], risk="read")
    def list_marco_downloads():
        from ..core import marco, settings
        root = settings.download_dir()
        got = marco.downloaded(root) if root else []
        if not got:
            return {"message": "Todavía no hay Marco Geoestadístico en tu carpeta de descargas. Pídeme, p. ej., "
                               "«descarga los municipios de Jalisco».", "states": []}
        lines = ["Marco Geoestadístico descargado (%s):" % os.path.join(root, marco.FOLDER), ""]
        lines += ["- **%s** — %s" % (d["name"], d["title"]) for d in got]
        return {"message": "\n".join(lines), "states": [d["cve"] for d in got]}

    return reg
