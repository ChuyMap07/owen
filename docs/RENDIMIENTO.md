# Prueba local del motor de Owen

## Comparación espacial con v11

La [medición en Windows](validacion/README.md) compara reglas, híbrido y modelo para una petición con dos distancias. Para repetirla desde la raíz usa un archivo de salida nuevo.

```text
python scripts/medir_modelo.py --motor RUTA_LLAMA_SERVER --modelo RUTA_OWEN_V11 --espacial --repeticiones 2 --salida comparacion_nueva.csv
```

El script no ejecuta las herramientas propuestas. Si Python tiene `psutil`, guarda la memoria residente del servidor tras cada turno y el pico acumulado cuando el sistema lo facilita. Para la prueba original puedes indicar `--api 2` si solo quieres medir la API de herramientas actual.

## Medición anterior con v8

Una petición fija pide las curvas de nivel y los ríos de F14B24. Se cronometró el proveedor local directo, sin pasar por las reglas ni ejecutar las herramientas. En el chat las reglas pueden resolver esa petición sin modelo. Se utilizó Windows, Radeon integrada de 4 GiB detectada por Vulkan, llama.cpp b12242 y contexto de 8192. Las cifras incluyen la generación de la respuesta completa y están en segundos.

| Motor | Modelo y tarea | Inicio frío | Repetición 1 | Repetición 2 | Resultado |
|---|---|---:|---:|---:|---|
| CPU | Owen 1.7B v8 Q4_K_M, API 1 | 69,10 | 16,74 | 16,86 | load_inegi_layers |
| CPU | Owen 1.7B v8 Q4_K_M, API 2 | 74,22 | 16,10 | 34,08 | download_data |
| Vulkan | Owen 1.7B v8 Q4_K_M, API 1 | 73,48 | 6,59 | 6,45 | load_inegi_layers |
| Vulkan | Owen 1.7B v8 Q4_K_M, API 2 | 63,52 | 7,70 | 8,95 | download_data |
| CPU | Qwen2.5 0.5B Instruct Q4_K_M, categoría | 2,15 | 0,67 | 0,66 | clima, incorrecta |
| Vulkan | Qwen2.5 0.5B Instruct Q4_K_M, categoría | 5,17 | 1,33 | 1,37 | clima, incorrecta |

**Decisión.** Conservar por defecto las reglas, CPU y la API indicada por el catálogo del modelo (2 para v8). En este equipo probaría Vulkan como opción para sesiones largas. Para cambiar el motor distribuido faltan pruebas en otras máquinas y con más frases. El clasificador rápido eligió clima seis veces para una descarga de cartografía, así que introducirlo ahora sería arriesgado.

## Cómo repetirla

Desde la raíz, con ejecutables y pesos locales verificados, ejecuta una vez por motor y usa un nombre de salida diferente en cada ejecución.

```text
python scripts/medir_modelo.py --motor RUTA_LLAMA_SERVER --modelo RUTA_OWEN_V8 --clasificador RUTA_QWEN_05B --salida tiempos.csv
```

Cada bloque arranca un proceso nuevo en una carpeta temporal sin caché de Owen. El sistema operativo puede conservar archivos en memoria. Las dos repeticiones reutilizan el proceso y exactamente el mismo texto, un caso favorable a la caché. En esta petición los mensajes de la API 1 sumaron 16 416 caracteres y los de la API 2 sumaron 18 438. El clasificador recibe 119 y solo elige una de seis categorías. Las salidas del modelo completo tuvieron longitudes diferentes y la última repetición de CPU coincidió con otra carga. No se midió la aceleración por capa ni la precisión general. La columna de motor identifica la compilación del servidor.

Fuentes de los binarios de prueba [llama.cpp b12242](https://github.com/ggml-org/llama.cpp/releases/tag/b12242) y [Qwen2.5 0.5B](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF). Ninguno se distribuye en el complemento.
