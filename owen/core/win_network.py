"""La red en Windows: si es pública o privada, si el Firewall deja entrar al teléfono y el permiso que lo arregla.

Leer no cambia nada. `allow_phone` sólo corre cuando la persona pulsa el botón, y Windows vuelve a preguntarle con su propia
ventana. El permiso es estrecho: este programa, sus puertos de QField y sólo equipos de la misma red (o de Tailscale).
"""
import json
import ntpath
import os
import subprocess

POLICY = r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters\FirewallPolicy"
RULE = "OwenQField"
NEAR = "'LocalSubnet','100.64.0.0/10'"       # la misma red y Tailscale
CATEGORY = {0: "public", 1: "private", 2: "domain"}
SECTION = {"public": "PublicProfile", "private": "StandardProfile", "domain": "DomainProfile"}
QUERY = ("$p=@{}; Get-NetConnectionProfile | % { $p[[int]$_.InterfaceIndex]=[int]$_.NetworkCategory }; "
         "@(Get-NetIPAddress -AddressFamily IPv4 | % { @{ip=$_.IPAddress; name=$_.InterfaceAlias; kind=$p[[int]$_.InterfaceIndex]} })"
         " | ConvertTo-Json -Compress")


def _powershell():
    return os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")


def parse_rule(text, name=""):
    """'v2.31|Action=Allow|Active=TRUE|Dir=In|Profile=Private|App=C:\\…|' → los datos que importan."""
    pairs = [p.partition("=") for p in text.split("|")]
    one = {k.lower(): v for k, _e, v in pairs}
    return {"name": name, "allow": one.get("action", "").lower() == "allow", "active": one.get("active", "").lower() == "true",
            "inbound": one.get("dir", "").lower() == "in", "app": one.get("app", ""), "protocol": one.get("protocol", ""),
            "profiles": {v.lower() for k, _e, v in pairs if k.lower() == "profile"} or set(SECTION)}


def _same(a, b):
    return ntpath.normcase(ntpath.normpath(os.path.expandvars(a))) == ntpath.normcase(ntpath.normpath(b))


def access(rules, program, kind):
    """'allow', 'block' o 'ask' (Windows aún no ha preguntado) para este programa en ese tipo de red. Bloquear gana."""
    mine = [r for r in rules if r["active"] and r["inbound"] and r["protocol"] in ("", "6") and r["app"] and _same(r["app"], program)]
    here = [r["allow"] for r in mine if kind in r["profiles"]]
    if here:
        return "allow" if all(here) else "block"
    return "block" if mine else "ask"


def blockers(rules, program):
    """Los nombres de las reglas que Windows creó para no dejar entrar a este programa."""
    return [r["name"] for r in rules if r["name"] and r["active"] and r["inbound"] and not r["allow"]
            and r["protocol"] in ("", "6") and r["app"] and _same(r["app"], program)]


def script(program, ports, names):
    """Lo que se ejecuta con permiso de administrador. Las reglas que estorban se desactivan, no se borran."""
    quote = lambda x: "'%s'" % str(x).replace("'", "''")  # noqa: E731
    lines = ["$ErrorActionPreference='Stop'"]
    lines += ["Get-NetFirewallRule -Name ([WildcardPattern]::Escape(%s)) | Set-NetFirewallRule -Enabled False" % quote(n) for n in names]
    lines += ["Remove-NetFirewallRule -Name '%s' -ErrorAction SilentlyContinue" % RULE,
              "New-NetFirewallRule -Name '%s' -DisplayName 'Owen - QField' -Direction Inbound -Action Allow -Protocol TCP "
              "-Program %s -LocalPort '%d-%d' -RemoteAddress %s -Profile Any | Out-Null" % (
                  RULE, quote(program.replace("/", "\\")), ports[0], ports[-1], NEAR)]
    return "; ".join(lines)


def allow_phone(program, ports, window=None):
    """Pide el permiso con la ventana de Windows. Bloquea hasta que contesten: llamarla en otro hilo. True si quedó permitido."""
    import ctypes
    import time
    code = script(program, ports, blockers(firewall_rules() or [], program))
    run = ctypes.WinDLL("shell32").ShellExecuteW
    run.restype = ctypes.c_void_p
    run.argtypes = [ctypes.c_void_p]+[ctypes.c_wchar_p]*4+[ctypes.c_int]
    done = run(window, "runas", _powershell(), '-NoProfile -NonInteractive -Command "%s"' % code, None, 0)
    if (done or 0) <= 32:               # dijo que no, o no pudo
        return False
    end = time.monotonic()+30
    while time.monotonic() < end:
        if phone_allowed(firewall_rules() or [], program):
            return True
        time.sleep(.4)
    return False


def phone_allowed(rules, program):
    """¿Puede entrar el teléfono en cualquier tipo de red?"""
    return all(access(rules, program, kind) == "allow" for kind in SECTION)


def unknown(program):
    """¿Windows va a preguntar por este programa en cuanto escuche? Se lee al momento."""
    rules = firewall_rules()
    return rules is not None and firewall_on("private") and not any(r["app"] and _same(r["app"], program) for r in rules)


def firewall_rules():
    if os.name != "nt":
        return None
    import winreg
    out = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, POLICY+r"\FirewallRules") as key:
            for i in range(winreg.QueryInfoKey(key)[1]):
                name, value, _kind = winreg.EnumValue(key, i)
                if isinstance(value, str) and "|App=" in value:
                    out.append(parse_rule(value, name))
    except OSError:
        return None
    return out


def firewall_on(kind):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, POLICY+"\\"+SECTION[kind or "private"]) as key:
            return bool(winreg.QueryValueEx(key, "EnableFirewall")[0])
    except OSError:
        return True


def parse_networks(text):
    """{ip: (nombre del adaptador, tipo de red o None)}"""
    data = json.loads(text or "[]")
    return {d["ip"]: (d.get("name") or "", CATEGORY.get(d.get("kind")))
            for d in (data if isinstance(data, list) else [data]) if d.get("ip")}


def networks():
    """Tarda unos segundos: llamarla fuera del hilo de QGIS. {} si no se puede saber."""
    if os.name != "nt":
        return {}
    try:
        done = subprocess.run([_powershell(), "-NoProfile", "-NonInteractive", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "+QUERY],
                              capture_output=True, timeout=40, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return parse_networks(done.stdout.decode("utf-8", "replace").strip().lstrip("\ufeff"))
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, AttributeError):
        return {}


def check(address, program):
    """(¿Windows deja entrar al teléfono por esta dirección?, redes)"""
    found, rules = networks(), firewall_rules()
    if rules is None or address not in found:
        return True, found
    kind = found[address][1] or "public"        # Windows trata como pública la red que no reconoce
    return not firewall_on(kind) or access(rules, program, kind) == "allow", found
