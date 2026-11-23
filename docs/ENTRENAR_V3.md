# Entrenar Owen v3 en Google Colab: paso a paso

**Qué cambia respecto a la v2:** más práctica (2,000 conversaciones en vez de 1,500), con más peso en lo que la v2
hizo peor (flujos de trabajo, buffer, describir algoritmos y estilos); el examen ya no corta las respuestas largas, y
no se vuelve a examinar al Qwen original (ya sabemos que saca ~55%).

**Necesitas:** cuenta de Google, ~2 GB libres en Google Drive, y estos dos archivos (versión nueva, para la v3):

- `copiloto-entrenamiento.zip` (el código de Owen y de entrenamiento; **no lo descomprimas**).
- `train_colab.ipynb` (el cuaderno de Colab, ya configurado como v3).

**Tiempo:** unas 3.5–4.5 horas, casi todo es esperar. Deja la pestaña de Colab abierta y la computadora sin
suspender (en Windows: Configuración → Sistema → Energía → «Suspender» en «Nunca» mientras dure).

## A. Liberar espacio en Google Drive (5 min)

1. Comprueba que tienes en tu computadora `owen-1.7b-v2-Q4_K_M.gguf` (por ejemplo en `Documentos\Owen`).
2. En Google Drive, carpeta `owen-entrenamiento-v2`: borra el `.gguf` y la carpeta `checkpoints` si sigue ahí.
   Puedes conservar `owen-1.7b-v2-lora` (ocupa poco).
3. Abre la **Papelera** de Drive → **Vaciar papelera**. Sin este paso el espacio no se libera.
4. Comprueba abajo a la izquierda en Drive que tienes **al menos 2 GB libres**.

## B. Abrir el cuaderno con GPU (2 min)

1. Entra a <https://colab.research.google.com>.
2. **Archivo → Subir cuaderno** → elige el `train_colab.ipynb` **nuevo** (arriba debe decir «Versión de este
   entrenamiento: v3»).
3. **Entorno de ejecución → Cambiar tipo de entorno de ejecución → T4 GPU → Guardar.**

## C. Ejecutar las celdas en orden

Para ejecutar una celda, pulsa el botón ▶ a su izquierda y espera a que termine (aparece una ✓ verde).

| Celda | Qué hace | Qué hacer tú |
|---|---|---|
| **1** | Conecta tu Google Drive | Acepta los permisos. Debe decir «Espacio libre en Drive: 2.x GB» o más. Si sale ⚠, vuelve al paso A. |
| **2** | Sube el código | Pulsa **Elegir archivos** y elige el `copiloto-entrenamiento.zip` nuevo. Espera a que diga «Listo». |
| **3** | Instala Unsloth (~3 min) | Debe decir «GPU: Tesla T4». Si Colab pide **reiniciar la sesión**, acepta y sigue con la celda 4 (no repitas 1 y 2). |
| **4** | Genera ~4,600 ejemplos (~2 min) | Debe decir `train=4569 val=302 test=440`. Si sale otro número, el ZIP es el viejo. |
| **5** | **Entrena** (~3 h), crea el `.gguf` y lo examina | Espera. Verás `loss` bajando; al final «GGUF listo» y la puntuación del modelo entrenado. |
| 5b | Sólo si la 5 se cortó al final | Úsala solo si existe la carpeta `owen-1.7b-v3-lora` pero falta el `.gguf`. |
| **6** | Muestra el resultado | **Copia todo el texto que imprime y envíamelo.** |
| 6b | Descarga directa | Si el `.gguf` no aparece en Drive (Drive lleno), descárgalo desde Colab con esta celda. |
| **7** | Borra los *checkpoints* | Libera espacio en Drive (luego vacía la papelera). |

**Si Colab se desconecta** a mitad de la celda 5: vuelve a conectar, ejecuta 1, 2, 3, 4 y otra vez 5. El
entrenamiento continúa desde el último punto guardado en Drive (cada ~100 pasos).

## D. Probar v3 en QGIS (con Owen 1.6.1 o más reciente)

1. Descarga `owen-1.7b-v3-Q4_K_M.gguf` (Drive, carpeta `owen-entrenamiento-v3`) y muévelo a `Documentos\Owen`.
2. En QGIS: **Owen → ⚙ Modelo… → Desde archivo…** → elige el `.gguf`. Aparece como «Mi modelo: owen-1.7b-v3…»
   junto a la v1 y la v2 (no las reemplaza). Pulsa **Guardar**.
3. Ejecuta el **Autoexamen** con la v3 (y, si no lo hiciste aún, con la v1 y la v2: mismos 46 casos).
4. Envíame la celda 6 y los resultados del autoexamen (si puedes, también «Exportar fallos…»).

## E. Lo que haré yo después

1. Comparar v3 con v2 y v1 en el autoexamen (los 36 casos base son los mismos de siempre).
2. Registrar el mejor en el catálogo con `training/make_catalog_entry.py` (SHA-256 incluido).
3. Guiarte para publicarlo en el repositorio público `ChuyMap07/copiloto-modelos`.
