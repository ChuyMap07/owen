"""Corre el examen: cada pregunta pasa por el chat REAL de Owen (ChatDock) en un QGIS sin pantalla.

    python examen/correr.py owen  --salida /tmp/r_owen --modelo owen.gguf --motor llama-server
    python examen/correr.py plan  --salida /tmp/r_opus            # contesta otro modelo por archivos (ver LEEME)
    python examen/correr.py reglas --salida /tmp/r_reglas         # sólo las reglas, sin modelo

Cada pregunta corre en un proceso aparte, con el proyecto recién hecho. Se califica el RESULTADO (capa, estilo,
selección, archivo o cifra), no el camino. Las descargas no salen a Internet: se anota qué se pidió bajar.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
WAIT = 420            # segundos por turno
PORT = 18732

# Herramientas que salen a Internet: aquí sólo se anota la llamada.
ONLINE = re.compile(r"^(?:download_|show_smn|show_inegi|show_sgm|search_zone|search_open|connect_data|geocode|reverse_geocode|find_nearby|"
                    r"make_population_map|site_study|design_route|add_basemap|municipal_atlas|satellite_change|prepare_offline|"
                    r"make_climate_maps|install_)")


class Evidence:
    """Lo que quedó después de la última petición."""

    def __init__(self):
        self.calls, self.confirms, self.answer, self.seen, self.turns = [], 0, "", "", []
        self.asked = False

    # --- texto
    def says(self, *patterns):
        from owen.core.text import normalize
        text = normalize(self.seen)
        return all(re.search(p, text) for p in patterns)

    def final(self, *patterns):
        from owen.core.text import normalize
        text = normalize(self.answer)
        return all(re.search(p, text) for p in patterns)

    def numbers(self, text=None):
        out = []
        for raw in re.findall(r"(?<![\w.,])-?\d[\d,.\u202f\u00a0]*(?: \d{3}(?!\d))*", self.seen if text is None else text):
            raw = re.sub(r"[\s\u202f\u00a0]", "", raw).rstrip(".,")
            tries = {raw.replace(",", ""), raw.replace(".", "").replace(",", ".")}
            if re.fullmatch(r"-?\d{1,3}([.,]\d{3})+", raw):
                tries.add(re.sub(r"[.,]", "", raw))
            for t in tries:
                try:
                    out.append(float(t))
                except ValueError:
                    pass
        return out

    def num(self, value, tol=0.01):
        """¿Se dice esa cifra? `tol` relativa (o 0.5 de redondeo si la cifra es entera)."""
        room = max(abs(value) * tol, 0.0 if float(value).is_integer() and tol == 0 else 1e-9)
        return any(abs(n - value) <= room for n in self.numbers())

    # --- llamadas
    def ran(self, *names):
        return any(c["tool"] in names and c["ok"] for c in self.calls)

    def asked_for(self, names, **want):
        """¿Se pidió esa descarga con esos datos? Compara sin acentos y dentro de listas."""
        from owen.core.text import normalize
        names = (names,) if isinstance(names, str) else names
        for c in self.calls:
            if c["tool"] in names and all(re.search(p, normalize(json.dumps(c["args"].get(k), ensure_ascii=False)))
                                          for k, p in want.items()):
                return True
        return False


def child(args):
    from unittest.mock import patch
    from qgis.core import QgsApplication, QgsProject
    app = QgsApplication([], True)
    app.initQgis()
    from qgis.gui import QgsMapCanvas
    from qgis.PyQt.QtCore import Qt
    from qgis.PyQt.QtWidgets import QMainWindow
    sys.path.append(str(Path(QgsApplication.pkgDataPath()) / "python" / "plugins"))
    from processing.core.Processing import Processing
    Processing.initialize()
    from examen import datos, preguntas
    from owen.core import i18n, settings, share
    from owen.providers import llamacpp
    from owen.providers.hybrid import HybridProvider
    from owen.providers.rules import RulesProvider
    from owen.tools.qgis_tools import QgisTools
    q = next(p for p in preguntas.PREGUNTAS if p.id == args.uno)
    work = Path(args.trabajo)
    folder = work / "datos"
    datos.build(str(folder))
    refs = work / "ref"
    datos.build(str(refs))
    (work / "perfil").mkdir()
    (work / "descargas").mkdir()
    i18n._STATE["lang"] = "es"

    class Iface:
        def __init__(self):
            self.window = QMainWindow()
            self.canvas = QgsMapCanvas(self.window)
            self.window.setCentralWidget(self.canvas)
            self.window.resize(1300, 900)
            self.active = None

        def mapCanvas(self):
            return self.canvas

        def mapCanvases(self):
            return [self.canvas]

        def activeLayer(self):
            return self.active

        def setActiveLayer(self, layer):
            self.active = layer
            return True

        def mainWindow(self):
            return self.window

        def addDockWidget(self, area, dock):
            self.window.addDockWidget(area, dock)

        def removeDockWidget(self, dock):
            self.window.removeDockWidget(dock)

        def __getattr__(self, name):              # abrir ventanas y tablas no hace nada aquí
            if name.startswith("_"):
                raise AttributeError(name)
            return lambda *a, **k: None

    class Engine:
        """Instalador mínimo: el modelo ya está servido por `llama-server`."""
        def model(self, _id):
            return {"name": "Owen", "ctx": 8192}

        def runtime_installed(self):
            return True

        def model_installed(self, _id):
            return True

        def server_path(self):
            return args.motor

        def model_path(self, _id):
            return args.modelo

    class Files:
        """Un modelo que contesta por archivos: guarda lo que ve y lee la respuesta <pregunta>.<n>.txt."""
        name = label = "archivos"
        max_tokens, ctx = 2000, 32768

        def __init__(self):
            self.n = 0

        def status(self):
            return True, "listo"

        def shutdown(self):
            pass

        def chat(self, messages, schema=None):
            self.n += 1
            base = Path(args.salida) / "dialogos"
            base.mkdir(exist_ok=True)
            (base / ("%s.%d.json" % (q.id, self.n))).write_text(json.dumps(messages, ensure_ascii=False, indent=1), "utf-8")
            source, key = Path(args.respuestas), "%s.%d" % (q.id, self.n)
            if source.is_file():                      # todas en un JSON: {"001.1": {...}}
                found = json.loads(source.read_text("utf-8")).get(key)
                text = json.dumps(found, ensure_ascii=False) if found else None
            else:                                     # o un archivo por respuesta: 001.1.txt
                path = source / (key + ".txt")
                text = path.read_text("utf-8") if path.exists() else None
            if text is None:
                state["pending"] = self.n
                return json.dumps({"action": "answer", "message": "(falta la respuesta %d)" % self.n})
            return text

    class Direct(HybridProvider):
        """Sin reglas: todo lo decide el modelo que contesta por archivos."""
        def chat(self, messages, schema=None):
            self.last_plan, self.last_route = None, "model"
            return self.model.chat(messages, schema)

    state = {"pending": 0}
    project = QgsProject.instance()
    layers = datos.load(str(folder), project)
    iface = Iface()
    iface.canvas.setLayers(list(reversed(list(layers.values()))))
    iface.canvas.setDestinationCrs(project.crs())
    iface.canvas.zoomToFullExtent()
    llamacpp.SERVER.ensure = lambda *a, **k: PORT
    ev = Evidence()
    settings.set_("download_dir", str(work / "descargas"))
    settings.set_("tool_api", "2")
    settings.set_("prewarm", "false")
    settings.set_("glide", "false")
    settings.set_("mascot", "false")
    rules = RulesProvider()
    make = {"owen": lambda: HybridProvider(rules, llamacpp.LlamaCppProvider(Engine(), "owen", str(work))),
            "modelo": lambda: Direct(rules, llamacpp.LlamaCppProvider(Engine(), "owen", str(work))),
            "reglas": lambda: HybridProvider(rules, None), "plan": lambda: Direct(rules, Files())}[args.quien]
    result = {"id": q.id, "ok": False, "nota": "", "turnos": []}

    def pump(seconds=0.1):
        end = time.time() + seconds
        while time.time() < end:
            app.processEvents()
            time.sleep(0.004)

    with patch.object(settings, "data_dir", return_value=str(work / "perfil")), patch.object(settings, "make_provider", side_effect=make), \
            patch.object(share, "flush_async"), patch.object(share, "send", create=True):
        from owen.ui.chat_dock import ChatDock
        tools = QgisTools(iface)
        reg = tools.registry
        real, depth = reg.execute, [0]

        def real_paths(v):
            """La petición dice D:/Examen, como en Windows; aquí esa carpeta es la de los datos de la pregunta."""
            if isinstance(v, str):
                return re.sub(r"(?i)d:[/\\\\]+examen(?![\\w])", lambda _m: str(folder), v)
            if isinstance(v, dict):
                return {k: real_paths(x) for k, x in v.items()}
            return [real_paths(x) for x in v] if isinstance(v, list) else v

        def execute(name, a=None):
            a = real_paths(a)
            entry = {"tool": name, "args": dict(a or {}), "ok": True}
            if not depth[0]:
                ev.calls.append(entry)
            if ONLINE.match(name):
                entry["simulada"] = True
                return {"message": "Descarga simulada en el examen: quedó pedida con %s." % json.dumps(a or {}, ensure_ascii=False)}
            depth[0] += 1
            try:
                out = real(name, a)
                entry["mensaje"] = str(out.get("message", ""))[:1500] if isinstance(out, dict) else str(out)[:1500]
                entry["salida"] = json.dumps(out, ensure_ascii=False, default=str)[:3000]
                return out
            except Exception as exc:
                entry.update(ok=False, error=str(exc)[:500])
                raise
            finally:
                depth[0] -= 1

        reg.execute = execute
        dock = ChatDock(iface, tools, lambda: None)
        notes, note = [], dock._note
        dock._note = lambda text, *a: (notes.append(str(text)), note(text, *a))[1]      # avisos y errores del chat
        for w in (dock, iface.window):
            w.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
            w.show()
        pump()
        env = {"tools": tools, "project": project, "iface": iface, "folder": str(folder), "layers": layers, "ev": ev}
        if q.antes:
            q.antes(env)
            ev.calls.clear()
        for k, text in enumerate(list(q.previas) + [q.texto]):
            text = text.replace("{dir}", "D:/Examen")
            last = k == len(q.previas)
            if last:
                ev.calls.clear()
                ev.confirms = 0
                ev.known = set(project.mapLayers())
                ev.layouts = {x.name() for x in project.layoutManager().printLayouts()}
                if q.foto:
                    ev.photo = q.foto(env)
            start = len(dock.agent.messages)
            notes.clear()
            t0 = time.time()
            dock._send_text(text)
            while time.time() - t0 < WAIT:
                pump(0.05)
                if dock._pending is not None:
                    ev.confirms += 1
                    dock._confirm_plan()
                elif not dock.busy and dock._worker is None and dock._exec is None:
                    pump(0.1)
                    if not dock.busy and dock._pending is None:
                        break
            else:
                result["nota"] = "tardó demasiado"
                dock.stop()
                pump(1)
            said, action = [], ""
            for m in dock.agent.messages[start:]:
                if m["role"] == "assistant":
                    try:
                        data = json.loads(m["content"])
                    except ValueError:
                        continue
                    if data.get("action") in ("answer", "ask"):
                        action = data["action"]
                        said = [data.get("message") or ""]
            ev.answer = "\n".join(said)
            ev.asked = action == "ask"
            shown = [c.get("mensaje", "") for c in ev.calls if c["ok"]]
            ev.seen = "\n".join([ev.answer] + shown[-1:])
            result["turnos"].append({"texto": text, "segundos": round(time.time() - t0, 1), "accion": action, "respuesta": ev.answer, "avisos": list(notes),
                                     "ruta": getattr(dock.provider, "last_route", None),
                                     "llamadas": [{k2: v for k2, v in c.items() if k2 != "salida"} for c in ev.calls]})
        ev.new = [lay for i, lay in project.mapLayers().items() if i not in ev.known and not lay.customProperty("owen_ubicacion")]
        ev.new_layouts = [x for x in project.layoutManager().printLayouts() if x.name() not in ev.layouts]
        ref = datos.load(str(refs))
        result["pendiente"] = state["pending"]
        try:
            got = q.revisa(ev, env, ref)
            ok, note = got if isinstance(got, tuple) else (got, "")
            ok = ok and not state["pending"]
            result.update(ok=bool(ok), nota=result["nota"] or str(note))
        except Exception as exc:  # noqa: BLE001 - lo que se esperaba no está
            result["nota"] = "no se encontró lo pedido: %r" % exc
        result["capas_nuevas"] = [x.name() for x in ev.new]
    out = Path(args.salida) / ("%s.json" % q.id)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str), "utf-8")
    sys.stdout.flush()
    os._exit(0)


def serve(args):
    """El motor con el modelo, una sola vez para todo el examen."""
    here = os.path.dirname(os.path.abspath(args.motor))
    env = dict(os.environ, LD_LIBRARY_PATH=here)
    cmd = [args.motor, "-m", args.modelo, "--host", "127.0.0.1", "--port", str(PORT), "-c", "8192", "-t", str(args.hilos), "--no-webui",
           "--parallel", "1", "--reasoning-budget", "0", "--cache-reuse", "256", "--cache-ram", "1024"]
    proc = subprocess.Popen(cmd, stdout=open(Path(args.salida) / "motor.log", "w"), stderr=subprocess.STDOUT, env=env)
    for _ in range(240):
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open("http://127.0.0.1:%d/health" % PORT, timeout=2) as r:
                if r.status == 200:
                    return proc
        except OSError:
            time.sleep(0.5)
    raise SystemExit("El motor no arrancó: revisa motor.log")


def run_one(args, qid):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        env = dict(os.environ, QGIS_CUSTOM_CONFIG_PATH=os.path.join(tmp, "cfg"), HOME=tmp, PYTHONPATH=str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", ""))
        if os.name == "nt":
            env.update(APPDATA=tmp, LOCALAPPDATA=tmp)
        cmd = [sys.executable, str(Path(__file__).resolve()), args.quien, "--uno", qid, "--trabajo", tmp, "--salida", args.salida,
               "--modelo", args.modelo, "--motor", args.motor, "--respuestas", args.respuestas]
        if args.variantes:
            cmd.append("--variantes")
        log = open(Path(args.salida) / ("%s.log" % qid), "w")
        try:
            code = subprocess.run(cmd, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=WAIT * 3).returncode
        except subprocess.TimeoutExpired:
            code = "tiempo"
    path = Path(args.salida) / ("%s.json" % qid)
    if code != 0 or not path.exists():
        path.write_text(json.dumps({"id": qid, "ok": False, "nota": "QGIS se cerró (%s)" % code, "turnos": []}), "utf-8")
    r = json.loads(path.read_text("utf-8"))
    print("%s %-4s %5.0f s  %s" % ("BIEN" if r["ok"] else "mal ", qid, sum(t["segundos"] for t in r["turnos"]), r["nota"][:150]), flush=True)
    return r


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("quien", choices=["owen", "modelo", "reglas", "plan"])
    p.add_argument("--salida", required=True)
    p.add_argument("--modelo", default="")
    p.add_argument("--motor", default="")
    p.add_argument("--respuestas", default="")
    p.add_argument("--solo", default="", help="ids separados por comas")
    p.add_argument("--faltan", action="store_true", help="sólo las que no tienen resultado")
    p.add_argument("--procesos", type=int, default=1)
    p.add_argument("--hilos", type=int, default=os.cpu_count() or 4)
    p.add_argument("--variantes", action="store_true", help="robustez en 1000 variantes, sin mezclar con el examen oficial")
    p.add_argument("--uno")
    p.add_argument("--trabajo")
    args = p.parse_args()
    if args.variantes:
        from examen.variantes import install
        install()
    if args.uno:
        return child(args)
    from concurrent.futures import ThreadPoolExecutor
    from examen import informe, preguntas
    args.salida = os.path.abspath(args.salida)
    args.respuestas = os.path.abspath(args.respuestas) if args.respuestas else args.salida
    os.makedirs(args.salida, exist_ok=True)
    wanted = set(filter(None, args.solo.split(",")))
    ids = [q.id for q in preguntas.PREGUNTAS if not wanted or q.id in wanted]
    if args.faltan:
        ids = [i for i in ids if not (Path(args.salida) / ("%s.json" % i)).exists()]
    engine = serve(args) if args.quien in ("owen", "modelo") else None
    try:
        with ThreadPoolExecutor(1 if engine else args.procesos) as pool:
            list(pool.map(lambda i: run_one(args, i), ids))
    finally:
        if engine:
            engine.terminate()
    if args.variantes:
        data = informe.leer(args.salida)
        for group, cases in preguntas.GRUPOS.items():
            done = [data[q.id] for q in cases if q.id in data]
            print(group, sum(r["ok"] for r in done), "/", len(done))
        print("TOTAL", sum(r["ok"] for r in data.values()), "/", len(data), "ejecutadas de 1000")
    else:
        print(informe.resumen(args.salida))


if __name__ == "__main__":
    main()
