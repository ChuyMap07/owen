"""Errores conocidos de QGIS: causa probable y arreglo, en español. Puro: sin Qt ni QGIS.

Los usa el modo Errores (como pistas para el modelo) y, sin modelo, para contestar directamente.
"""

import re

# (patrón, qué pasó, cómo arreglarlo, herramienta de Owen que lo arregla o None)
KNOWN = [
    (r"IndexError: list index out of range",
     "El código pidió un elemento que no existe en una lista; lo más común es mapLayersByName('…')[0] cuando no hay "
     "ninguna capa con ese nombre exacto (o una lista de resultados vacía).",
     "Revisa que el nombre de la capa sea idéntico al del panel de capas (mayúsculas y acentos) o comprueba que la "
     "lista no esté vacía antes de usar [0].", None),
    (r"NameError: name 'iface' is not defined",
     "El código usa iface, que sólo existe dentro de QGIS (consola de Python o complementos), no en un script "
     "suelto o en un algoritmo de Processing.",
     "Agrega «from qgis.utils import iface» al inicio, o ejecuta el código en la consola de Python de QGIS.", None),
    (r"TypeError: .*'NoneType'|NoneType' object is not",
     "Una variable quedó vacía (None): normalmente un campo sin valor (NULL) en algunas entidades, o una capa/objeto "
     "que no se encontró.",
     "Filtra o reemplaza los valores nulos (p. ej. «valor or 0», o coalesce(\"CAMPO\", 0) en expresiones) y "
     "comprueba que la capa exista antes de usarla.", None),
    (r"EPSG PCS/GCS code .* not found|proj_create|no database context|proj\.db|PROJ: ",
     "La base de datos de sistemas de coordenadas (PROJ) no se encuentra o es de otra versión: suele pasar cuando "
     "hay dos instalaciones de QGIS/GDAL o una variable PROJ_LIB vieja.",
     "Quita la variable de entorno PROJ_LIB (o PROJ_DATA) si la creaste, desinstala versiones viejas de QGIS u OSGeo4W "
     "y abre QGIS desde su acceso directo normal.", None),
    (r"died on signal|crash(?:ed)?|se cerró inesperadamente|minidump",
     "QGIS se cerró de golpe (crash). Suele deberse a un complemento, a un controlador de video o a datos muy "
     "grandes/dañados.",
     "Abre QGIS de nuevo y repite paso a paso; si se repite, desactiva complementos recién instalados, actualiza el "
     "controlador de video y reporta el crash con su informe (Ayuda › Informar de un fallo).", None),
    (r"Couldn't load plugin|due to an error when calling its classFactory|error al cargar el complemento",
     "Un complemento no pudo iniciar: le falta una biblioteca, no es compatible con esta versión de QGIS o se "
     "instaló incompleto.",
     "Abre Complementos › Administrar e instalar complementos, actualízalo o reinstálalo; si dice «No module named», "
     "instala esa biblioteca. Mientras, puedes desactivarlo para que no estorbe.", None),
    (r"invalid geometr|geometr[ií]a(?:s)? inv[aá]lida|ring self-intersection|self-intersection|"
     r"Feature \(\d+\) from .* has invalid geometry|TopologyException",
     "La capa tiene geometrías inválidas (polígonos que se cruzan a sí mismos, anillos mal cerrados…) y el "
     "algoritmo se detuvo al encontrarlas.",
     "Repara la capa con «Reparar geometrías» (native:fixgeometries) y repite el proceso con la capa reparada. "
     "Otra opción: en Configuración › Opciones › Processing › Generales, «Filtrado de entidades inválidas» en "
     "«Omitir (ignorar) entidades con geometrías inválidas».", "native:fixgeometries"),
    (r"different (?:CRS|coordinate reference)|distintos? SRC|CRS mismatch|not in the same CRS|"
     r"reprojected on the fly",
     "Las capas están en sistemas de referencia distintos.",
     "Reproyecta una de las capas al SRC de la otra (Vectorial › Herramientas de gestión de datos › Reproyectar "
     "capa) antes de cruzarlas.", "reproject_layer"),
    (r"geographic|grados|degrees|EPSG:4326.*(?:distance|buffer)|distance .* degrees",
     "La capa está en coordenadas geográficas (grados): las distancias y áreas salen en grados, no en metros.",
     "Reproyecta la capa a un SRC en metros (UTM de tu zona, o EPSG:6372 para todo México) y repite.",
     "reproject_layer"),
    (r"(?:Could not|Unable to|cannot|No se pudo) (?:load|open|abrir|cargar)|No such file|does not exist|"
     r"no existe|FileNotFoundError|not a valid layer|layer is not valid",
     "QGIS no pudo abrir un archivo o capa: la ruta no existe, cambió de lugar o el archivo está dañado.",
     "Revisa la ruta (Propiedades de la capa › Fuente). Si moviste la carpeta, usa «Cambiar fuente de datos» o "
     "vuelve a cargar la capa.", None),
    (r"Permission denied|Access is denied|being used by another process|database is locked|"
     r"PermissionError|acceso denegado|está siendo utilizado",
     "El archivo está bloqueado: otro programa (o el mismo QGIS) lo tiene abierto, o no hay permiso de escritura.",
     "Cierra el archivo en otros programas (Excel, ArcGIS, otro QGIS), quita la capa del proyecto si vas a "
     "sobrescribirla, o guarda el resultado con otro nombre o en otra carpeta.", None),
    (r"field .* (?:not found|does not exist)|no such column|campo .* no (?:existe|encontrado)|KeyError: '",
     "Se pidió un campo que la capa no tiene (nombre mal escrito, mayúsculas o un campo que se borró).",
     "Revisa los nombres exactos de los campos en la tabla de atributos y corrige la expresión o el parámetro.",
     None),
    (r"Parser Error|syntax error|Evaluation error|Error de sintaxis|expression .* invalid|"
     r"Expression error|SyntaxError",
     "La expresión o el código tiene un error de sintaxis (comillas, paréntesis o comas de más o de menos).",
     "En las expresiones de QGIS, los campos van entre comillas dobles (\"campo\") y el texto entre comillas "
     "simples ('texto'). Revisa paréntesis y comas.", None),
    (r"Incorrect parameter value for|Wrong or missing parameter|parameter .* is not valid|"
     r"Missing parameter value|missing.*required",
     "Un parámetro del algoritmo falta o no tiene un valor válido (por ejemplo, una capa sin seleccionar o un "
     "tipo de geometría que el algoritmo no acepta).",
     "Abre el algoritmo, revisa cada parámetro (sobre todo capas de entrada y tipos de geometría) y vuelve a "
     "ejecutarlo.", None),
    (r"out of memory|MemoryError|bad_alloc|std::bad_alloc|insufficient memory|sin memoria",
     "Se acabó la memoria: la capa o el ráster es muy grande para procesarlo de una vez.",
     "Recorta primero a tu zona de estudio, divide el trabajo en partes, o usa capas en disco (GeoPackage) en "
     "lugar de capas temporales.", "clip_layer"),
    (r"ModuleNotFoundError|No module named|ImportError",
     "Falta una biblioteca de Python que necesita el complemento o el código.",
     "Instálala en el Python de QGIS (OSGeo4W Shell: «python -m pip install --user nombre»), o pídele a Owen que "
     "la instale si es de las que maneja.", "install_ai_package"),
    (r"NoneType' object has no attribute|AttributeError: 'NoneType'",
     "El código usó algo que no existe: normalmente una capa que no se encontró por su nombre "
     "(mapLayersByName devolvió una lista vacía) o un objeto que no se creó.",
     "Comprueba que el nombre de la capa sea exacto (mayúsculas y acentos) y que la capa esté cargada antes de "
     "usarla.", None),
    (r"GDAL|ERROR 1:|ERROR 4:|Driver .* not|No such driver",
     "GDAL/OGR (la biblioteca que lee y escribe los formatos) no pudo leer o escribir el archivo en ese formato.",
     "Prueba guardar en GeoPackage (.gpkg), revisa que la extensión del archivo coincida con su formato y que la "
     "ruta no tenga caracteres raros.", None),
    (r"encoding|UnicodeDecodeError|codec can't|codificaci[oó]n",
     "La codificación del texto no coincide (acentos y eñes se leen mal).",
     "En Propiedades de la capa › Fuente, cambia la codificación a UTF-8 o a windows-1252 (ISO-8859-1) para "
     "archivos viejos.", None),
    (r"No features|0 features|sin entidades|empty layer|capa vac[ií]a|no intersect",
     "El resultado quedó vacío: las capas no se tocan, el filtro no dejó nada o están en SRC distintos.",
     "Revisa que las capas se encimen en el mapa (mismo SRC) y que el filtro o la selección tengan entidades.",
     None),
    (r"timed? ?out|tiempo de espera|Connection (?:refused|reset)|URLError|SSL",
     "Falló la conexión a Internet o al servidor (tiempo agotado, certificado o servidor caído).",
     "Revisa tu conexión o el proxy en Configuración › Opciones › Red, y vuelve a intentar más tarde.", None),
]

