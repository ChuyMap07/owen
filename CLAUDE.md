# Owen 🦉: contexto del proyecto (léelo primero)

Owen (antes «Copiloto») es un complemento de QGIS con un asistente de IA **local y gratuito**: un chat en una
pestaña lateral que ejecuta tareas GIS con herramientas tipadas de PyQGIS. No usa claves de API, cuentas ni
programas externos; después de la descarga inicial funciona sin Internet.

## El usuario
- Habla español. Trabaja en SIG y da **clases de cartografía**. Es no programador: hay que darle explicaciones
  claras, pasos numerados y archivos listos para usar (ZIP del complemento, cuaderno de Colab).
- Usa **QGIS 4 (Qt6) en Windows**, con unos 7–8 GB de RAM.
- Su repositorio `ChuyMap07/Copiloto` es **privado** (plugins.qgis.org exige un repositorio de código público y un
  correo real en `metadata.txt`; hoy es `noreply@example.com`: pedírselo al usuario, no inventarlo).
- Licencia del complemento: **GPL-2.0-or-later** (`LICENSE` y `copiloto/LICENSE`); aviso en `copiloto/PRIVACIDAD.md`.
- Su Google Drive está **casi lleno**; el entrenamiento necesita ~2 GB libres.
- Usa los complementos MultiMap, QuickMapServices, Índices INEGI y TerraLab.

## Estado actual (noviembre de 2026)
- Ramas de trabajo: `ccr-60722f93-lbwvk9` (hasta v1.3.0) y `ccr-32925dc0-9kphc2` (desde v1.3.1, continúa la anterior). No hay PR todavía.
- Complemento **v1.6.1**, que se genera con `python scripts/package.py` en `dist/`.
- **69 herramientas**, reglas, planificador de flujos, enrutador, protecciones, memoria y registro de fallos.
- **Modelo propio v1:** `copiloto-qgis-1.7b-Q4_K_M.gguf`, Qwen3-1.7B con LoRA entrenado en Colab T4.
  SHA-256 `68098f9e…c9997`. Autoexamen: base 46.7% → entrenado 95% (sintético) y ≈ 89% en el autoexamen real
  del usuario, una vez descontadas las variantes válidas. El usuario lo instaló con «Desde archivo…».
- **v2 entrenada** (12-nov-2026): `owen-1.7b-v2-Q4_K_M.gguf`, SHA-256 `2d85e568…6d92c91`; Colab: base 55% →
  entrenado 80% (examen con respuestas cortadas a 300 tokens, injusto para flujos). Falta el autoexamen en QGIS
  (v1 vs v2) con «Desde archivo…» de 1.6.1.
- **Pendiente inmediato: v3** con `training/train_colab.ipynb` (`VERSION='v3'`, 2000 conversaciones, más peso en
  flujos, buffer, describir algoritmos y estilos; `--skip-base-eval`), guía `docs/ENTRENAR_V3.md`. Celda 4 debe
  dar `train=4569 val=302 test=440`. Después comparar autoexamen v1/v2/v3 y registrar el mejor en el catálogo.
- Está planeado recibir **presentaciones de sus clases de cartografía** y convertir los ejercicios en reglas,
  herramientas y lecciones.
- Plan a largo plazo: `docs/ROADMAP.md`. Estamos en la fase A.

## Arquitectura (paquete `copiloto/`; el nombre interno se conserva para no perder ajustes)
- `ui/`:
  - `chat_dock.py`: panel. Enter envía. Tarjetas de plan. 👍/👎. También funciona en los diseñadores de layout.
  - `chat_view.py`: componentes visuales.
  - `side_tab.py`: pestaña vertical con el búho.
  - `setup_dialog.py`: modelos, «Desde archivo…», autoexamen, exportar fallos y modo código.
- `core/`:
  - `agent.py`: protocolo JSON `tools` / `ask` / `answer`.
  - `prompts.py`: «Eres Owen…».
  - `router.py`: herramientas relevantes en detalle y el resto como índice.
  - `guards.py`: rechaza capas inexistentes, deshacer no pedido, algoritmo distinto al pedido y geoprocesos usados
    para simbología.
  - `gis_knowledge.py`: unas 30 operaciones con sinónimos en español y el papel de cada capa.
  - `planner.py`: listas de tareas (por ejemplo, análisis de cuenca) convertidas en un solo plan.
  - `scoring.py` y `selftest.py`: autoexamen en `resources/autoexamen.jsonl`: 36 casos base fijos (comparables
    con v1 ≈ 89%) + 7 del diseñador de layouts + 3 de capas por su nombre (EXTRA en make_selftest.py). `make_selftest.py` conserva los 36 base salvo `--regenerate`.
  - `designer.py`: contexto cuando el chat vive en un diseñador de layout (lista de elementos + guía de
    herramientas). Con ese contexto el enrutador siempre incluye las herramientas de layout.
  - `feedback.py`: `fallos.jsonl`.
  - `text.py`: normalización, colores y `layer_score`/`best_layer` (capas por cómo las nombra el usuario:
    plurales, guiones bajos, siglas INEGI, sinónimos en `LAYER_SYNONYMS`). Lo usan `resolve_layer`, reglas y
    protecciones.
  - `memory.py`, `settings.py`, `paper.py`.
