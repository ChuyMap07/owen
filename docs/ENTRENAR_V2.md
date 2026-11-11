# Entrenar Owen v2 en Google Colab: paso a paso

**Necesitas:** cuenta de Google, ~2 GB libres en Google Drive, y estos dos archivos:

- `copiloto-entrenamiento.zip` (el código de Owen y de entrenamiento; **no lo descomprimas**).
- `train_colab.ipynb` (el cuaderno de Colab).

**Tiempo:** unas 2 horas, casi todo es esperar. Deja la pestaña de Colab abierta y la computadora sin suspender.

## A. Liberar espacio en Google Drive (5 min)

1. Si todavía no tienes en tu computadora el modelo v1 (`copiloto-qgis-1.7b-Q4_K_M.gguf`), descárgalo primero
   desde Drive (ya lo usas en QGIS, así que probablemente ya está).
2. En Google Drive, borra el `.gguf` de la v1 y la carpeta del entrenamiento anterior (con sus *checkpoints*).
3. Abre la **Papelera** de Drive → **Vaciar papelera**. Sin este paso el espacio no se libera.
4. Comprueba abajo a la izquierda en Drive que tienes **al menos 2 GB libres**.

## B. Abrir el cuaderno con GPU (2 min)

1. Entra a <https://colab.research.google.com>.
2. **Archivo → Subir cuaderno** → elige `train_colab.ipynb`.
3. **Entorno de ejecución → Cambiar tipo de entorno de ejecución → GPU T4 → Guardar.**

## C. Ejecutar las celdas en orden

Para ejecutar una celda, pulsa el botón ▶ a su izquierda y espera a que termine (aparece una ✓ verde).

| Celda | Qué hace | Qué hacer tú |
|---|---|---|
| **1** | Conecta tu Google Drive | Acepta los permisos. Debe decir «Espacio libre en Drive: 2.x GB» o más. Si sale ⚠, vuelve al paso A. |
| **2** | Sube el código | Pulsa **Elegir archivos** y elige `copiloto-entrenamiento.zip`. Espera a que diga «Listo». |
| **3** | Instala Unsloth (~3 min) | Debe decir «GPU: Tesla T4». Si Colab pide **reiniciar la sesión**, acepta y sigue con la celda 4 (no repitas 1 y 2). |
| **4** | Genera ~3,500 ejemplos (~1 min) | Debe decir `train=3489 val=234 test=334`. |
| **5** | **Entrena**, evalúa y crea el `.gguf` (~1.5–2 h) | Espera. Primero evalúa el modelo base, luego entrena (verás `loss` bajando), exporta y evalúa el entrenado. |
| 5b | Sólo si la 5 se cortó al final | Úsala solo si existe la carpeta `owen-1.7b-v2-lora` pero falta el `.gguf`. |
| **6** | Muestra el resultado | **Copia todo el texto que imprime y envíamelo.** |
| **7** | Borra los *checkpoints* | Libera espacio en Drive (luego vacía la papelera). |

**Si Colab se desconecta** a mitad de la celda 5: vuelve a conectar, ejecuta 1, 2, 3, 4 y otra vez 5. El
entrenamiento continúa desde el último punto guardado en Drive.

## D. Probar v2 en QGIS (15 min)

1. En Google Drive, carpeta `owen-entrenamiento-v2`, clic derecho en `owen-1.7b-v2-Q4_K_M.gguf` → **Descargar**.
2. En QGIS: pestaña **Owen → ⚙ Modelo… → Desde archivo…** → elige el `.gguf` descargado.
3. En la misma ventana, ejecuta el **Autoexamen**.
4. Envíame:
   - el texto de la **celda 6**;
   - el resultado del **autoexamen** (porcentaje y casos fallidos; si puedes, también «Exportar fallos…»).

## E. Lo que haré yo después

1. Comparar v2 con v1 (autoexamen real ≈ 89%).
2. Si v2 es mejor: generar la entrada del catálogo con `training/make_catalog_entry.py` (SHA-256 incluido).
3. Guiarte para publicar el `.gguf` en el repositorio público `ChuyMap07/copiloto-modelos`, Release `modelo-v2`,
   para que cualquier persona pueda instalarlo con el botón «Instalar».
