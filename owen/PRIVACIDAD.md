# Aviso de privacidad de Owen

Owen funciona **en tu computadora**. No envía tus datos, tus capas ni tus conversaciones a ningún servidor, salvo
los reportes de fallos si **tú** activas «Compartir mis fallos con el autor de Owen» (ver abajo).

## Qué se queda en tu equipo

- **Las conversaciones y los proyectos.** El modelo de lenguaje corre de forma local (llama.cpp en
  `127.0.0.1`, o Ollama en `localhost` si eliges ese modo). Las peticiones nunca salen de tu computadora.
- **La memoria de aprendizaje** (peticiones que funcionaron bien) se guarda en la carpeta de perfil de QGIS.
  Puedes desactivarla en «Modelo…» (casilla «Recordar las peticiones que funcionaron…»).
- **El registro de fallos** (`fallos.jsonl`) guarda las peticiones que fallaron, con un resumen del proyecto
  (nombres de capas y campos) para poder mejorar Owen. Se queda en tu equipo, salvo que actives «Compartir»
  o lo exportes tú («Exportar fallos…»).

## Compartir fallos (desactivado por defecto)

Si activas en «Modelo…» la casilla **«Compartir mis fallos con el autor de Owen para mejorarlo»**, cada petición
que falla, que reportas o que sale bien después de reintentar se envía al Google Drive del autor de Owen
(Jesús «Chuy»), mediante un script de Google Apps Script.

- **Qué se envía:** la petición y la conversación de ese momento, el resumen del proyecto (nombres de capas,
  campos, tipos y SRC), el error o tu comentario, la versión de Owen y de QGIS, el sistema operativo y un número
  al azar que identifica la instalación (no a ti).
- **Qué no se envía:** tus datos ni tus archivos. Las rutas se recortan al nombre del archivo, y se quitan
  correos y claves.
- **Para qué:** para corregir Owen y entrenar mejores modelos. No se vende ni se comparte con terceros.
- **Sin Internet:** los reportes esperan en `por_enviar.jsonl` (carpeta de perfil de QGIS › owen) y se envían
  después. Si apagas la casilla, se deja de enviar.

## Cuándo Owen usa Internet

Solo en estos casos:

1. **Instalar el motor y el modelo** la primera vez (o cuando pulsas «Instalar», «Actualizar» o «Buscar
   actualización»).
   Descarga llama.cpp desde GitHub y los modelos desde GitHub o Hugging Face, y verifica cada archivo con SHA-256.
   Esos servicios reciben la petición de descarga (tu dirección IP), como con cualquier descarga web.
2. **Buscar actualizaciones del modelo**, como mucho una vez al día y sólo si usas el asistente local: Owen
   descarga el catálogo público de modelos (un archivo pequeño en GitHub) para ver si hay una versión nueva.
   No envía nada de tu proyecto. Si la hay, te pregunta antes de descargarla.
3. **Mapas base** (OpenStreetMap, Esri, Carto…), solo si pides añadir uno. QGIS descarga las teselas de esos
   servidores al mostrar el mapa.

Owen bloquea los algoritmos de Processing que descargan datos de Internet. Después de la instalación, Owen
funciona sin Internet.

## Modo código (desactivado por defecto)

Si activas el «Modo avanzado» (permitir que el modelo escriba código PyQGIS), el modelo puede proponer código Python. Owen te lo muestra antes de
ejecutarlo y no corre nada sin tu confirmación.

## Licencias

- Owen se distribuye bajo la licencia **GNU GPL v2 o posterior** (archivo `LICENSE`).
- llama.cpp: licencia MIT.
- Modelos Qwen3 y los modelos de Owen derivados de ellos: licencia Apache-2.0.

Estos componentes se descargan aparte y no van incluidos en el ZIP del complemento.