- `providers/`:
  - `rules.py`: reglas sin modelo; leen el contexto del sistema para capa activa, papeles de capas y lienzos.
  - `designer_rules.py`: reglas del diseñador (mover, agrandar, hoja completa, título, escala, ajustar a capa o
    entidad, quitar, textos, listar elementos).
  - `hybrid.py`: reglas primero, modelo después.
  - `llamacpp.py`: llama-server local.
  - `ollama.py`.
- `tools/`:
  - `qgis_tools.py`: base y registro de resultados.
  - `background.py`: ejecuta algoritmos de Processing como `QgsProcessingAlgRunnerTask` con un bucle de eventos
    local (no congela QGIS), avisa el progreso y permite detener (`cancel_current`). El panel ejecuta los planes
    paso a paso con `QTimer` («Paso 3/10…») y el botón ■ detiene entre pasos o dentro del algoritmo.
  - `layout_tools.py` (incluye `add_layout_shape`: formas y recuadros; `_fit_legend` calcula el tamaño real de la
    leyenda), `style_tools.py`, `layer_tools.py`, `processing_tools.py`, `view_tools.py` (lienzos),
    `analysis_tools.py` (SRC, grupos, drenaje, uso de suelo, cercanía, mapas temáticos, guardar productos) y
    `code_tool.py` (PyQGIS opcional, desactivado por defecto).
- `installer/`: descarga llama.cpp y modelos con SHA-256; «Desde archivo…» registra el .gguf en
  `local_models.json` (se usa en su sitio, sin copiar, como «Mi modelo: …»); `resources/catalog.json` (modelo por defecto
  `copiloto-qgis-1.7b`, URL pendiente en el repositorio público `ChuyMap07/copiloto-modelos`).

**Convenciones:**
- «Lienzo» = vista de mapa (canvas), no layout.
- «Mi capa», «esta capa» y «la capa de este lienzo» = capa activa.
- Owen marca como resultados las capas que crea (`mark_result`).
- Compatibilidad Qt5/Qt6: enums con `getattr` y respaldo con ámbito; QAction desde QtGui; QgsField con QVariant
  (QGIS 3) o QMetaType (QGIS 4).

## Entrenamiento (`training/`)
- `generate_dataset.py` genera unos 3,500 ejemplos (incluye `t_designer`: chat dentro del diseñador, con
  formas; y `t_layer_by_name`: capas nombradas sin decir «capa») con el **mismo prompt que en ejecución** y suma
  `casos_reales.jsonl` (28 lecciones de fallos reales, con peso x3).
- `real_cases_v1.py` crea esas lecciones.
- `tool_specs.json` se regenera con `export_tool_specs.py` (necesita QGIS). Una prueba de integración avisa si
  está desactualizado.
- `make_selftest.py` regenera el autoexamen. `train.py` y `export_gguf.py` corren en Colab (Unsloth;
  `--max-seq 6144`; exporta el GGUF **antes** de evaluar).
- Cada entrenamiento parte de **Qwen base** con la receta completa, que es acumulativa.

## Cómo probar en este contenedor
```bash
python3 -m unittest discover -s tests                     # 94 pruebas sin QGIS
# QGIS real: apt-get install -y python3-qgis qgis-providers python3-pyqt5.sip; usar /usr/bin/python3.12
QT_QPA_PLATFORM=offscreen /usr/bin/python3.12 -m unittest discover -s tests/integration   # 22 pruebas
/usr/bin/python3.12 training/export_tool_specs.py         # después de cambiar herramientas
python3 training/generate_dataset.py && python3 training/make_selftest.py
python3 scripts/package.py                                # dist/copiloto-X.Y.Z.zip (+ revisa requisitos de plugins.qgis.org)
```

**Al terminar un cambio:**
1. Sube la versión y el changelog en `copiloto/metadata.txt`.
2. Empaqueta con `scripts/package.py`.
3. Reconstruye `dist/copiloto-entrenamiento.zip` (carpetas `copiloto/` y `training/`, sin `data/`).
4. Haz commit y push.
5. Envía los ZIP al usuario.

## Cómo trabaja el usuario con nosotros
- Prueba en QGIS y exporta fallos («Exportar fallos…») como `copiloto_fallos.jsonl`.
- Cada caso se analiza y se corrige con:
  1. una regla o herramienta (mejora inmediata);
  2. una lección en `real_cases_v1.py`;
  3. una prueba.
