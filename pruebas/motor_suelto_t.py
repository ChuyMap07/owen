"""El motor local no se queda abierto si QGIS se cierra de golpe. Python puro; lo de los procesos sólo corre en Windows."""
import importlib.util
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "..", "owen", "core", "child_process.py")
spec = importlib.util.spec_from_file_location("child_process", PATH)
cp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cp)
fails, done = [], []


def ck(name, ok):
    print(("OK   " if ok else "FAIL ") + name)
    done.append(name)
    fails.extend([] if ok else [name])


ck("sin dueño: se cierra", cp.should_close("/a/llama-server", "/a/x/../llama-server", 10, None))
ck("con su QGIS abierto: se respeta", not cp.should_close("/a/llama-server", "/a/llama-server", 10, 5))
ck("número de proceso reutilizado: se cierra", cp.should_close("/a/llama-server", "/a/llama-server", 10, 20))
ck("motor de otra instalación: se respeta", not cp.should_close("/b/llama-server", "/a/llama-server", 10, None))
ck("sin ruta: se respeta", not cp.should_close("", "/a/llama-server", 10, None))

if sys.platform == "win32":
    import shutil
    import tempfile
    work = tempfile.mkdtemp()
    fake = os.path.join(work, "motor-de-prueba.exe")           # un programa inofensivo con otro nombre
    shutil.copy(os.path.join(os.environ["SystemRoot"], "System32", "PING.EXE"), fake)
    exe = os.environ.get("OWEN_PYTHON", sys.executable)
    code = ("import importlib.util as u, subprocess, os, sys\n"
            "s = u.spec_from_file_location('c', %r); c = u.module_from_spec(s); s.loader.exec_module(c)\n"
            "p = subprocess.Popen([%r, '-n', '60', '127.0.0.1'], stdout=subprocess.DEVNULL, creationflags=0x08000000)\n"
            "print(p.pid, c.tie(p) if sys.argv[1] == 'atado' else '-', flush=True)\n"
            "%s\nos._exit(1)\n")

    def alive(pid):
        out = subprocess.run(["tasklist", "/FI", "PID eq %s" % pid, "/NH"], capture_output=True, text=True, errors="replace", creationflags=0x08000000).stdout
        return "motor-de" in out.lower()

    def launch(kind, wait=""):
        p = subprocess.Popen([exe, "-c", code % (PATH, fake, wait or "pass"), kind], stdout=subprocess.PIPE, stdin=subprocess.PIPE, text=True, creationflags=0x08000000)
        return p, p.stdout.readline().split()
    p, (pid, tied) = launch("atado"); p.wait(20); time.sleep(1)
    ck("atado: al morir el dueño, Windows lo cierra", tied == "True" and not alive(pid))
    p, (pid, _t) = launch("suelto"); p.wait(20); time.sleep(1)
    ck("suelto: se queda abierto (la falla)", alive(pid))
    q, (other, _t) = launch("suelto", "sys.stdin.readline()")
    ck("close_orphans cierra sólo el que no tiene dueño", cp.close_orphans(fake) == 1 and not alive(pid) and alive(other))
    q.stdin.write("\n"); q.stdin.close(); q.wait(20); time.sleep(.5)
    ck("y el otro, cuando su dueño ya no está", cp.close_orphans(fake) == 1 and not alive(other))
    shutil.rmtree(work, ignore_errors=True)
else:
    ck("fuera de Windows no hace nada", cp.close_orphans("/a/llama-server") == 0 and cp.tie(None) is False)
print("%d / %d" % (len(done) - len(fails), len(done)))
sys.exit(bool(fails))
