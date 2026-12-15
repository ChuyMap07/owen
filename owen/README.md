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
Your data, file paths and e-mail addresses are never sent. See [PRIVACIDAD.md](PRIVACIDAD.md).

### For plugin developers

Other plugins can give Owen their own actions with `owen.api.register_tool(...)`, or by defining a method
`owen_extension(self, api)`. Plugins that do neither can still be used through their menus.

### License

GNU GPL v2 or later. Author: **Jesús Mora**.

### Credits

Owen is built on the work of these projects and authors (thank you!). Nothing is bundled in the ZIP except
the texts marked *(included)*; everything else is downloaded only when you turn it on.

| Component | Authors | License |
|---|---|---|
| Owen's language model (`owen-1.7b-v6`) | Fine-tuned by Jesús Mora from [Qwen3-1.7B](https://huggingface.co/Qwen/Qwen3-1.7B) (Qwen team, Alibaba Cloud) with [Unsloth](https://github.com/unslothai/unsloth) | Apache-2.0 |
| Sanzo Wada colour palettes (`resources/palettes`) | 348 combinations from *A Dictionary of Color Combinations* (Seigensha), after Sanzo Wada's *Haishoku Soukan* (1933–34); digital values from [dictionary-of-colour-combinations](https://github.com/mattdesl/dictionary-of-colour-combinations) by Matt DesLauriers, based on [sanzo-wada](https://github.com/dblodorn/sanzo-wada) by Dain M. Blodorn Kim | MIT (data); see `CREDITOS_WADA.md` |
| Maps of other countries (downloaded by the user, not included) | Instituto Geográfico Agustín Codazzi (IGAC, Colombia), Instituto Brasileiro de Geografia e Estatística (IBGE, BC250 2025), Instituto Geográfico Nacional del Perú (IGN, IDEP) and Instituto Geográfico Nacional de Argentina (IGN), through their public WFS/ArcGIS services | Each institution's open-data terms; the LEEME_Owen.txt of every sheet cites the source |
| List of Brazil 1:250 000 sheets (`resources/indices/brasil_folhas_250k.json`) | Computed by Owen from the IBGE systematic nomenclature, keeping the sheets that touch Brazil in Natural Earth 1:10m (via world-atlas, ISC) | Natural Earth: public domain |
| Sheet indexes of Colombia, Peru and Argentina (`resources/indices/paises/`) | Downloaded from the public services of IGAC (grid `carto100000grillaanterior`), IGN Perú (`CEMPALME_PERÚ100K`, IDEP) and IGN Argentina (`ign:cartas_*`); Argentine sheets simplified to ~100 m | Each institution's open-data terms, source cited |
| Training translations (en/pt/fr) | [M2M100](https://huggingface.co/facebook/m2m100_1.2B) (Meta AI) | MIT |
| Local engine | [llama.cpp](https://github.com/ggml-org/llama.cpp) (ggml-org) | MIT |
| Image understanding | [Qwen2.5-VL-3B-Instruct](https://huggingface.co/Qwen/Qwen2.5-VL-3B-Instruct) (Qwen team), GGUF by ggml-org | Qwen Research License (non-commercial) |
| Voice dictation | [Whisper](https://github.com/openai/whisper) (OpenAI) via [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (SYSTRAN) | MIT |
| GeoAI models: trees, cars, planes, oil tanks, buildings, land cover, roads | [PUT Vision – Deepness Model Zoo](https://qgis-plugin-deepness.readthedocs.io/en/latest/main/main_model_zoo.html), Poznan University of Technology; redistributed with their permission | see Model Zoo |
| GeoAI model: ships | [Artur Woźniak](https://github.com/ArturWoz/ship-detection) (YOLOv8) | AGPL-3.0 |
| OCR and PDF reading | [RapidOCR](https://github.com/RapidAI/RapidOCR) (PaddleOCR models), [PyMuPDF](https://github.com/pymupdf/PyMuPDF) (Artifex) | Apache-2.0, AGPL-3.0 |
| Model runtime | [ONNX Runtime](https://github.com/microsoft/onnxruntime) (Microsoft), [OpenCV](https://github.com/opencv/opencv-python) | MIT, Apache-2.0 |
| Geocoding and nearby places | [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, via Nominatim and Overpass | ODbL |
| QGIS User Manual *(included)* | [QGIS documentation contributors](https://github.com/qgis/QGIS-Documentation) | CC BY-SA 3.0 |
| Spanish word list *(included)* | [wordfreq](https://github.com/rspeer/wordfreq) (Robyn Speer) | CC BY-SA 4.0 |

Full licence texts and checksums of the hosted copies: [owen-modelos](https://github.com/ChuyMap07/owen-modelos).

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
las rutas de tus archivos ni correos. Detalles en [PRIVACIDAD.md](PRIVACIDAD.md).

### Licencia

GNU GPL v2 o posterior. Autor: **Jesús Mora**.

### Créditos

Owen se apoya en el trabajo de estos proyectos y personas (¡gracias!). El ZIP no incluye nada de ellos salvo
los textos marcados *(incluido)*; lo demás se descarga solo cuando activas esa función.

| Componente | Autores | Licencia |
|---|---|---|
| Modelo de lenguaje de Owen (`owen-1.7b-v6`) | Afinado por Jesús Mora a partir de [Qwen3-1.7B](https://huggingface.co/Qwen/Qwen3-1.7B) (equipo Qwen, Alibaba Cloud) con [Unsloth](https://github.com/unslothai/unsloth) | Apache-2.0 |
| Paletas de color de Sanzo Wada (`resources/palettes`) | 348 combinaciones de *A Dictionary of Color Combinations* (Seigensha), basado en *Haishoku Soukan* de Sanzo Wada (1933–34); valores digitales de [dictionary-of-colour-combinations](https://github.com/mattdesl/dictionary-of-colour-combinations) de Matt DesLauriers, sobre [sanzo-wada](https://github.com/dblodorn/sanzo-wada) de Dain M. Blodorn Kim | MIT (datos); ver `CREDITOS_WADA.md` |
| Cartografía de otros países (la descarga el usuario, no viene incluida) | Instituto Geográfico Agustín Codazzi (IGAC, Colombia), Instituto Brasileiro de Geografia e Estatística (IBGE, BC250 2025), Instituto Geográfico Nacional del Perú (IGN, IDEP) e Instituto Geográfico Nacional de Argentina (IGN), por sus servicios públicos WFS/ArcGIS | Términos de datos abiertos de cada institución; el LEEME_Owen.txt de cada hoja cita la fuente |
| Lista de folhas 1:250 000 de Brasil (`resources/indices/brasil_folhas_250k.json`) | Calculada por Owen con la nomenclatura sistemática del IBGE, quedándose con las folhas que tocan Brasil en Natural Earth 1:10m (vía world-atlas, ISC) | Natural Earth: dominio público |
| Índices de hojas de Colombia, Perú y Argentina (`resources/indices/paises/`) | Bajados de los servicios públicos del IGAC (grilla `carto100000grillaanterior`), IGN Perú (`CEMPALME_PERÚ100K`, IDEP) e IGN Argentina (`ign:cartas_*`); las de Argentina simplificadas a ~100 m | Términos de datos abiertos de cada institución, con la fuente citada |
| Traducción de los ejemplos (en/pt/fr) | [M2M100](https://huggingface.co/facebook/m2m100_1.2B) (Meta AI) | MIT |
| Motor local | [llama.cpp](https://github.com/ggml-org/llama.cpp) (ggml-org) | MIT |
| Entender imágenes | [Qwen2.5-VL-3B-Instruct](https://huggingface.co/Qwen/Qwen2.5-VL-3B-Instruct) (equipo Qwen), GGUF de ggml-org | Qwen Research License (no comercial) |
| Dictado por voz | [Whisper](https://github.com/openai/whisper) (OpenAI) con [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (SYSTRAN) | MIT |
| Modelos de IA: árboles, autos, aviones, tanques, edificios, cobertura, caminos | [PUT Vision – Deepness Model Zoo](https://qgis-plugin-deepness.readthedocs.io/en/latest/main/main_model_zoo.html), Universidad Tecnológica de Poznan; redistribuidos con su permiso | ver Model Zoo |
| Modelo de IA: barcos | [Artur Woźniak](https://github.com/ArturWoz/ship-detection) (YOLOv8) | AGPL-3.0 |
| OCR y lectura de PDF | [RapidOCR](https://github.com/RapidAI/RapidOCR) (modelos de PaddleOCR), [PyMuPDF](https://github.com/pymupdf/PyMuPDF) (Artifex) | Apache-2.0, AGPL-3.0 |
| Ejecución de modelos | [ONNX Runtime](https://github.com/microsoft/onnxruntime) (Microsoft), [OpenCV](https://github.com/opencv/opencv-python) | MIT, Apache-2.0 |
| Geocodificación y lugares cercanos | Colaboradores de [OpenStreetMap](https://www.openstreetmap.org/copyright), vía Nominatim y Overpass | ODbL |
| Manual de usuario de QGIS *(incluido)* | [Colaboradores de la documentación de QGIS](https://github.com/qgis/QGIS-Documentation) | CC BY-SA 3.0 |
| Lista de palabras en español *(incluido)* | [wordfreq](https://github.com/rspeer/wordfreq) (Robyn Speer) | CC BY-SA 4.0 |

Textos completos de las licencias y sumas SHA-256 de las copias publicadas: [owen-modelos](https://github.com/ChuyMap07/owen-modelos).
