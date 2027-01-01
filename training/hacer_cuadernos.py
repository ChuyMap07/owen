"""Escribe `entrenamiento/`: un cuaderno de Colab por versión (de la plantilla de este archivo), el ZIP con el código y el LEEME.

    python training/hacer_cuadernos.py
    python training/hacer_cuadernos.py --version v14                                 # sólo ese cuaderno y la guía
    python training/hacer_cuadernos.py --version v13 --commit <SHA> --out <carpeta>     # uno para entregar antes de unir a main: baja el ZIP de ese commit

Se vuelve a correr cuando cambia algo de `training/` o las herramientas de Owen; no se editan los cuadernos a mano. Lo que estrena cada
versión está en `versiones.json`."""
import argparse
import configparser
import json
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "entrenamiento"
REPO = "ChuyMap07/owen"
# Código probado de v14. Al cambiar sus datos o el entrenador, actualizar esta revisión y regenerar el cuaderno.
REVISION_V14 = "e58345e6e02124ba5696ca58574660d08931358d"
REVISION_V15 = "5aefa0ce16273cf36b7d75dc3bcba4822cd64b61"
REVISION_V16 = "d7b40cf14e3e0afc2e4a2889e8307cb96aaf6e45"
REVISION_RUTA = "3b1fa2b1c60566b87f59d9dc1fd50367142499ce"
VERSIONS = json.loads((ROOT / "training/versiones.json").read_text(encoding="utf8"))
WHAT = {
    "v12": "mapas con diseño y edición de layouts, atlas y dashboards, animaciones en el tiempo, archivos de CAD y ArcGIS Pro, comparar versiones de capas",
    "v13": "trabajos de varios pasos en una sola petición («recorta, calcula las hectáreas y píntalo»), estudios de sitios («¿dónde conviene poner una clínica?») y varios mapas con pestañas; repasa más lo que falló en la v12: mapas y animaciones",
    "v14": "buscador mundial y servicios de mapas, consultas, selección y geoprocesos encadenados. Repasa sitios, mapas, animaciones y cómo seguir la conversación",
    "v15": "distinguir conteos, selecciones y extracciones. Encadenar recortes, cálculos y estilos sobre la capa correcta. Pedir datos faltantes y preparar informes y bitácoras",
    "v16": "resolver peticiones de varios pasos redactadas de distintas maneras, corregir una capa o campo y comprobar la salida. Analizar cambios entre imágenes de satélite",
    "v17": "practicar análisis de campo por zona y distancia con proyectos simulados. Guardar y repetir procedimientos",
    "v18": "elegir pasos directos y repasar flujos SIG. Objetos en imágenes, geología, trazos, cuencas y escenas 3D",
    "v19": "consolidar el trabajo diario, el seguimiento y los planes con verificación. Mapas dibujados y simbología avanzada",
}
# Lo que no hace falta para preparar ejemplos ni entrenar, y pesa.
SKIP = re.compile(r"__pycache__|\.pyc$|^owen/resources/(?:indices/paises|fonts|sources|qfield|certs)/|^owen/resources/.*\.(?:gpkg|png|svg|ttf|otf)$"
                  r"|^training/(?:data|servidor_reportes)|\.ipynb$")