_COMPILED = [(re.compile(p, re.IGNORECASE), what, fix, tool) for p, what, fix, tool in KNOWN]


def diagnose(text):
    """Pistas que aplican a `text` -> [(qué pasó, cómo arreglarlo, herramienta)] (más específicas primero)."""
    out = []
    for rx, what, fix, tool in _COMPILED:
        if rx.search(text or ""):
            out.append((what, fix, tool))
    return out


def hints_text(text):
    found = diagnose(text)
    if not found:
        return ""
    return "\n".join("- %s Arreglo: %s" % (w, f) for w, f, _t in found[:3])


def answer(text):
    """Respuesta sin modelo: lo que se sabe del error, o None."""
    found = diagnose(text)
    if not found:
        return None
    what, fix, _tool = found[0]
    msg = "**Qué pasó:** %s\n\n**Cómo arreglarlo:** %s" % (what, fix)
    if len(found) > 1:
        msg += "\n\nTambién puede ser: %s" % found[1][0]
    return msg


def compact(log, limit=3000):
    """Recorta un registro de error a lo importante: las líneas con «error», el traceback final y los
    parámetros del algoritmo."""
    lines = [ln.rstrip() for ln in (log or "").splitlines() if ln.strip()]
    if sum(len(ln) for ln in lines) <= limit:
        return "\n".join(lines)
    key = [ln for ln in lines if re.search(r"error|exception|traceback|failed|fall[oó]|inv[aá]lid|"
                                           r"parameter|par[aá]metro|algorithm|algoritmo", ln, re.I)]
    tail = lines[-25:]
    text = "\n".join(dict.fromkeys(key[:40] + tail))
    return text[-limit:]
