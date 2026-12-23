"""Ejecutar algoritmos de Processing sin congelar QGIS.

`run_algorithm()` lanza el algoritmo en una tarea de QGIS (`QgsProcessingAlgRunnerTask`, en otro hilo) y espera
con un bucle de eventos local: la interfaz sigue respondiendo, se ve el progreso y el botón «Detener» cancela
el algoritmo. Si el algoritmo no admite hilos, si no hay aplicación Qt o si algo falla al preparar la tarea, se
ejecuta como antes (en el hilo principal), avisando el progreso para que la interfaz se repinte.

El panel de chat se suscribe con `set_progress_listener()` y detiene con `cancel_current()`.
"""
import sys

_listener = None       # función(porcentaje: float, texto: str)
_current = None        # QgsProcessingFeedback del algoritmo en curso
_cancel_requested = False
last_mode = None       # «task» (segundo plano) o «blocking» (hilo principal); útil en pruebas y registro


class Cancelled(Exception):
    """El usuario pulsó «Detener» durante un algoritmo."""


def set_progress_listener(func):
    global _listener
    _listener = func


def cancel_current():
    """Pide detener el algoritmo en curso (y los siguientes hasta `reset_cancel()`)."""
    global _cancel_requested
    _cancel_requested = True
    if _current is not None:
        try:
            _current.cancel()
        except RuntimeError:
            pass


def reset_cancel():
    global _cancel_requested
    _cancel_requested = False


def cancel_requested():
    return _cancel_requested


def _notify(pct, text=""):
    if _listener is not None:
        try:
            _listener(pct, text)
        except Exception:  # noqa: BLE001 - el progreso nunca debe romper el algoritmo
            pass


def _no_threading(alg):
    # En 3.28 y 4.0 la agregación con expresiones sobre una capa editada puede cerrar
    # QGIS dentro de QgsProcessingAlgRunnerTask. Usar la vía síncrona con progreso.
    if alg.id() == "native:aggregate":
        return True
    from qgis.core import QgsProcessingAlgorithm
    flags = alg.flags()
    try:
        from qgis.core import Qgis
        flag = Qgis.ProcessingAlgorithmFlag.NoThreading
    except AttributeError:
        flag = getattr(QgsProcessingAlgorithm, "FlagNoThreading", None)
    if flag is None:
        return False
    try:
        return bool(flags & flag)
    except TypeError:
        return bool(int(getattr(flags, "value", flags)) & int(getattr(flag, "value", flag)))


def _loose_layers(params):
    """¿Algún parámetro es un objeto de capa que no está en el proyecto (p. ej. una copia temporal)? Esas capas
    viven en el hilo principal y una tarea en otro hilo no puede usarlas con seguridad (falla o cierra QGIS)."""
    try:
        from qgis.core import QgsMapLayer, QgsProject
    except ImportError:
        return False
    proj = QgsProject.instance()
    values = []
    for v in (params or {}).values():
        values += list(v) if isinstance(v, (list, tuple)) else [v]
    return any(isinstance(v, QgsMapLayer) and proj.mapLayer(v.id()) is None for v in values)


def _app_running():
    from qgis.PyQt.QtCore import QCoreApplication
    return QCoreApplication.instance() is not None


# Algoritmos ejecutados en la conversación (para guardarlos como modelo de Processing).
FLOW = []


def record(alg_id, name, params, results):
    """Anota un algoritmo ejecutado con éxito: id, parámetros (capas como ids) y resultados."""
    def plain(v):
        if hasattr(v, "id") and hasattr(v, "source") and callable(getattr(v, "id")):
            return {"layer": v.id(), "source": v.source(), "name": v.name()}
        if isinstance(v, (list, tuple)):
            return [plain(x) for x in v]
        return v
    FLOW.append({"alg": alg_id, "name": name, "params": {k: plain(v) for k, v in dict(params).items()},
                 "results": {k: (v.id() if hasattr(v, "id") and callable(getattr(v, "id")) else v)
                             for k, v in dict(results or {}).items()}})
    del FLOW[:-40]


def flow_since(mark):
    """Algoritmos que se ejecutaron después de la anotación `mark` (None = desde el principio)."""
    at = next((i for i, e in enumerate(FLOW) if e is mark), -1)
    return FLOW[at + 1:]


def clear_flow():
    del FLOW[:]


