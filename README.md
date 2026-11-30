# Owen — local AI assistant for QGIS / asistente de IA local para QGIS

*[English](#english) · [Español](#español)*

---

## English

Owen adds a **chat panel** to QGIS. You ask for GIS tasks in plain **Spanish, English, Portuguese or French** and Owen carries them out with
controlled PyQGIS tools. Every change is shown
before it is applied and can be undone.

### What it can do

- **Styling and labels:** single, categorized, graduated and proportional symbols, colors, labels, base maps.
- **Analysis and geoprocessing:** buffers, clips, intersections, dissolves, joins, field calculator, statistics,
  raster analysis (slope, contours, NDVI…), and any Processing algorithm, including those from other plugins.
- **Data:** attribute queries, filters, selections, SQL against GeoPackage/PostGIS, virtual layers, charts.
- **Layouts:** create layouts with map, title, legend, scale bar and north arrow, and export them to PDF or images.
- **Any plugin:** Owen reads the QGIS menus and toolbars (including those of every installed plugin), opens the
  entry you ask for and fills in its window. You review it and press OK yourself.
- **Modes:** *Actions*, *Help* (with the QGIS User Manual available offline), *Code* (PyQGIS scripts you review
  before running), *SQL* and *Errors* (explains error messages).
- **Optional extras:** voice (read aloud and dictation), questions about images (screenshots, maps) and GeoAI models.

### Requirements

- **QGIS 3.28 to 4.x** on **Windows, macOS or Linux**.
- About **6 GB of RAM** for the default model, and **~1.2 GB of disk** (engine and model).
- Internet only for the first setup.

Everything runs **on your computer**. Common commands are solved by built-in rules. The rest uses a small
language model run by [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT). On first use Owen asks for
confirmation and then downloads:

- the llama.cpp engine for your system, from its official GitHub release;
- a GGUF model of about 1 GB (Apache-2.0), from GitHub or Hugging Face.

Each file is checked with SHA-256. No API keys or accounts are needed, and afterwards Owen works offline.
Owen uses its own trained model. When a new version is published, Owen offers to update it once a day: the
new model is downloaded and verified, and then the previous one is deleted.

Optional features download extra Python packages from PyPI only when you turn them on:

| Feature | Packages |
|---|---|
| Dictation | `faster-whisper`, `sounddevice` |
| GeoAI | `onnxruntime`, `opencv-python-headless` |
| PDF maps | `pymupdf` |

The image model (~2.6 GB) is downloaded only if you use images.

| System | Notes |
|---|---|
| Windows | Works out of the box. Read-aloud uses the voices installed in Windows. |
| macOS | Apple Silicon and Intel. Read-aloud uses `say`. For dictation, allow microphone access to QGIS in *System Settings › Privacy & Security › Microphone*. |
| Linux | x64 and arm64. Read-aloud uses `spd-say` or `espeak-ng`. Dictation needs PortAudio (`sudo apt install libportaudio2`). Installing optional packages needs `pip` for the Python used by QGIS (`sudo apt install python3-pip`). |

### Installation

1. In QGIS: *Plugins › Manage and Install Plugins…*, search for **Owen** and install it. While Owen is
   experimental, first tick *Settings › Show also experimental plugins*.
2. Open the **Owen** tab. On first run it offers to install the engine and the model.

You can also install it from a ZIP: *Plugins › Manage and Install Plugins… › Install from ZIP*.

### Privacy

Owen does not send your data, layers or conversations anywhere. Sharing error reports with the author is
**off by default**. If you turn it on, the failed request, the layer and field names and the error are sent.
Your data, file paths and e-mail addresses are never sent. See [PRIVACIDAD.md](owen/PRIVACIDAD.md).

### For plugin developers

Other plugins can give Owen their own actions with `owen.api.register_tool(...)`, or by defining a method
`owen_extension(self, api)`. Plugins that do neither can still be used through their menus.

### License

GNU GPL v2 or later. llama.cpp is MIT. Qwen3 models and Owen's models derived from them are Apache-2.0. The QGIS
User Manual included for the Help mode is CC BY-SA 3.0.

Author: **Jesús Mora** — [issues](https://github.com/ChuyMap07/owen/issues)

---

## Español

Owen añade un **chat** a QGIS. Pides tareas GIS con tus palabras («pinta México de verde», «buffer de 500 m a
escuelas», «¿cuántas escuelas hay por tipo?», «calcula el NDVI») y Owen las hace con herramientas controladas
de PyQGIS. Antes de aplicar un cambio te lo muestra, y todo se puede deshacer. Funciona en español, inglés,
portugués y francés: la interfaz sigue el idioma de QGIS y Owen te contesta en el idioma en que le escribas.

### Qué hace

- **Simbología y etiquetas:** única, categorizada, graduada, proporcional, colores, etiquetas y mapas base.
- **Análisis y geoprocesos:** buffers, recortes, intersecciones, disolver, uniones, calculadora de campos,
  estadísticas, ráster (pendiente, curvas de nivel, NDVI…) y cualquier algoritmo de Processing, incluidos los de
  otros complementos.
- **Datos:** consultas a la tabla, filtros, selecciones, SQL a GeoPackage y PostGIS, capas virtuales y gráficas.
- **Layouts:** crea láminas con mapa, título, leyenda, escala y norte, y las exporta a PDF o imagen.
- **Cualquier complemento:** Owen lee los menús y botones de QGIS y de todos los complementos instalados, abre el
  que pidas y llena su ventana. Tú revisas y presionas Aceptar.
- **Modos:** *Acciones*, *Ayuda* (con el manual de QGIS sin Internet), *Código* (scripts de PyQGIS que revisas
  antes de ejecutar), *SQL* y *Errores* (explica los mensajes de error).
- **Opcional:** voz (leer y dictar), preguntas sobre imágenes (capturas, mapas) y modelos de GeoIA.

### Requisitos

- **QGIS 3.28 a 4.x** en **Windows, macOS o Linux**.
- Unos **6 GB de RAM** para el modelo recomendado y **~1.2 GB de disco** (motor y modelo).
- Internet solo para la primera instalación.

Todo funciona **en tu equipo**. Las órdenes comunes se resuelven con reglas; el resto, con un modelo de lenguaje
pequeño que corre con llama.cpp. La primera vez Owen te pide confirmación y descarga:

- el motor llama.cpp para tu sistema, desde su página oficial en GitHub;
- un modelo de ~1 GB, desde GitHub o Hugging Face.

Cada archivo se verifica con SHA-256. No necesitas claves ni cuentas, y después funciona sin Internet. Owen usa
su propio modelo entrenado: cuando se publica una versión nueva te ofrece actualizarla (una vez al día) y, al
terminar la descarga, borra la anterior.

| Sistema | Notas |
|---|---|
| Windows | Funciona tal cual. |
| macOS | Apple Silicon e Intel. Para dictar, da permiso de micrófono a QGIS en *Ajustes del Sistema › Privacidad y seguridad › Micrófono*. |
| Linux | Para dictar hace falta PortAudio (`sudo apt install libportaudio2`). Para las funciones opcionales, `pip` del Python de QGIS (`sudo apt install python3-pip`). |

### Instalación

1. En QGIS: *Complementos › Administrar e instalar complementos…*, busca **Owen** e instálalo. Mientras esté
   como experimental, primero activa *Configuración › Mostrar también los complementos experimentales*.
2. Abre la pestaña **Owen**. La primera vez te ofrece instalar el motor y el modelo.

### Privacidad

Owen no envía tus datos, capas ni conversaciones. Compartir fallos con el autor viene **apagado**. Si lo
activas, se envía la petición que falló, los nombres de capas y campos y el error. Nunca se envían tus datos,
las rutas de tus archivos ni correos. Detalles en [PRIVACIDAD.md](owen/PRIVACIDAD.md).

### Licencia

GNU GPL v2 o posterior. Autor: **Jesús Mora**.