def package(path):
    """ZIP reproducible (misma fecha en todos los archivos): si el código no cambió, el archivo tampoco."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(p for d in ("owen", "training") for p in (ROOT / d).rglob("*") if p.is_file()):
            name = f.relative_to(ROOT).as_posix()
            if not SKIP.search(name):
                z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), f.read_bytes(), zipfile.ZIP_DEFLATED, 9)


# La v14 usa el código del repositorio. Así funciona con el generador revisado
# aunque el paquete compartido por los demás cuadernos sea anterior.
ANTERIOR_V14 = '''
informe_previo = previo.parent/'resultado.json'
if informe_previo.is_file():
    identificador = json.loads(informe_previo.read_text(encoding='utf8'))['catalog_entry']['id']
    if identificador != 'owen-1.7b-' + ANTES:
        raise RuntimeError('El informe de la carpeta elegida es de %s. Revisa la carpeta de la %s.' % (identificador, ANTES))
'''

CONTINUIDAD = '''
informe_previo = previo.parent/'resultado.json'
if not informe_previo.is_file():
    raise RuntimeError('Falta resultado.json de la %s. Espera a que termine y revisa su informe antes de continuar.' % ANTES)
resumen_previo = json.loads(informe_previo.read_text(encoding='utf8'))
identificador = resumen_previo.get('catalog_entry', {}).get('id')
if identificador != 'owen-1.7b-' + ANTES:
    raise RuntimeError('Revisa el informe de la carpeta elegida. Se esperaba Owen 1.7B %s y se encontró %s.' % (ANTES, identificador))
huella_guardada = resumen_previo.get('adaptador_sha256')@EXIGIR_HUELLA@
if huella_guardada and huella_previo != huella_guardada:
    raise RuntimeError('El adaptador no coincide con el que produjo el resultado de la %s.' % ANTES)
print('Una sola línea de 1.7B. Informe anterior', identificador, resumen_previo.get('tuned_estricta'))
'''

FUENTE = '''
carpetas = [p for p in raiz.iterdir() if p.is_dir() and (p/'training/versiones.json').is_file()]
if len(carpetas) == 1:
    raiz = carpetas[0]
config = raiz/'training/versiones.json'
if not config.is_file() or @ANTIGUO@:
    raise RuntimeError('Este código es anterior a la revisión de @V@. Conserva por separado cualquier ejecución anterior y usa el cuaderno actualizado.')
huella = hashlib.sha256(paquete).hexdigest()
if ficha.get('codigo_sha256', huella) != huella:
    raise RuntimeError('El código cambió desde la última sesión. Recupera el codigo.zip de esa ejecución antes de continuar.')
ficha['codigo_sha256'] = huella
'''

INFORME_V14 = '''
    print('Comparación del LoRA en ejemplos sintéticos. El examen de QGIS se hace aparte con el GGUF.')
    print('Familia                 antes   después   ganadas   perdidas   omitidas')
    for tema, d in informe['reserva_por_familia'].items():
        print('%-20s %3d/%-3d %3d/%-3d %8d %10d %10d' % (
            tema, d['antes'], d['n'], d['despues'], d['n'], d['ganadas'], d['perdidas'], d['omitidas']))
    print('Aciertos estrictos en toda la muestra, en porcentaje')
    print('Antes  ', informe['base_estricta'])
    print('Después', informe['tuned_estricta'])
    print('Temas nuevos y repaso', informe['olvido'])
'''

PASOS_V15 = '''
    print('Las mismas peticiones de reserva, agrupadas por el número de operaciones esperadas.')
    print('Pasos                   antes   después   ganadas   perdidas   omitidas')
    for tema, d in informe['reserva_por_pasos'].items():
        print('%-20s %3d/%-3d %3d/%-3d %8d %10d %10d' % (
            tema, d['antes'], d['n'], d['despues'], d['n'], d['ganadas'], d['perdidas'], d['omitidas']))
    print('Revisa si gana más casos de varios pasos de los que pierde y si conserva los aciertos en tareas sencillas.')
'''

GPU_ANTERIOR = '''
if subprocess.run(['nvidia-smi', '-L']).returncode:
    raise RuntimeError('No hay GPU. Entorno de ejecución › Cambiar tipo de entorno de ejecución › GPU T4, y vuelve a ejecutar todo.')
'''

# Solo se puede elegir entre las tarjetas que Colab ya asignó al entorno.
GPU_V16 = r'''
import re


def elegir_gpu(inventario, visibles):
    permitidas = None if visibles is None else {s.strip() for s in visibles.split(',')}
    tarjetas = []
    for fila in inventario.splitlines():
        columnas = [s.strip() for s in fila.split(',', 2)]
        if len(columnas) != 3:
            continue
        indice, uuid, nombre = columnas
        if not indice.isdigit() or not uuid.startswith('GPU-'):
            continue
        if permitidas is not None and indice not in permitidas and uuid not in permitidas:
            continue
        tarjetas.append((uuid, nombre))
    for modelo in ('A100', 'T4'):
        for uuid, nombre in tarjetas:
            if re.search(r'\b' + modelo + r'\b', nombre, re.I):
                return uuid, modelo, nombre
    raise RuntimeError('Falta una GPU A100 o T4. En Entorno de ejecución › Cambiar tipo de entorno de ejecución, '
                       'elige A100 o, si no está disponible, T4. Guarda y vuelve a ejecutar todas las celdas.')


try:
    inventario = subprocess.check_output(['nvidia-smi', '--query-gpu=index,uuid,name', '--format=csv,noheader'],
                                        text=True, stderr=subprocess.STDOUT, timeout=30)
except (OSError, subprocess.SubprocessError):
    inventario = ''
dispositivo, TARJETA, nombre_gpu = elegir_gpu(inventario, os.environ.get('CUDA_VISIBLE_DEVICES'))
os.environ['CUDA_VISIBLE_DEVICES'] = dispositivo
print('GPU elegida', nombre_gpu, '· un solo ajuste incremental, 16 ejemplos por paso.')
'''

PUNTOS_ANTERIORES = '''


# Un punto de control a medias (la sesión se cortó al guardarlo) no sirve para continuar.
for punto in SALIDA.glob('checkpoints/checkpoint-*'):
    if not (punto/'trainer_state.json').is_file():
        shutil.rmtree(punto)
'''

CELLS = [("md", '''
# Owen @V@ · Entrenamiento en Google Colab@LINEA@

Le enseña a Owen: **@QUE@**. Repasa todo lo anterior y no publica nada.

**Qué necesita:** la carpeta que dejó en tu Drive el entrenamiento de la **@ANTES@** (`owen-entrenamiento-@ANTES@`). El cuaderno la encuentra solo.

1. @ELEGIR@
2. Menú **Entorno de ejecución › Ejecutar todas**.
3. Acepta el permiso de Google Drive y deja la pestaña abierta.

@REANUDAR@

**Al terminar,** @ENTREGA@ el archivo `resultado.json` de `Mi unidad/owen-entrenamiento-@V@`. @SIGUIENTE@
'''), ("md", '''
## 1. Conecta Drive y busca el modelo @ANTES@
'''), ("code", '''
EJECUCION_ANTERIOR = ""   # Sólo si el cuaderno te lo pide: nombre de la carpeta de la @ANTES@ que quieres usar
HORAS = 11.0              # antes de que Colab corte la sesión, el cuaderno guarda y se detiene

import os, time
INICIO = time.time()
@CUDA@os.environ['TOKENIZERS_PARALLELISM'] = 'false'
import datetime, hashlib, io, json, shutil, subprocess, sys, urllib.request, zipfile
from pathlib import Path
from google.colab import drive

VERSION, ANTES = '@V@', '@ANTES@'
@GPU@
drive.mount('/content/drive')
DRIVE = Path('/content/drive/MyDrive')
TRABAJO = Path('/content/owen_' + VERSION)
os.chdir('/content')
shutil.rmtree(TRABAJO, ignore_errors=True)
TRABAJO.mkdir(parents=True)


def completo(carpeta):
    return (carpeta/'adapter_config.json').is_file() and any((carpeta/f).is_file() for f in ('adapter_model.safetensors', 'adapter_model.bin'))


anterior = DRIVE/('owen-entrenamiento-' + ANTES)
if not anterior.is_dir():
    raise RuntimeError('No encuentro «owen-entrenamiento-%s» en Mi unidad de este Drive. Entrena primero la %s, o entra con la cuenta de Google '
                       'donde la entrenaste.' % (ANTES, ANTES))
nombre = 'owen-1.7b-%s-lora' % ANTES
carpetas = [anterior/EJECUCION_ANTERIOR.strip()] if EJECUCION_ANTERIOR.strip() else [anterior] + sorted(p for p in anterior.iterdir() if p.is_dir())
previos = [c/nombre for c in carpetas if completo(c/nombre)]
terminados = [p for p in previos if (p.parent/'resultado.json').is_file()]
previos = terminados or previos
if not previos:
    raise RuntimeError('En «%s» no hay un modelo terminado (%s). ¿Acabó el entrenamiento de la %s?' % (anterior.name, nombre, ANTES))
if len(previos) > 1:
    raise RuntimeError('Hay varios modelos %s. Escribe arriba, en EJECUCION_ANTERIOR, la carpeta que quieres usar: %s'
                       % (ANTES, ', '.join(p.parent.name for p in previos)))
previo = previos[0]@ANTERIOR@
huella_previo = hashlib.sha256(@PESOS@.read_bytes()).hexdigest()@CONTINUIDAD@
print('Modelo de partida:', previo)

# Se continúa la ejecución sin terminar de esta versión; si no hay, se empieza una.
base = DRIVE/('owen-entrenamiento-' + VERSION)
base.mkdir(exist_ok=True)
hechas = sorted(p for p in base.iterdir() if (p/'ejecucion.json').is_file())
abiertas = [p for p in hechas if not (p/'resultado.json').is_file()]
if abiertas:
    SALIDA = abiertas[-1]
    ficha = json.loads((SALIDA/'ejecucion.json').read_text())
    if ficha['modelo_previo'] != huella_previo:
        raise RuntimeError('La ejecución %s empezó con otro modelo %s. Usa el mismo o cambia de nombre esa carpeta para empezar de nuevo.' % (SALIDA.name, ANTES))
    print('CONTINÚO la ejecución', SALIDA.name)
elif hechas:
    raise RuntimeError('La %s ya está entrenada en «%s». Para entrenarla otra vez, cambia de nombre esa carpeta.' % (VERSION, hechas[-1].name))
else:
    SALIDA = base/datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    ficha = {'version': VERSION, 'modelo_previo': huella_previo, 'carpeta_previa': str(previo)}
    print('Ejecución nueva:', SALIDA.name)@REGISTRO_GPU@
'''), ("md", '''
## 2. Trae el código

Se baja solo de GitHub. Si no se puede, sube `@ARCHIVO@` a `Mi unidad` y vuelve a ejecutar todo.
'''), ("code", '''
def bajar(url):
    pedido = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    for espera in (3, 10, 30, 0):
        try:
            return urllib.request.urlopen(pedido, timeout=180).read()
        except OSError:
            if not espera:
                raise
            time.sleep(espera)


propio = SALIDA/'codigo.zip'          # al continuar se usa exactamente el código con el que se empezó
if propio.is_file():
    paquete, origen = propio.read_bytes(), 'esta misma ejecución'
else:
    try:
        paquete, origen = bajar('@URL@'), 'GitHub'
        zipfile.ZipFile(io.BytesIO(paquete)).testzip()
    except (OSError, zipfile.BadZipFile) as exc:
        local = DRIVE/'@ARCHIVO@'
        if not local.is_file():
            raise RuntimeError('No pude bajar el código de GitHub (%s). Sube @ARCHIVO@ a Mi unidad y vuelve a ejecutar todo.' % exc)
        paquete, origen = local.read_bytes(), 'tu Drive'
raiz = (TRABAJO/'codigo').resolve()
with zipfile.ZipFile(io.BytesIO(paquete)) as z:
    for name in z.namelist():
        if not (raiz/name).resolve().is_relative_to(raiz):
            raise ValueError('Ruta inválida en el ZIP.')
    z.extractall(raiz)@FUENTE@
if VERSION not in json.loads((raiz/'training/versiones.json').read_text(encoding='utf8')):
    raise RuntimeError('Ese ZIP no conoce la %s. Usa el más reciente de GitHub.' % VERSION)
SALIDA.mkdir(exist_ok=True)
if not propio.is_file():
    propio.write_bytes(paquete)
ficha['complemento'] = next(l.split('=', 1)[1].strip() for l in (raiz/'owen/metadata.txt').read_text(encoding='utf8').splitlines() if l.startswith('version='))
(SALIDA/'ejecucion.json').write_text(json.dumps(ficha, indent=1))
os.chdir(raiz)
print('Código tomado de', origen, '· Owen', ficha['complemento'])


def run(*args):
    subprocess.run([sys.executable, *map(str, args)], check=True, cwd=raiz)@PUNTOS@
'''), ("md", '''
## 3. Instala los paquetes
'''), ("code", '''
run('-m', 'pip', 'install', '-q', 'unsloth', 'sentencepiece', 'sacremoses')
run('-c', 'import torch, unsloth, trl, peft, transformers; assert torch.cuda.is_available(), "sin GPU"; '
    'print("torch", torch.__version__, "· transformers", transformers.__version__, "· trl", trl.__version__, "·", torch.cuda.get_device_name(0))')
(SALIDA/'dependencias.txt').write_text(subprocess.check_output([sys.executable, '-m', 'pip', 'list', '--format=freeze'], text=True))
'''), ("md", '''
## 4. Prepara los ejemplos, el examen y la traducción

Las preguntas del examen están escritas a mano y no aparecen en el entrenamiento.
'''), ("code", '''
datos = raiz/'training/data'
PARTES = ('train', 'val', 'test', 'reserva')
@EXTRAS@marca, guardados = SALIDA/'datos.json', SALIDA/'datos.zip'

# Hay ejemplos que llevan la fecha del día («los sismos hasta hoy»). Se preparan siempre con la del día en que empezó la ejecución:
# si no, al continuar otro día saldrían distintos.
(TRABAJO/'con_fecha.py').write_text("""
import datetime, os, runpy, sys
DIA, Fecha, Hora = datetime.date.fromisoformat(sys.argv[1]), datetime.date, datetime.datetime


