# Owen 🦉: asistente de IA local y gratuito para QGIS

<img src="copiloto/resources/owen.svg" width="96" alt="Owen">

> **Owen** es «Qwen» sin la colita de la Q (el modelo en que se basa) y suena a *owl*, búho. Su mascota tiene iris de curvas de nivel y el pico en forma de pin de mapa.
> El paquete interno sigue llamándose `copiloto` para conservar la configuración y los modelos descargados.

Owen añade una **pestaña lateral «Owen»** en el borde derecho de QGIS. Al pulsarla se abre o se cierra un
chat donde puedes pedir tareas en español: «pinta México de verde», «buffer de 500 m a escuelas»,
«oculta la capa ríos», «¿cuántas entidades tiene municipios?». El asistente las ejecuta con
**herramientas controladas de PyQGIS**.

- **Todo se instala desde el complemento.** No hace falta Ollama, ni claves de API, ni cuentas, ni otros programas.
  La primera vez descarga el motor (llama.cpp, unos 30 MB) y un modelo pequeño. Después funciona **sin Internet**.
- **Ligero.** Las órdenes comunes las resuelve un motor de reglas que no ocupa espacio. Para el resto basta un
  modelo de ~1.1 GB, que es el recomendado para equipos con 8 GB de RAM.
- **Privado.** Tus datos no salen del equipo.
- **Tú decides.** Los cambios se muestran como un plan, se ejecutan solo si los confirmas y se pueden deshacer
  pidiendo «deshaz».
- **Aprende con el uso.** Recuerda localmente las peticiones que funcionaron y las usa como ejemplos.
  Además, se pueden añadir modelos más capaces sin reinstalar el complemento (ver [docs/MODELO.md](docs/MODELO.md)).

> Estado: **v1.0, experimental.** Hoja de ruta en [docs/PLAN.md](docs/PLAN.md).

## Instalación

1. Ejecuta `python scripts/package.py`. Se genera `dist/copiloto-1.0.0.zip`.
2. En QGIS: *Complementos → Administrar e instalar complementos → Instalar a partir de ZIP*.
3. Pulsa la pestaña **Copiloto** a la derecha. La primera vez se abre la configuración:
   elige el modelo (se marca el recomendado según tu RAM), pulsa **Instalar** y espera a que termine la descarga.
   La descarga se puede cancelar y reanudar.
4. Mientras tanto, o si prefieres no descargar nada, el **modo reglas** ya funciona.

### Modelos disponibles

| Modelo | Descarga | RAM recomendada | Para qué |
|---|---|---|---|
| Mínimo: Qwen3 0.6B | 0.64 GB | 4 GB | Órdenes simples |
| **Ligero: Qwen3 1.7B** | **1.1 GB** | **6–8 GB** | **Recomendado con 8 GB** |
| Equilibrado: Qwen3 4B Instruct | 2.5 GB | 12 GB | Tareas de varios pasos |

### Instalación sin Internet

Copia el motor en `copiloto/bundled/runtime/` (la carpeta descomprimida de llama.cpp) y el `.gguf` en
`copiloto/bundled/models/`. Después ejecuta `python scripts/package.py --offline`. El ZIP resultante no descarga nada.

## Qué sabe hacer

Tiene 54 herramientas tipadas. En cada petición, el modelo recibe en detalle solo las relevantes
(`core/router.py`) y el resto solo por nombre, que puede consultar con `describe_tools`. Así funciona como un MCP,
pero con un modelo pequeño.

