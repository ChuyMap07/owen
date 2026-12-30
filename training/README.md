# Entrenar el modelo propio de Owen para QGIS

Aquí está todo lo necesario para crear **copiloto-qgis-1.7b**: Qwen3 1.7B afinado (*fine-tuning* con LoRA)
para que use mejor las herramientas del complemento. Se entrena **gratis en Google Colab** y el resultado es un
archivo GGUF de ~1.1 GB que el complemento descarga como cualquier otro modelo.

## Cómo funciona

```
generate_dataset.py ──► data/train.jsonl, val.jsonl, test.jsonl  (≈4,500 ejemplos, mismo formato que el complemento)
        │                     │
scenarios.py             train.py (Colab, GPU T4) ──► LoRA ──► GGUF Q4_K_M + SHA-256
tool_specs.json               │
                         evaluate.py / scoring.py ──► comparación base vs. entrenado
```

- **`tool_specs.json`** contiene las 118 herramientas reales, exportadas desde QGIS con `export_tool_specs.py`.
  Una prueba de integración avisa si las herramientas cambian y el archivo queda desactualizado.
  Sin QGIS a mano también se puede regenerar con `python training/export_specs_mock.py` (sólo registra las herramientas).
- **`scenarios.py`** crea proyectos ficticios realistas: estados y municipios de México, países, ríos, carreteras,
  escuelas, hospitales, índice de cartas y DEM. Cada proyecto tiene nombres de capas y campos variados
  (NOMGEO/NOM_ENT/NOMBRE…), SRC geográficos o proyectados, y layouts.
- **`generate_dataset.py`** contiene más de 40 tipos de tarea con conversaciones de varios pasos:
  - pintar, seleccionar, filtrar y extraer entidades;
  - condiciones («con más de 100 mil habitantes»);
  - simbologías categorizada y graduada, etiquetas, opacidad;
  - layouts completos;
  - Processing (buscar → describir → ejecutar);
  - buffer con reproyección cuando la capa está en grados;
  - consultas a los datos (contar, los N mayores, resumen por categoría, medir), campos calculados, unión de tablas,
    CSV, vista y proyecto, ráster (estadísticas, calculadora, NDVI, zonales) y simbología temática (desde la 1.7.0);
  - estadísticas, preguntas sobre el proyecto, ambigüedades («¿cuál México?»), errores de herramientas y charla.

  Las frases varían: sin acentos, minúsculas, cortesía, errores de dedo. El prompt de sistema se construye con el
  **mismo código** que en ejecución (enrutador, reglas y contexto), así que el modelo aprende exactamente lo que verá.
- **`train.py`** entrena solo sobre la respuesta del asistente y evalúa el modelo antes y después con
  la misma métrica. Al final exporta a GGUF y calcula el SHA-256.

## Pasos (unas 2 horas, casi todo es esperar)