class EsFecha(type):
    def __instancecheck__(cls, x):
        return isinstance(x, Fecha)


class EsHora(type):
    def __instancecheck__(cls, x):
        return isinstance(x, Hora)


class date(Fecha, metaclass=EsFecha):
    @classmethod
    def today(cls):
        return cls(DIA.year, DIA.month, DIA.day)


class datetime_(Hora, metaclass=EsHora):
    @classmethod
    def now(cls, tz=None):
        return cls(DIA.year, DIA.month, DIA.day, 12, tzinfo=tz)

    @classmethod
    def today(cls):
        return cls.now()


datetime.date, datetime.datetime = date, datetime_
sys.argv = sys.argv[2:]
sys.path.insert(0, os.path.dirname(os.path.abspath(sys.argv[0])))
runpy.run_path(sys.argv[0], run_name='__main__')
""", encoding='utf8')


def huellas():
    return {n: hashlib.sha256((datos/(n + '.jsonl')).read_bytes()).hexdigest() for n in @PARTES@}@HUELLAS@


def preparar(dia):
    shutil.rmtree(datos, ignore_errors=True)
    run(TRABAJO/'con_fecha.py', dia, 'training/preparar_mapas.py', '--version', VERSION, '--conversations', @BASE@, '--seed', 2030, '--out', datos)
    resumen = json.loads((datos/'resumen_mapas.json').read_text())
    for parte, cuentas in resumen.items():
        print(parte, sum(cuentas.values()), 'filas ·', len(cuentas), 'temas')
    (SALIDA/'resumen_datos.json').write_text(json.dumps(resumen, indent=1))
    run('-u', 'training/translate_dataset.py', '--fraction', '0.30', '--cache', SALIDA/'traducciones.jsonl')
    run('training/preparar_mapas.py', '--version', VERSION, '--out', datos, '--verify')
    return huellas()


def recuperar():
    """Los ejemplos con los que empezó esta ejecución, si están guardados y completos."""
    try:
        with zipfile.ZipFile(guardados) as z:
            datos.mkdir(parents=True, exist_ok=True)
            for n in PARTES:
                (datos/(n + '.jsonl')).write_bytes(z.read(n + '.jsonl'))@RECUPERAR@
        return huellas() == json.loads(marca.read_text())
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        return False


if recuperar():
    print('Uso los mismos ejemplos con los que empezó esta ejecución.')
else:
    antes = json.loads(marca.read_text()) if marca.is_file() else None
    dias = [datetime.datetime.strptime(SALIDA.name[:8], '%Y%m%d').date()]
    if antes:           # si la preparación terminó otro día, también se prueba con ése
        dias.append(datetime.datetime.fromtimestamp(marca.stat().st_mtime, datetime.timezone.utc).date())
    for dia in dict.fromkeys(dias):
        nuevas = preparar(dia)
        if antes in (None, nuevas):
            break
    else:
        raise RuntimeError('Los ejemplos no salieron iguales que al empezar (%s; días probados: %s). No continúo para no mezclar entrenamientos y '
                           'tu avance sigue guardado: @AVISO@.'
                           % (', '.join(n for n in antes if antes[n] != nuevas[n]), ', '.join(map(str, dict.fromkeys(dias)))))
    temporal = SALIDA/'datos.tmp'
    with zipfile.ZipFile(temporal, 'w', zipfile.ZIP_DEFLATED) as z:
        for n in PARTES:
            z.write(datos/(n + '.jsonl'), n + '.jsonl')@GUARDAR@
    temporal.replace(guardados)
    marca.write_text(json.dumps(nuevas))
examen = sum(1 for _ in (datos/'reserva.jsonl').open(encoding='utf8'))
print('Listo en %.0f minutos · examen de %d preguntas' % ((time.time() - INICIO) / 60, examen))
'''), ("md", '''
## 5. Entrena, exporta y compara

Es la parte larga. Guarda un punto de control cada 25 pasos.
'''), ("code", '''
run('-u', 'training/train.py', '--init-adapter', previo, @PERFIL@'--lr', '1e-4', '--epochs', '1', '--eval', @EVAL@, '--save-steps', '25',
    '--name', 'owen-1.7b-' + VERSION, '--out', SALIDA, '--max-hours', HORAS, '--started', INICIO)
'''), ("md", '''
## 6. Cómo quedó
'''), ("code", '''
if not (SALIDA/'resultado.json').is_file():
    print('=' * 90 + '\\nFALTA CONTINUAR: se acabó el tiempo de la sesión y todo quedó guardado. Vuelve a dar «Ejecutar todas».\\n' + '=' * 90)
else:
    informe = json.loads((SALIDA/'resultado.json').read_text())
    print('Antes  ', informe['base'])
    print('Después', informe['tuned'])
    print(informe.get('tuned_report') or '')@INFORME@
    gguf = SALIDA/('owen-1.7b-%s-Q4_K_M.gguf' % VERSION)
    with gguf.open('rb') as stream:
        ficha['sha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    (SALIDA/'ejecucion.json').write_text(json.dumps(ficha, indent=1))
    shutil.rmtree(SALIDA/'checkpoints', ignore_errors=True)      # ya no hacen falta y ocupan tu Drive
    print('=' * 90 + '\\nTERMINADO. @FINAL@ el archivo resultado.json de %s\\n' % SALIDA + '=' * 90)
    print(gguf.name, ficha['sha256'], '· para publicar: --tool-api 2 --min-plugin', ficha['complemento'])
''')]


def notebook(version, ref=None, *, t4=False):
    info = VERSIONS[version]
    route = "base" in info
    revised = route or version == "v14"
    v16 = version == "v16"
    if t4 and not v16:
        raise ValueError("El acceso alternativo T4 corresponde a la v16.")
    ref = ref or {"v14": REVISION_V14, "v15": REVISION_V15, "v16": REVISION_V16}.get(version, REVISION_RUTA if route else "main")
    archivo = "owen-v15-v19-fuentes.zip" if route else "owen-entrenamiento.zip"
    config = "json.loads(config.read_text(encoding='utf8')).get(VERSION, {})"
    antiguo = "not " + config + (".get('base')" if route else ".get('adelanto')")
    elegir = "Menú **Entorno de ejecución › Cambiar tipo de entorno de ejecución › GPU T4** › Guardar."
    reanudar = "**Si Colab se desconecta,** vuelve a hacer lo mismo: continúa donde se quedó, porque todo se guarda en tu Drive."
    if version == "v15":
        antiguo = "'decisiones' not in " + config + ".get('familias', [])"
    if v16:
        antiguo = config + ".get('generadores', {}).get('planes') != 'planes_variados'"
        elegir = ("En **Entorno de ejecución › Cambiar tipo de entorno de ejecución**, comprueba que está seleccionada la **T4**."
                  if t4 else "Prueba primero la **A100**. Si Colab no conecta, elige **Entorno de ejecución › Cambiar tipo de entorno de ejecución › T4** y guarda.")
        reanudar = ("**Una sola sesión a la vez.** La primera celda acepta A100 o T4 y muestra la GPU que recibió. "
                    "Si se interrumpe, abre la v16 con la misma cuenta y ejecuta todas las celdas. "
                    "Ambas tarjetas recuperan el avance guardado en `owen-entrenamiento-v16`.")
    values = {
        "@URL@": ("https://codeload.github.com/@REPO@/zip/@REF@" if revised else
                  "https://raw.githubusercontent.com/@REPO@/@REF@/entrenamiento/owen-entrenamiento.zip"),
        "@ARCHIVO@": f"owen-{version}-fuentes.zip" if version in ("v14", "v15", "v16") else archivo,
        "@ELEGIR@": elegir,
        "@REANUDAR@": reanudar,
        "@CUDA@": "" if v16 else "os.environ['CUDA_VISIBLE_DEVICES'] = '0'\n",
        "@GPU@": (GPU_V16 if v16 else GPU_ANTERIOR).strip(),
        "@REGISTRO_GPU@": "\nficha.setdefault('sesiones_gpu', []).append(nombre_gpu)" if v16 else "",
        "@PERFIL@": "'--colab-gpu', TARJETA, " if v16 else "",
        "@PUNTOS@": "" if v16 else PUNTOS_ANTERIORES.rstrip(),
        "@FUENTE@": FUENTE.rstrip() if revised else "",
        "@ANTIGUO@": antiguo,
        "@LINEA@": " · 1.7B\n\nUn ajuste de una época con el LoRA anterior. Revisa sus resultados antes de empezar." if route else "",
        "@SIGUIENTE@": ("Compara el GGUF con la versión anterior en QGIS. Este cuaderno termina aquí." if route else
                         "Entrena la versión siguiente después de revisarlo."),
        "@PESOS@": ("next(previo/f for f in ('adapter_model.safetensors', 'adapter_model.bin') if (previo/f).is_file())"
                    if route else "next(previo.glob('adapter_model.*'))"),
        "@CONTINUIDAD@": CONTINUIDAD.rstrip() if route else "",
        "@EXIGIR_HUELLA@": ("\nif not huella_guardada:\n    raise RuntimeError('Falta la huella del adaptador. "
                            "Recupera el resultado.json original de la v15.')" if v16 else ""),
        "@PARTES@": "PARTES" if v16 else "('train', 'val', 'test')",
        "@BASE@": str(info.get("base", 5000)),
        "@EVAL@": "examen + 60" if route else "max(220, examen + 100)",
        "@ANTERIOR@": ANTERIOR_V14.rstrip() if version == "v14" else "",
        "@HUELLAS@": " | {n: hashlib.sha256((datos/n).read_bytes()).hexdigest() for n in EXTRAS}" if revised else "",
        "@INFORME@": INFORME_V14.rstrip() + (PASOS_V15.rstrip() if version in ("v15", "v16") else "") if revised else "",
        "@EXTRAS@": "EXTRAS = ('estrena.json', '.incremental')\n" if revised else "",
        "@RECUPERAR@": "\n            for n in EXTRAS:\n                (datos/n).write_bytes(z.read(n))" if revised else "",
        "@GUARDAR@": "\n        for n in EXTRAS:\n            z.write(datos/n, n)" if revised else "",
        "@ENTREGA@": "revisa" if revised else "manda a Claude",
        "@AVISO@": "revisa la fecha y las huellas" if revised else "manda una captura a Claude",
        "@FINAL@": "Revisa" if revised else "Manda a Claude",
        "@V@": version, "@ANTES@": info["desde"], "@QUE@": WHAT[version], "@REPO@": REPO, "@REF@": ref,
    }
    cells = []
    for kind, text in CELLS:
        for key, value in values.items():
            text = text.replace(key, value)
        cell = dict(cell_type="markdown" if kind == "md" else "code", metadata={}, source=text.strip("\n").splitlines(True))
        if kind == "code":
            cell.update(execution_count=None, outputs=[])
        cells.append(cell)
    gpu = "A100" if v16 and not t4 else "T4"
    meta = dict(accelerator="GPU", colab=dict(gpuType=gpu, provenance=[]), kernelspec=dict(display_name="Python 3", name="python3"),
                language_info=dict(name="python"))
    return json.dumps(dict(nbformat=4, nbformat_minor=0, metadata=meta, cells=cells), ensure_ascii=False, indent=1) + "\n"


def readme():
    meta = configparser.ConfigParser(interpolation=None)
    meta.read(ROOT / "owen/metadata.txt", encoding="utf8")
    rows = "\n".join("| %d | **%s** | [Abrir en Colab](https://colab.research.google.com/github/%s/blob/main/entrenamiento/owen_%s_colab.ipynb) | %s | %s |" % (
        n, v, REPO, v, i["desde"], WHAT[v][0].upper() + WHAT[v][1:]) for n, (v, i) in enumerate(VERSIONS.items(), 1))
    return README % dict(rows=rows, version=meta["general"]["version"], repo=REPO, revision=REVISION_V14,
                         v15=REVISION_V15, v16=REVISION_V16, ruta=REVISION_RUTA)


README = '''# Entrenar a Owen en Google Colab

**Se entrenan en este orden**, porque cada versión parte del modelo que dejó la anterior.
De v15 a v19 se mantiene una sola línea de **1.7B**. Conserva el adaptador LoRA y el informe en Drive.

Para **v16** abre [A100](https://colab.research.google.com/github/%(repo)s/blob/main/entrenamiento/owen_v16_colab.ipynb) primero. Si Colab no puede asignarla, usa [T4](https://colab.research.google.com/github/%(repo)s/blob/main/entrenamiento/owen_v16_t4_colab.ipynb). Son dos accesos a la misma ejecución. Usa uno a la vez con la misma cuenta de Drive.

| Orden | Versión | Cuaderno | Necesita | Qué aprende |
|---|---|---|---|---|
%(rows)s

## Cómo se usa

1. Toca **Abrir en Colab** e inicia sesión con la cuenta de Google donde están los entrenamientos anteriores.
2. En **Entorno de ejecución › Cambiar tipo de entorno de ejecución** comprueba la GPU. En v16 se prefiere A100 y se admite T4. En las demás versiones elige T4.
3. Menú **Entorno de ejecución › Ejecutar todas**. Acepta el permiso de Drive y deja la pestaña abierta.
4. Si se desconecta, repite los pasos 2 y 3: continúa donde se quedó.
5. Revisa el `resultado.json` de la carpeta de ejecución en `Mi unidad/owen-entrenamiento-<versión>` antes de continuar.
   Desde la v14 compara los aciertos por familia, las pérdidas y las omisiones. Consulta el [diagnóstico de v14](../docs/validacion/V14.md) y la [guía de v15 a v19](../docs/validacion/V15_V19.md).

## El ZIP

La **v14** obtiene [el código fuente verificado](https://codeload.github.com/%(repo)s/zip/%(revision)s) de GitHub y conserva una copia en Drive.
Si falla la descarga automática, sube ese archivo como **owen-v14-fuentes.zip** a Mi unidad.

La **v15** usa [la revisión posterior a la prueba de v14](https://codeload.github.com/%(repo)s/zip/%(v15)s). Si la descarga falla, guárdala en Mi unidad como **owen-v15-fuentes.zip**. Si ya empezaste con el cuaderno anterior, conserva su carpeta y usa ese mismo cuaderno para reanudarlo.

La **v16** usa [la misma revisión en ambas GPU](https://codeload.github.com/%(repo)s/zip/%(v16)s). Si la descarga falla, guárdala en Mi unidad como **owen-v16-fuentes.zip**.

De la **v17 a la v19** se usa [esta revisión](https://codeload.github.com/%(repo)s/zip/%(ruta)s). Si la descarga falla, guárdala en Mi unidad como **owen-v15-v19-fuentes.zip**.

Las versiones **v12 y v13** usan [`owen-entrenamiento.zip`](https://github.com/%(repo)s/raw/main/entrenamiento/owen-entrenamiento.zip) (Owen %(version)s).
**No hace falta bajarlo**, los cuadernos lo toman solos de aquí. Si uno no pudiera, súbelo a `Mi unidad` y vuelve a ejecutar.

## Lo que hay que saber

- Las órdenes desde el celular (QField y Telegram) no llevan cuaderno: usan las mismas herramientas, no hay nada que enseñarle al modelo.
- Los mapas dibujados y la simbología avanzada pasaron de la v18 a la v19: así las dos quedan de un tamaño parecido.
- Cada ejecución guarda en Drive el código exacto y los ejemplos con los que empezó, así que actualizar esta carpeta no afecta a una que va a la mitad.
- Los cuadernos los escribe `training/hacer_cuadernos.py`; lo que estrena cada versión y su refuerzo están en `training/versiones.json`.
'''


def write_notebooks(target, version, ref=None):
    path = target / ("owen_%s_colab.ipynb" % version)
    path.write_text(notebook(version, ref), encoding="utf8")
    if version == "v16":
        (target / "owen_v16_t4_colab.ipynb").write_text(notebook(version, ref, t4=True), encoding="utf8")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", choices=list(VERSIONS))
    parser.add_argument("--commit")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.commit:
        if not (args.version and args.out and re.fullmatch("[0-9a-f]{40}", args.commit)):
            parser.error("--commit lleva el SHA completo, --version y --out")
        path = write_notebooks(args.out, args.version, args.commit)
        return print("OK ·", path)
    if args.version:
        target = args.out or OUT
        target.mkdir(exist_ok=True, parents=True)
        write_notebooks(target, args.version)
        (target / "README.md").write_text(readme(), encoding="utf8")
        return print("OK · cuaderno", args.version)
    OUT.mkdir(exist_ok=True)
    for v in VERSIONS:
        write_notebooks(OUT, v)
    package(OUT / "owen-entrenamiento.zip")
    (OUT / "README.md").write_text(readme(), encoding="utf8")
    print("OK · %d cuadernos · ZIP de %.1f MB" % (len(VERSIONS), (OUT / "owen-entrenamiento.zip").stat().st_size / 1e6))


if __name__ == "__main__":
    main()
