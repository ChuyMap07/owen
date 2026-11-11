# Aviso de privacidad de Owen

Owen funciona **en tu computadora**. No envía tus datos, tus capas ni tus conversaciones a ningún servidor.

## Qué se queda en tu equipo

- **Las conversaciones y los proyectos.** El modelo de lenguaje corre de forma local (llama.cpp en
  `127.0.0.1`, o Ollama en `localhost` si eliges ese modo). Las peticiones nunca salen de tu computadora.
- **La memoria de aprendizaje** (peticiones que funcionaron bien) se guarda en la carpeta de perfil de QGIS.
  Puedes desactivarla en «Modelo…» (casilla «Recordar las peticiones que funcionaron…»).
- **El registro de fallos** (`fallos.jsonl`) guarda las peticiones que fallaron, con un resumen del proyecto
  (nombres de capas y campos) para poder mejorar Owen. Se queda en tu equipo. Solo sale de él si **tú** lo
  exportas («Exportar fallos…») y lo compartes. Revísalo antes de compartirlo.

## Cuándo Owen usa Internet

Solo en estos casos:

1. **Instalar el motor y el modelo** la primera vez (o cuando pulsas «Instalar» o «Buscar modelos nuevos»).
   Descarga llama.cpp desde GitHub y los modelos desde GitHub o Hugging Face, y verifica cada archivo con SHA-256.
   Esos servicios reciben la petición de descarga (tu dirección IP), como con cualquier descarga web.
2. **Mapas base** (OpenStreetMap, Esri, Carto…), solo si pides añadir uno. QGIS descarga las teselas de esos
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