1. Abre `training/train_colab.ipynb` en [Google Colab](https://colab.research.google.com). Como el repositorio es privado, el cuaderno pide subir `owen-entrenamiento.zip` (carpetas `owen/` y `training/` comprimidas).
   Puedes subirlo con *Archivo → Subir cuaderno* o abrirlo desde GitHub.
2. Cambia el entorno a **GPU T4**: *Entorno de ejecución → Cambiar tipo de entorno*.
3. Ejecuta las celdas en orden. Si Colab se desconecta, vuelve a ejecutarlas: el entrenamiento continúa desde
   el último punto guardado en tu Google Drive.
4. Al terminar verás la comparación, por ejemplo «Argumentos correctos: base X% → entrenado Y%», y el archivo
   `copiloto-qgis-1.7b-Q4_K_M.gguf` en tu Drive.
5. Publica el GGUF en un **Release** de tu repositorio de GitHub y añádelo al catálogo:
   ```bash
   python training/make_catalog_entry.py copiloto-qgis-1.7b-Q4_K_M.gguf \
       --url https://github.com/ChuyMap07/owen/releases/download/modelo-v1/copiloto-qgis-1.7b-Q4_K_M.gguf --add
   ```
   Así queda como modelo **por defecto**. El complemento verifica el SHA-256 antes de usarlo.
6. Actualiza `catalog.json` en el repositorio público `owen-modelos` (es la lista que consultan todos los usuarios) y también en `owen/resources/catalog.json` (la copia que viene dentro del complemento). En QGIS: «Modelo… → Buscar modelos nuevos» → elegir *Owen QGIS 1.7B* → Instalar.

**Regla de calidad:** publica el modelo solo si el entrenado supera al base en «argumentos correctos». Si no, ajusta
los datos (más conversaciones, más plantillas) y vuelve a entrenar.

## Evaluar cualquier modelo localmente

```bash
llama-server -m modelo.gguf --port 8080 -c 8192 --reasoning-budget 0
python training/evaluate.py --url http://127.0.0.1:8080 --limit 200 --save resultados.json
```

Métricas: JSON válido · acción correcta (tools/ask/answer) · herramientas correctas · **argumentos correctos**,
que es la métrica principal. También se muestra el desglose por tipo de tarea, para saber qué plantillas reforzar.

## Del uso real a nuevas lecciones

1. En QGIS, Owen guarda automáticamente lo que sale mal: errores de herramientas, respuestas inválidas,
   planes rechazados o cancelados, «no puedo». También guarda lo que marques con **👎**.
2. En «Modelo…» → **Autoexamen**, el modelo resuelve unas 36 tareas de prueba sin tocar el proyecto
   (`owen/resources/autoexamen.jsonl`, generado con `make_selftest.py`). Las que falla se guardan también.
3. **Exportar fallos…** crea `owen_fallos.jsonl`. Resumen rápido: `python training/review_failures.py owen_fallos.jsonl`.
4. `python training/importar_fallos.py preparar owen_fallos.jsonl` crea `casos_por_corregir.jsonl` (y un `.md` para leerlos). Llena `correcta` con la respuesta que debió dar Owen y corre `python training/importar_fallos.py aplicar`: los casos pasan a `training/casos_reales.jsonl` con el prompt actual y se repiten 5 veces al entrenar.
   `generate_dataset.py` los añade al entrenamiento con peso x3.

## Mejorar el modelo en siguientes versiones

- **Añadir plantillas** para lo que falle en el uso real. Cada conversación que me pases puede convertirse en una plantilla.
- **Datos reales.** El archivo `memoria.jsonl` de cada usuario contiene peticiones reales que funcionaron. Solo se
  usaría si el usuario decide compartirlo; nunca se envía automáticamente.
- **Modelos base más nuevos.** Basta cambiar `--base` en `train.py` (por ejemplo, un Qwen o Gemma pequeño más reciente).
- Si las herramientas cambian, ejecuta `export_tool_specs.py` (necesita QGIS) y genera los datos de nuevo.

## v8: herramientas generales y recetas (`--tool-api 2`, desde el complemento 2.31.0)

Desde 2.31.0 hay dos formas de ver las herramientas (`owen/core/toolset.py`):

| API | Qué ve el modelo | Modelo |
| --- | --- | --- |
| 1 | Las de siempre (221 nombres: `download_inegi_charts`, `set_categorized_style`, `add_layout_legend`…) | v7 (publicado) |
| 2 | 187 nombres: las parecidas se juntan en 8 generales con un parámetro (`download_data(source=…)`, `load_downloaded`, `show_data_index`, `list_downloads`, `data_for_area`, `set_style(kind=…)`, `add_layout_item(kind=…)`, `manage_layout(action=…)`) + recetas (`run_recipe`, `list_recipes`) | v8 en adelante |

Las plantillas NO cambian: siguen escribiendo los pasos con los nombres viejos y `generate_dataset.py --tool-api 2`
los convierte a la forma general (pasos, historial, resultados y textos del prompt). Así una fuente nueva sólo
necesita su ruta en `toolset.GENERAL` y sus frases, no plantillas nuevas.

Para la v8 (incremental desde `owen-entrenamiento-v7/owen-1.7b-v7-lora`, mismo esquema que v7):

```bash
python3 training/generate_dataset.py --tool-api 2 --conversations 5000
python3 training/make_incremental.py --data training/data \
    --new course_population,course_ssn,course_census,course_landuse,course_conabio,course_norm,course_practice,course_recipes,course_lab,course_inegi,course_sgm,course_smn,course_countries,course_mexico \
    --replay 2.0 --min-per-template 12
```

(Así quedó la v8 del 17-dic-2026: train 5959 = 1954 nuevos + 4005 de repaso de 92 plantillas; test 444 mitad y mitad.
Las plantillas de estilos y layouts —que también cambian a `set_style`/`add_layout_item`— entran por el repaso: con
ellas en `--new` serían ~11 000 filas, demasiado para una T4.)

Ojo: con API 2 cambia el índice de herramientas de TODOS los prompts, así que el repaso (2.0×) es lo que le enseña el
patrón nuevo en todas las plantillas. En `--new` van las plantillas cuyas respuestas usan las generales (fuentes de
datos, estilos, layouts) y `course_recipes` y `course_lab` (2.42.0: ejercicios tipo Laboratorio de SIG 1 con lugares, campos y capas al azar), lo totalmente nuevo. Los casos reales
(`casos_reales.jsonl`) se quedan como están (con su prompt viejo y sus nombres viejos, que siguen funcionando).

Al publicarla: `make_catalog_entry.py … --tool-api 2` agrega `"tool_api": 2` a su entrada del catálogo; con eso Owen
le muestra las herramientas generales. Sin ese dato (v7) todo sigue como antes. El autoexamen cuenta igual la forma
vieja y la general (`scoring.canonical`).
También agrega `"min_plugin"` (la versión de `owen/metadata.txt`, o `--min-plugin X`): con un complemento más
viejo, Owen avisa «Actualiza el complemento» en vez de fallar con herramientas que no tiene.

Pruebas: `python3 pruebas/generales_t.py` (rutas, ida y vuelta viejo↔general, recetas, prompt de v7 sin cambios).

## Preparar v9

Abre el cuaderno [owen_v9_colab.ipynb](owen_v9_colab.ipynb) en una sesión GPU con el ZIP integrado, después de reunir las ramas de fuentes, análisis y trabajo de campo. Necesita el adaptador anterior en Mi unidad dentro de la carpeta owen-entrenamiento-v8/owen-1.7b-v8-lora. Escribe en una subcarpeta nueva de owen-entrenamiento-v9.

Para ensayar la generación sin GPU desde la raíz ejecuta `python training/preparar_v9.py --conversations 180 --out ruta-vacia`. Regenera las especificaciones desde el complemento, comprueba que estén las herramientas de v9, valida los pasos y mezcla los ejemplos nuevos con repaso. La ejecución completa usa 5000 conversaciones de base. El archivo resumen_v9.json registra el reparto por plantilla. El cuaderno utiliza las versiones instalables de las dependencias de Colab y guarda la lista efectiva de cada ejecución.

## Preparar de la v12 en adelante

Los cuadernos de Colab, el ZIP y el orden están en [`entrenamiento/`](../entrenamiento/README.md). `versiones.json` dice qué familias (`familias_*.py`)
estrena cada versión; lo anterior entra como repaso.

```bash
python training/preparar_mapas.py --version v13 --conversations 5000 --out training/data
python training/preparar_mapas.py --version v13 --out training/data --verify     # después de traducir
python training/hacer_cuadernos.py                                               # reescribe entrenamiento/ (cuadernos, ZIP y LEEME)
```

- Familia nueva: `familias_<tema>.py` con `PREFIX`, `TOPICS`, `examples(split, i, rng)` y `reserved()` (piezas comunes en `ejemplos.py`), anotada en
  `versiones.json`. La prueba falla si se olvida anotarla, si el enrutador no ofrece la herramienta o si un ejemplo no es válido.
- Con `DESCRIBE = True` en la familia, si el prompt no trae los parámetros de la herramienta salen dos filas: pedirlos con `describe_tools` y luego el paso.
- Si una versión olvida o falla algo, va en `refuerzo` de la siguiente: una lista repasa el doble; `{"mapas": 3, "imagen": 2}` dice cuánto. Vale el nombre de
  una familia o el de un tema del repaso de siempre (`imagen`, `basemap_grid`…); de éstos la prueba lleva hasta tres preguntas por tema.
- Los ejemplos llevan el mismo texto que lee el modelo en el chat: en la primera respuesta, la lista corta de herramientas y la referencia SIG.
- `resultado.json` trae `base` y `tuned` con la calificación de siempre (se comparan entre versiones), `*_estricta` con la del autoexamen y `*_fallos`: petición,
  respuesta esperada y lo que contestó. Con eso se ajusta la siguiente.
- Para entregar un cuaderno antes de unir a `main`: `python training/hacer_cuadernos.py --version v13 --commit <SHA> --out <carpeta>`.
- Tras cambiar herramientas de Owen: `python training/export_specs_mock.py` antes de `hacer_cuadernos.py`.

## Entrenar en Kaggle

`owen_v12_kaggle.ipynb` es la v12 para Kaggle (los demás entrenamientos son en Colab), pensado para **Save Version › Save & Run All**: busca el LoRA de v11 en las entradas, baja el código de GitHub en una versión fija y guarda todo en `/kaggle/working/owen-entrenamiento-v12`. `train.py --max-hours` se detiene antes de que se acabe la sesión, deja `pausa.json` y, al agregar esa salida como entrada, continúa desde el último punto de control. Sin `--max-hours`, `train.py` funciona igual que antes en Colab.
