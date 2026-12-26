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

## Owen y María

Cuando haya más de un modelo publicado, en **Modelo** eliges con quién trabajar:

- **Owen**, el búho: ligero y rápido.
- **María**: más capaz, pero más lenta. Pide una computadora con más memoria.

Pulsa la tarjeta, instala su modelo y **Guardar**. Cambian el nombre y el dibujo del chat y de su pestaña; las herramientas, tus proyectos y tu configuración son los mismos. Mientras se descarga el modelo sigues con Owen, y puedes tener los dos instalados: actualizar uno no borra el otro.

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
