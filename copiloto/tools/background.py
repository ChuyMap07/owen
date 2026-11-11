"""Ejecutar algoritmos de Processing sin congelar QGIS.

`run_algorithm()` lanza el algoritmo en una tarea de QGIS (`QgsProcessingAlgRunnerTask`, en otro hilo) y espera
con un bucle de eventos local: la interfaz sigue respondiendo, se ve el progreso y el botón «Detener» cancela
el algoritmo. Si el algoritmo no admite hilos, si no hay aplicación Qt o si algo falla al preparar la tarea, se
ejecuta como antes (en el hilo principal), avisando el progreso para que la interfaz se repinte.

El panel de chat se suscribe con `set_progress_listener()` y detiene con `cancel_current()`.
"""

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


def _app_running():
    from qgis.PyQt.QtCore import QCoreApplication
    return QCoreApplication.instance() is not None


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
        if threaded and _app_running() and not _no_threading(alg):
            try:
                last_mode = "task"
                return _run_task(alg, params, context, feedback)
            except _TaskUnavailable:
                pass
        last_mode = "blocking"
        return _run_blocking(alg, params, context, feedback)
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
