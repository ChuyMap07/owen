---
titulo: Configuración, memoria y privacidad
icono: gear
grupo: Ir más lejos
resumen: Qué hace cada apartado, voz, imágenes, memoria y qué datos salen de tu equipo.
herramientas: remember_note, list_notes, forget_note
---
![La ventana de Configuración](img/configuracion.png)

## Cada apartado

| Apartado | Qué hay |
|---|---|
| **General** | Idioma, búho animado, precarga del modelo, varios mapas con pestañas, Simbología avanzada y modo clase |
| **Modelo** | Instalar o actualizar el modelo. **Sólo reglas** funciona sin él, con las peticiones más comunes |
| **Memoria** | Lo que Owen recuerda de cada proyecto y tus notas fijas |
| **Privacidad** | Compartir o no los fallos con el autor |
| **IA geoespacial** | Modelos para reconocer objetos en imágenes |
| **Mejorar el modelo** | Pruebas y registro de fallos |
| **Fuentes de datos** | La carpeta donde se guardan las descargas |
| **Atajos de teclado** | La lista de teclas |
| **Aprender** | Ejemplos y ejercicios |
| **Manual** | Lo que estás leyendo |

Pulsa **Guardar** al terminar. El idioma de los menús cambia al reiniciar QGIS.

## Cómo comparar dos modelos

Usa la misma versión de Owen, el mismo proyecto y una conversación nueva en cada prueba. Prueba también **Sólo reglas** para reconocer las tareas que Owen ya resuelve sin el modelo.
Por ejemplo, repite el ejercicio del buffer de 500 m del capítulo de [análisis espacial](06_analisis.md) y revisa la distancia y la capa resultante.

Si entrenas con el cuaderno v14, **resultado.json** compara las respuestas del adaptador antes y después de entrenar. La tabla por familia muestra aciertos ganados, perdidos y casos omitidos. Para comprobar el resultado en el mapa hace falta probar también el modelo exportado en QGIS.

De la v15 a la v19 se continúa con un solo modelo de 1.7B. Conserva en Drive el adaptador LoRA y el informe de la versión anterior. Ejecuta un cuaderno a la vez. Si el entrenamiento se interrumpe, abre el mismo cuaderno en la misma cuenta para recuperar el avance. Antes de pasar al siguiente, compara también los dos modelos en QGIS con las mismas capas y peticiones nuevas.

En la v15, la tabla **reserva_por_pasos** agrupa los ejemplos de prueba por el número de operaciones que pediste. Revisa si mejora en «varios pasos» y si conserva los aciertos en tareas sencillas. Si pediste recortar y luego colorear, comprueba en QGIS que el color se aplicó al recorte y que la capa original se mantuvo igual.

En la v16 puedes abrir el cuaderno con A100 y usar T4 si Colab no tiene A100 disponible. Ambas opciones continúan el mismo LoRA de la v15. Ejecuta una sola a la vez y conserva la misma cuenta de Drive para recuperar el avance. Al terminar, revisa la tabla **reserva_por_pasos** y prueba una tarea de varias operaciones con una redacción nueva.

## Notas que Owen siempre respeta

- `Recuerda que trabajo en EPSG:6372`
- `¿Qué notas tienes guardadas?`
- `Olvida la nota de EPSG:6372`

Para algo de un solo proyecto usa **Memoria › Preferencia de este proyecto**.

## Voz

En **General › Voz (leer y dictar)** instala el dictado una vez. Después dicta con el micrófono del chat o con Ctrl + Shift + Espacio. La voz se transcribe en tu computadora.

## Imágenes

Con el **modelo de visión** (General) puedes pegar una captura en el chat y preguntar por ella. Es una descarga de unos 2.6 GB y necesita más memoria.

## Actualizar

- **El modelo:** Owen avisa en el chat cuando hay uno nuevo, con un botón para descargarlo. El anterior se borra al terminar.
- **El complemento:** instala el ZIP nuevo encima del anterior y reinicia QGIS. Tu configuración se conserva.

## Qué sale de tu computadora

Tus conversaciones y tus capas se quedan en tu equipo. Owen usa Internet sólo para:

- instalar o actualizar el modelo;
- descargar los datos que le pidas. El servicio recibe la zona o el lugar que buscas;
- mostrar mapas base;
- Telegram, si lo conectas;
- enviar fallos al autor, **sólo si tú activas esa casilla**. Se envían la petición, la conversación, los nombres de capas y campos, y el error. No se envían tus datos.
