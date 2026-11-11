# Cómo Copiloto se vuelve más listo con el tiempo

Objetivo: que el asistente sea **útil con poco peso** (pensado para equipos de 8 GB de RAM) y que mejore con
cada versión **sin depender de la nube**.

## Arquitectura en capas: lo pesado solo cuando hace falta

| Capa | Tamaño | Qué resuelve | Estado |
|---|---|---|---|
| 1. Motor de reglas (`providers/rules.py`) | 0 MB, instantáneo | Órdenes comunes: pintar, zoom, seleccionar, filtrar, ocultar o mostrar capas, buffer, contar entidades, ver campos, deshacer | ✅ v0.2 |
| 2. Herramientas QGIS inteligentes (`tools/qgis_tools.py`) | 0 MB | Hacen el trabajo difícil en código: búsqueda tolerante (México/Méjico), validación de expresiones, SRC, deshacer | ✅ v0.2 |
| 3. Memoria local de ejemplos (`core/memory.py`) | KB | Recuerda las peticiones que funcionaron y se las muestra al modelo como ejemplos ante peticiones parecidas | ✅ v0.2 |
| 4. Modelo pequeño local (llama.cpp + GGUF) | 0.6–2.5 GB | Peticiones libres que las reglas no cubren | ✅ v0.2 |

Como las herramientas hacen el trabajo difícil, el modelo solo tiene que elegir qué herramienta usar y con qué
argumentos. Por eso basta un modelo de 1–2 B parámetros. Además, la salida está restringida por un
**esquema JSON** (gramática de llama.cpp), así que el modelo no puede producir respuestas mal formadas.

### Consumo estimado con 8 GB de RAM

| Modelo | Archivo | RAM en uso (modelo + contexto 4096) | Comentario |
|---|---|---|---|
| Qwen3 0.6B Q8_0 | 0.64 GB | ≈ 1 GB | Mínimo |
| **Qwen3 1.7B Q4_K_M** | **1.1 GB** | **≈ 1.6 GB** | **Recomendado con 8 GB** |
| Qwen3 4B Instruct Q4_K_M | 2.5 GB | ≈ 3.3 GB | Con QGIS abierto queda justo |

Son estimaciones; hay que medirlas en el equipo real (fase 1 del plan). El motor se inicia solo la primera vez
que el modelo hace falta y se cierra al salir de QGIS.

## Conocimiento de QGIS (v1.2)

`copiloto/core/gis_knowledge.py` es un diccionario con ~30 operaciones de geoprocesamiento: sinónimos en español,
id del algoritmo, tipo (una capa, puntos, dos capas, fusión, ráster, recorte de ráster), parámetro numérico y
**papel de cada capa** (p. ej. contar puntos: POINTS = capa de puntos, POLYGONS = capa de polígonos). Se usa en tres
sitios a la vez:

1. **Reglas**: con el contexto del proyecto asignan las capas y ejecutan sin modelo.
2. **Búsqueda de algoritmos**: `search_algorithms` reconoce los sinónimos en español.
3. **Entrenamiento**: la plantilla `t_knowledge` genera ejemplos de todas las operaciones.

Añadir una operación nueva es agregar una línea al diccionario y una frase al generador. Una prueba de
integración comprueba que cada algoritmo existe en QGIS y acepta los parámetros previstos.

## Cómo llegan modelos más listos sin reinstalar el complemento

1. **Catálogo actualizable.** La lista de modelos está en `copiloto/resources/catalog.json`. El botón
   «Buscar modelos nuevos» descarga la versión publicada en este repositorio. Para ofrecer un modelo nuevo basta
   con subir `catalog_version` y añadir una entrada (`repo` de Hugging Face, `file` GGUF, tamaño, RAM y licencia).
   Los usuarios lo ven sin actualizar el complemento.
2. **Verificación.** Cada descarga se comprueba con el SHA-256 que publica Hugging Face (o con el campo `sha256`
   del catálogo). El motor se comprueba con el *digest* de la versión fijada de llama.cpp.
3. **Cambiar de modelo** es elegir otro en el desplegable. Los anteriores se pueden borrar para liberar espacio.

## Modelo propio especializado en QGIS (en curso: ver `training/`)

La forma más eficaz de que un modelo pequeño rinda como uno grande en este dominio es **afinarlo** (*fine-tuning*
con LoRA) con ejemplos de este protocolo. El plan:

1. **Conjunto de datos.**
   - Generar ejemplos sintéticos a partir de plantillas: peticiones en español con variaciones
     («pinta», «colorea», «resalta»…), capas y campos ficticios, y las llamadas a herramientas correctas,
     incluidas las aclaraciones ante ambigüedad.
   - Usar `memoria.jsonl`, que se guarda en cada equipo, solo si el usuario decide compartirlo. Nunca se envía solo.
   - Incluir casos de error (capa inexistente, SRC geográfico, coincidencias múltiples) para que el modelo aprenda a preguntar.
2. **Entrenamiento.** Aplicar LoRA sobre Qwen3-0.6B o Qwen3-1.7B (Apache 2.0) con Unsloth o TRL en una GPU gratuita
   (Colab o Kaggle), fusionar el resultado y convertirlo a GGUF Q4_K_M con `llama.cpp/convert_hf_to_gguf.py`.
3. **Evaluación.** Crear `tests/prompts_es.jsonl` con peticiones reales y un *runner* que mida el % de planes
   correctos y el % de aclaraciones adecuadas. Un modelo solo entra al catálogo si mejora al anterior.
4. **Publicación.** Subir el GGUF a Hugging Face (por ejemplo, `copiloto-qgis-1.7b`) y añadirlo al catálogo como
   modelo recomendado.

Resultado esperado: un modelo de ~1 GB que entiende QGIS mejor que uno genérico de 4 GB.

**Resultado del primer entrenamiento (v0.6):** Qwen3 1.7B, 1 época en Colab T4. En 60 ejemplos de prueba,
«argumentos correctos» pasó de **46.7% (base) a 95.0% (entrenado)**. Ojo: los ejemplos de prueba son sintéticos y
del mismo tipo que los de entrenamiento, así que la mejora en el uso real debe medirse en QGIS.

**Estado anterior (v0.5):** el generador de datos, el entrenamiento en Colab, la evaluación y la publicación por catálogo
(incluidas URL de GitHub Releases con SHA-256 obligatorio) están listos y probados. Falta ejecutar el
entrenamiento con GPU; la guía está en [training/README.md](../training/README.md).

## Otras mejoras previstas

- **Más reglas.** Cada petición frecuente que falle con el modelo se convierte en una regla: es lo más fiable y no pesa nada.
- **Alias locales.** Por ejemplo, «CDMX» = «Ciudad de México», configurables por el usuario.
- **Selección dinámica de herramientas.** Enviar al modelo solo las herramientas relevantes para la petición. Así el
  prompt es más corto y las respuestas más rápidas y precisas.
- **Más herramientas.** Simbología graduada o categorizada, estadísticas de campos, diseño de mapa y exportación.