def run_algorithm(alg, params, context, feedback=None, threaded=True):
    """Ejecuta `alg` (QgsProcessingAlgorithm) y devuelve el diccionario de resultados.

    Lanza `Cancelled` si el usuario lo detuvo y `RuntimeError` si el algoritmo falló.
    """
    global _current, last_mode
    from qgis.core import QgsProcessingFeedback
    if _cancel_requested:
        raise Cancelled()
    feedback = feedback or QgsProcessingFeedback()
    name = alg.displayName()
    feedback.progressChanged.connect(lambda pct: _notify(float(pct), name))
    _current = feedback
    _notify(0.0, name)
    try:
        result = None
        if threaded and _app_running() and not _no_threading(alg) and not _loose_layers(params):
            try:
                last_mode = "task"
                result = _run_task(alg, params, context, feedback)
            except _TaskUnavailable:
                result = None
            except RuntimeError:
                # Algunas combinaciones (p. ej. algoritmos GDAL en ciertas versiones de QGIS) fallan solo en
                # segundo plano: se reintenta una vez en el hilo principal antes de dar el error.
                if feedback.isCanceled() or _cancel_requested:
                    raise Cancelled()
                result = None
        if result is None:
            last_mode = "blocking"
            result = _run_blocking(alg, params, context, feedback)
        try:
            record(alg.id(), alg.displayName(), params, result)
        except Exception:  # noqa: BLE001 - anotar nunca debe romper la ejecución
            pass
        return result
    finally:
        _current = None
        _notify(100.0, name)


class _TaskUnavailable(Exception):
    pass


def _run_blocking(alg, params, context, feedback):
    import processing
    from qgis.PyQt.QtCore import QCoreApplication

    # Repintar de vez en cuando aunque el algoritmo corra en el hilo principal.
    feedback.progressChanged.connect(lambda _p: QCoreApplication.processEvents())
    try:
        result = processing.run(alg.id(), params, context=context, feedback=feedback)
    except Exception as exc:  # noqa: BLE001
        if feedback.isCanceled():
            raise Cancelled()
        raise RuntimeError(str(exc))
    if feedback.isCanceled():
        raise Cancelled()
    return result


_ALIVE = []


def _keep_alive(task, *objs):
    """El contexto, el feedback y los parámetros deben vivir hasta que la tarea termine de verdad (también si
    falló): si Python los libera antes, la tarea usa memoria ya liberada y QGIS se cierra."""
    from qgis.PyQt.QtCore import QTimer
    entry = (task,) + objs
    _ALIVE.append(entry)

    def _release(*_a):
        def drop():
            if entry in _ALIVE:
                _ALIVE.remove(entry)
        QTimer.singleShot(3000, drop)
    try:
        task.taskCompleted.connect(_release)
        task.taskTerminated.connect(_release)
    except Exception:  # noqa: BLE001
        pass


def _run_task(alg, params, context, feedback):
    from qgis.core import QgsApplication, QgsProcessingAlgRunnerTask
    from qgis.PyQt.QtCore import QEventLoop, QTimer

    try:
        task = QgsProcessingAlgRunnerTask(alg, params, context, feedback)
    except Exception as exc:  # noqa: BLE001
        raise _TaskUnavailable(str(exc))
    if not task.isActive() and task.isCanceled():
        raise _TaskUnavailable("la tarea no se pudo preparar")
    outcome = {}
    loop = QEventLoop()

    def _executed(ok, results):
        outcome["ok"] = bool(ok)
        outcome["results"] = dict(results or {})
        loop.quit()

    def _terminated():
        outcome.setdefault("ok", False)
        loop.quit()

    task.executed.connect(_executed)
    task.taskTerminated.connect(_terminated)
    _keep_alive(task, alg, params, context, feedback)
    QgsApplication.taskManager().addTask(task)
    # Por si la señal llegara antes de entrar al bucle o la tarea terminara sin emitirla.
    guard = QTimer()
    guard.setInterval(200)
    guard.timeout.connect(lambda: loop.quit() if "ok" in outcome else None)
    guard.start()
    if "ok" not in outcome:
        loop.exec() if hasattr(loop, "exec") else loop.exec_()
    guard.stop()
    if feedback.isCanceled():
        raise Cancelled()
    if not outcome.get("ok"):
        raise RuntimeError("el algoritmo no terminó correctamente (revisa el registro de Processing)")
    return outcome["results"]


class _FunctionTaskError(Exception):
    pass


