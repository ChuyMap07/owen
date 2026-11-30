"""Información del equipo sin dependencias externas."""

import os
import platform
import shutil


def platform_key():
    system = platform.system().lower()
    machine = platform.machine().lower()
    arch = "arm64" if machine in ("arm64", "aarch64") else "x64"
    if system.startswith("win"):
        return "windows-" + arch
    if system == "darwin":
        return "macos-" + arch
    return "linux-" + arch


def total_ram_gb():
    """RAM total en GB, o None si no se puede determinar."""
    try:
        if platform.system() == "Windows":
            import ctypes

            class MemStatus(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            st = MemStatus()
            st.dwLength = ctypes.sizeof(MemStatus)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
            return st.ullTotalPhys / 1024 ** 3
        if hasattr(os, "sysconf") and "SC_PHYS_PAGES" in os.sysconf_names:
            return os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 1024 ** 3
    except (OSError, ValueError, AttributeError):
        pass
    return None


def free_disk_gb(path):
    try:
        while path and not os.path.exists(path):
            path = os.path.dirname(path)
        return shutil.disk_usage(path or os.path.expanduser("~")).free / 1e9
    except OSError:
        return None


def cpu_threads():
    """Hilos para inferencia: deja núcleos libres para QGIS."""
    n = os.cpu_count() or 4
    return max(1, min(8, n - 1 if n <= 4 else n // 2))


def recommend_model(models, ram_gb, default=None):
    """El modelo por defecto del catálogo si cabe en la RAM; si no, el más capaz que quepa."""
    if not models:
        return None
    fits = lambda m: ram_gb is None or m.get("ram_gb", 0) <= ram_gb + 0.5  # noqa: E731
    by_id = {m["id"]: m for m in models}
    if default in by_id and fits(by_id[default]):
        return default
    fitting = [m for m in models if fits(m)]
    if not fitting:
        return min(models, key=lambda m: m.get("ram_gb", 0))["id"]
    return max(fitting, key=lambda m: m.get("ram_gb", 0))["id"]
