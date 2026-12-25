"""Que el motor local no se quede abierto si QGIS se cierra de golpe (sólo Windows).

En Windows un programa sigue vivo aunque termine el que lo abrió. Si QGIS se cierra mal, `stop()` no alcanza a
correr y cada sesión deja un llama-server ocupando un par de GB. `tie` lo ata a QGIS con un «job»: Windows lo cierra
en cuanto QGIS termina, como sea que termine. `close_orphans` cierra los que ya habían quedado sueltos.
"""

import os
import sys

_JOB = None


def should_close(path, server_path, born, parent_born):
    """¿Es un motor nuestro sin dueño? `parent_born` = None si ya no existe quien lo abrió. Windows reutiliza los
    números de proceso: si el «padre» nació después que el motor, es otro programa."""
    norm = lambda p: os.path.normcase(os.path.normpath(os.path.realpath(p)))
    return bool(path) and norm(path) == norm(server_path) and (parent_born is None or parent_born > born)


def _api():
    import ctypes
    from ctypes import wintypes as w
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    for name, res, args in (
            ("CreateJobObjectW", w.HANDLE, [w.LPVOID, w.LPCWSTR]),
            ("SetInformationJobObject", w.BOOL, [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]),
            ("AssignProcessToJobObject", w.BOOL, [w.HANDLE, w.HANDLE]),
            ("CreateToolhelp32Snapshot", w.HANDLE, [w.DWORD, w.DWORD]),
            ("Process32FirstW", w.BOOL, [w.HANDLE, w.LPVOID]),
            ("Process32NextW", w.BOOL, [w.HANDLE, w.LPVOID]),
            ("OpenProcess", w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]),
            ("QueryFullProcessImageNameW", w.BOOL, [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]),
            ("GetProcessTimes", w.BOOL, [w.HANDLE] + [ctypes.POINTER(w.FILETIME)] * 4),
            ("GetExitCodeProcess", w.BOOL, [w.HANDLE, ctypes.POINTER(w.DWORD)]),
            ("TerminateProcess", w.BOOL, [w.HANDLE, w.UINT]),
            ("CloseHandle", w.BOOL, [w.HANDLE])):
        f = getattr(k, name)
        f.restype, f.argtypes = res, args
    return ctypes, w, k


def tie(proc):
    """Ata un subprocess.Popen a este programa. True si quedó atado; si no se puede, todo sigue como antes."""
    global _JOB
    if sys.platform != "win32":
        return False
    try:
        ctypes, w, k = _api()
        if _JOB is None:
            class Basic(ctypes.Structure):
                _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("flags", w.DWORD), ("c", ctypes.c_size_t),
                            ("d", ctypes.c_size_t), ("e", w.DWORD), ("f", ctypes.c_size_t), ("g", w.DWORD), ("h", w.DWORD)]

            class Extended(ctypes.Structure):
                _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("mem", ctypes.c_size_t * 4)]
            job = k.CreateJobObjectW(None, None)
            if not job:
                return False
            info = Extended()
            info.basic.flags = 0x2000                      # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if not k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
                k.CloseHandle(job)
                return False
            _JOB = job                                     # abierto mientras viva QGIS: al cerrarse, cierra el motor
        return bool(k.AssignProcessToJobObject(_JOB, int(proc._handle)))
    except Exception:  # noqa: BLE001 - es una protección extra: nunca impide usar Owen
        return False


def close_orphans(server_path):
    """Cierra los motores de esta misma instalación cuyo QGIS ya no existe. Devuelve cuántos cerró."""
    if sys.platform != "win32":
        return 0
    try:
        ctypes, w, k = _api()

        class Entry(ctypes.Structure):
            _fields_ = [("size", w.DWORD), ("usage", w.DWORD), ("pid", w.DWORD), ("heap", ctypes.c_size_t), ("mod", w.DWORD),
                        ("threads", w.DWORD), ("parent", w.DWORD), ("pri", ctypes.c_long), ("flags", w.DWORD),
                        ("exe", ctypes.c_wchar * 260)]

        def born(handle):
            code, t = w.DWORD(), [w.FILETIME() for _ in range(4)]
            if not k.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value != 259:   # 259 = sigue abierto
                return None
            k.GetProcessTimes(handle, *[ctypes.byref(x) for x in t])
            return (t[0].dwHighDateTime << 32) | t[0].dwLowDateTime

        snap = k.CreateToolhelp32Snapshot(2, 0)
        entry, all_ = Entry(), []
        entry.size = ctypes.sizeof(entry)
        more = k.Process32FirstW(snap, ctypes.byref(entry))
        while more:
            all_.append((entry.pid, entry.parent, entry.exe))
            more = k.Process32NextW(snap, ctypes.byref(entry))
        k.CloseHandle(snap)
        alive, closed = {pid for pid, _p, _e in all_}, 0
        for pid, parent, exe in all_:
            if exe.lower() != os.path.basename(server_path).lower():
                continue
            handle = k.OpenProcess(0x1000 | 0x0001, False, pid)      # consultar y cerrar
            if not handle:
                continue
            try:
                name, size = ctypes.create_unicode_buffer(1024), w.DWORD(1024)
                k.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size))
                parent_born = None
                if parent in alive:
                    ph = k.OpenProcess(0x1000, False, parent)
                    parent_born = born(ph) if ph else 0              # existe y no se deja ver: se respeta
                    if ph:
                        k.CloseHandle(ph)
                when = born(handle)
                if when is not None and should_close(name.value, server_path, when, parent_born):
                    closed += bool(k.TerminateProcess(handle, 0))
            finally:
                k.CloseHandle(handle)
        return closed
    except Exception:  # noqa: BLE001
        return 0