| Área | Herramientas | Ejemplos |
|---|---|---|
| Consulta | `list_layers`, `inspect_layer`, `find_features` (tolera acentos y errores), `sample_distinct_values`, `field_statistics` | «¿qué capas hay?», «¿cuál es la población máxima?» |
| Vista | `zoom_to_features`, `zoom_to_layer`, `select_features`, `set_layer_visibility` | «acércate a Jalisco», «oculta la capa ríos» |
| Estilo | `color_features`, `set_layer_style`, `set_categorized_style`, `set_graduated_style`, `set_labels`, `set_layer_opacity`, `set_raster_style` | «pinta CDMX de azul», «colorea los estados por región», «graduada de municipios por POBTOT en 5 clases», «etiqueta estados con NOMGEO» |
| Capas | `rename_layer`, `remove_layer`, `extract_to_new_layer`, filtros, `add_layer_from_file`, `add_basemap`, `set_project_crs` | «renombra la capa X a Y», «crea una capa con Tamaulipas» |
| Layouts | `create_layout`, `rename_layout`, `duplicate_layout`, `delete_layout`, `set_layout_page_size`, `add_layout_guides`, `add_layout_map`, `set_layout_map`, `add_layout_label`, `add_layout_legend`, `add_layout_scalebar`, `add_layout_north_arrow`, `add_layout_picture`, `add_map_grid`, `move_layout_item`, `export_layout`… | «cambia el nombre del layout a "Mapa 2024"», «ponle título, leyenda, escala y norte», «exporta a PDF» |
| Processing | `search_algorithms`, `describe_algorithm`, `run_processing`: **todos** los algoritmos de QGIS (vector, ráster, GDAL…). Las salidas son siempre capas nuevas | «buffer de 500 m a escuelas», «calcula la pendiente del DEM» |
| Código (opcional) | `run_pyqgis`: desactivado por defecto. Siempre muestra el código y pide confirmación | Lo que no cubra ninguna herramienta |

Todo lo que modifica el proyecto se confirma antes de ejecutarse, y casi todo se puede revertir pidiendo «deshaz».
Processing nunca sobrescribe datos y bloquea los algoritmos que modifican fuentes en su lugar o usan la red.

## Flujos de trabajo (v1.3)

Owen entiende **listas de tareas** y arma un solo plan para confirmar. Por ejemplo:

```
Inspecciona todos los archivos. Comprueba sus sistemas de coordenadas. Organiza las capas en grupos.
Calcula pendientes del terreno. Genera un sombreado del relieve. Calcula la densidad de drenaje.
Calcula estadísticas de uso de suelo y vegetación dentro de la cuenca.
Identifica las localidades próximas a la red hidrográfica. Genera mapas temáticos de los resultados.
Guarda todos los productos en una estructura organizada de carpetas.
```

Identifica cada capa por su papel (cuenca, DEM, red hidrográfica, uso de suelo, localidades) a partir de su nombre y su
geometría. Si falta alguna, pregunta. Los productos quedan en `Owen_resultados/<fecha>/` con las carpetas
`vectores`, `raster`, `tablas` y `mapas`. Lo hacen el planificador `core/planner.py` y las herramientas de
`tools/analysis_tools.py`. Hay una prueba de integración que ejecuta el flujo completo contra QGIS.

## Cómo funciona

```
Pestaña «Copiloto» ─► ChatDock ─► Agent (protocolo JSON) ─► HybridProvider [hilo aparte]
                                                    ├─ RulesProvider (0 MB, primero)
                                                    └─ LlamaCppProvider ─► llama-server local (127.0.0.1)
       resultados ◄─ ToolRegistry (valida) ─► QgisTools (PyQGIS, hilo principal)
```

| Carpeta | Contenido |
|---|---|
| `copiloto/core/` | Agente, protocolo, prompts, texto y memoria (código puro, se prueba sin QGIS) |
| `copiloto/providers/` | `rules.py`, `hybrid.py`, `llamacpp.py` (motor integrado) y `ollama.py` (opción avanzada) |
| `copiloto/installer/` | Descargas reanudables con verificación SHA-256, catálogo y datos del equipo |
| `copiloto/tools/` | Registro de herramientas y sus implementaciones en PyQGIS |
| `copiloto/ui/` | Pestaña lateral, chat, configuración e hilos de trabajo |

Los datos se guardan en la carpeta del perfil de QGIS, en `copiloto/`: `runtime/`, `models/`, `memoria.jsonl` y `logs/`.

## Modelo propio para QGIS

En `training/` está todo lo necesario para entrenar **gratis en Google Colab** un modelo especializado: generador
de ~3,600 ejemplos, cuaderno de entrenamiento, evaluación antes y después, y publicación en el catálogo.
Guía: [training/README.md](training/README.md).

## Desarrollo

```bash
python -m unittest discover -s tests -v   # pruebas del núcleo (no requieren QGIS)
# Con QGIS instalado (Linux): prueba cada herramienta y la interfaz contra QGIS real
QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests/integration -v
python scripts/package.py
```

Los registros aparecen en *Ver → Paneles → Registro de mensajes*, pestaña **Copiloto**. El registro del motor
está en `<perfil>/copiloto/logs/llama-server.log`.

## Licencia

Pendiente de decidir; se sugiere GPL-2.0-or-later. Licencias de terceros: llama.cpp (MIT) y modelos Qwen3 (Apache-2.0).