def free_file(path, wait=2.0):
    """Suelta un archivo que se va a volver a escribir y devuelve la ruta donde se puede escribir.

    En Windows un archivo abierto no se puede reemplazar. Se quitan sus capas del proyecto; `release` hace falta porque QGIS
    conserva abierto un minuto el archivo de una capa que ya se dibujó, aunque se quite (23-dic-2026). Si algo más lo tiene abierto (otra ventana de QGIS, otra
    pestaña de mapas), se usa «nombre_2», «nombre_3»… en vez de fallar. Va en el hilo principal.
    """
    import os
    import time

    from qgis.core import QgsProject
    if not os.path.exists(path):
        return path
    proj = QgsProject.instance()
    key = os.path.normcase(os.path.abspath(path))
    mine = [lyr for lyr in proj.mapLayers().values()
            if os.path.normcase(os.path.abspath(lyr.source().split("|")[0])) == key]
    if mine:
        release(mine)
    until = time.time() + (wait if mine else 0.5)
    while _in_use(path) and time.time() < until:
        if _app_running():
            from qgis.PyQt.QtCore import QCoreApplication, QEventLoop
            QCoreApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
        time.sleep(0.1)
    base, ext = os.path.splitext(path)
    n = 2
    while _in_use(path):
        path = "%s_%d%s" % (base, n, ext)
        n += 1
    return path


def release(layers):
    """Quita capas del proyecto y cierra de verdad sus archivos."""
    from qgis.core import QgsProject
    try:
        from qgis.utils import iface
        iface.mapCanvas().stopRendering()
    except Exception:  # noqa: BLE001 - sin ventana no hay nada que detener
        pass
    for lyr in layers:
        if lyr.dataProvider() is not None:
            lyr.dataProvider().reloadData()          # suelta las conexiones que QGIS guarda para volver a dibujar
    QgsProject.instance().removeMapLayers([lyr.id() for lyr in layers])


def _in_use(path):
    """¿Otro programa (o este mismo) lo tiene abierto? Cambiarle el nombre por el mismo sólo falla en ese caso."""
    import os
    if not os.path.exists(path):
        return False
    try:
        os.rename(path, path)
        return False
    except OSError:
        return True


def close_connections():
    """Cierra las conexiones de red de GDAL (/vsicurl) de ESTE hilo. Llamarlo siempre al final de un hilo que descarga.

    Si el hilo termina con ellas abiertas, en Windows GDAL las cierra mientras el sistema tiene tomado el cargador de DLL
    y la siguiente vez que algo crea un hilo o importa un módulo QGIS se congela para siempre (22-dic-2026).
    """
    gdal = sys.modules.get("osgeo.gdal")
    if gdal is not None:
        try:
            gdal.VSICurlClearCache()
        except Exception:  # noqa: BLE001 - nunca tapar el resultado de la descarga
            pass


def run_function(func, description="Owen"):
    """Ejecuta `func(progress, canceled)` en una tarea de QGIS sin congelar la interfaz.

    `progress(pct, texto="")` informa el avance (0-100) y `canceled()` dice si el usuario pulsó «Detener».
    La función NO debe tocar capas ni la interfaz (solo archivos, numpy, GDAL…). Devuelve lo que devuelva
    `func`; relanza su excepción, o `Cancelled`.
    """
    global _current, last_mode
    if _cancel_requested:
        raise Cancelled()
    state = {"cancel": False, "pct": 0.0, "text": description}

    def progress(pct, text=""):
        state["pct"] = float(pct)
        if text:
            state["text"] = text

    def canceled():
        return state["cancel"] or _cancel_requested

    class _Flag:          # para que cancel_current() también detenga funciones
        def cancel(self):
            state["cancel"] = True

    _current = _Flag()
    _notify(0.0, description)
    try:
        if not _app_running():
            last_mode = "blocking"
            return func(progress, canceled)
        from qgis.core import QgsApplication, QgsTask
        from qgis.PyQt.QtCore import QEventLoop, QTimer

        outcome = {}

        class _Task(QgsTask):
            def run(self):
                try:
                    outcome["result"] = func(lambda p, t="": (progress(p, t), self.setProgress(float(p))),
                                             lambda: canceled() or self.isCanceled())
                    return True
                except Exception as exc:  # noqa: BLE001
                    outcome["error"] = exc
                    return False
                finally:
                    close_connections()

            def finished(self, ok):
                outcome["done"] = True

        flag = getattr(QgsTask, "CanCancel", None) or QgsTask.Flag.CanCancel
        task = _Task(description, flag)
        loop = QEventLoop()
        timer = QTimer()
        timer.setInterval(150)

        def _tick():
            _notify(state["pct"], state["text"])
            if outcome.get("done"):
                loop.quit()
                return
            if canceled() and not outcome.get("cancel_sent"):
                outcome["cancel_sent"] = True
                try:
                    task.cancel()
                except RuntimeError:
                    pass

        timer.timeout.connect(_tick)
        QgsApplication.taskManager().addTask(task)
        last_mode = "task"
        timer.start()
        loop.exec() if hasattr(loop, "exec") else loop.exec_()
        timer.stop()
        if "error" in outcome:
            if canceled():
                raise Cancelled()
            raise outcome["error"]
        if canceled():
            raise Cancelled()
        return outcome.get("result")
    finally:
        _current = None
        _notify(100.0, description)
