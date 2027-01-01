# Entrenar a Owen en Google Colab

**Se entrenan en este orden**, porque cada versión parte del modelo que dejó la anterior.
De v15 a v19 se mantiene una sola línea de **1.7B**. Conserva el adaptador LoRA y el informe en Drive.

Para **v16** abre [A100](https://colab.research.google.com/github/ChuyMap07/owen/blob/main/entrenamiento/owen_v16_colab.ipynb) primero. Si Colab no puede asignarla, usa [T4](https://colab.research.google.com/github/ChuyMap07/owen/blob/main/entrenamiento/owen_v16_t4_colab.ipynb). Son dos accesos a la misma ejecución. Usa uno a la vez con la misma cuenta de Drive.

| Orden | Versión | Cuaderno | Necesita | Qué aprende |
|---|---|---|---|---|
| 1 | **v12** | [Abrir en Colab](https://colab.research.google.com/github/ChuyMap07/owen/blob/main/entrenamiento/owen_v12_colab.ipynb) | v11 | Mapas con diseño y edición de layouts, atlas y dashboards, animaciones en el tiempo, archivos de CAD y ArcGIS Pro, comparar versiones de capas |
| 2 | **v13** | [Abrir en Colab](https://colab.research.google.com/github/ChuyMap07/owen/blob/main/entrenamiento/owen_v13_colab.ipynb) | v12 | Trabajos de varios pasos en una sola petición («recorta, calcula las hectáreas y píntalo»), estudios de sitios («¿dónde conviene poner una clínica?») y varios mapas con pestañas; repasa más lo que falló en la v12: mapas y animaciones |
| 3 | **v14** | [Abrir en Colab](https://colab.research.google.com/github/ChuyMap07/owen/blob/main/entrenamiento/owen_v14_colab.ipynb) | v13 | Buscador mundial y servicios de mapas, consultas, selección y geoprocesos encadenados. Repasa sitios, mapas, animaciones y cómo seguir la conversación |
| 4 | **v15** | [Abrir en Colab](https://colab.research.google.com/github/ChuyMap07/owen/blob/main/entrenamiento/owen_v15_colab.ipynb) | v14 | Distinguir conteos, selecciones y extracciones. Encadenar recortes, cálculos y estilos sobre la capa correcta. Pedir datos faltantes y preparar informes y bitácoras |
| 5 | **v16** | [Abrir en Colab](https://colab.research.google.com/github/ChuyMap07/owen/blob/main/entrenamiento/owen_v16_colab.ipynb) | v15 | Resolver peticiones de varios pasos redactadas de distintas maneras, corregir una capa o campo y comprobar la salida. Analizar cambios entre imágenes de satélite |
| 6 | **v17** | [Abrir en Colab](https://colab.research.google.com/github/ChuyMap07/owen/blob/main/entrenamiento/owen_v17_colab.ipynb) | v16 | Practicar análisis de campo por zona y distancia con proyectos simulados. Guardar y repetir procedimientos |
| 7 | **v18** | [Abrir en Colab](https://colab.research.google.com/github/ChuyMap07/owen/blob/main/entrenamiento/owen_v18_colab.ipynb) | v17 | Elegir pasos directos y repasar flujos SIG. Objetos en imágenes, geología, trazos, cuencas y escenas 3D |
| 8 | **v19** | [Abrir en Colab](https://colab.research.google.com/github/ChuyMap07/owen/blob/main/entrenamiento/owen_v19_colab.ipynb) | v18 | Consolidar el trabajo diario, el seguimiento y los planes con verificación. Mapas dibujados y simbología avanzada |

## Cómo se usa

1. Toca **Abrir en Colab** e inicia sesión con la cuenta de Google donde están los entrenamientos anteriores.
2. En **Entorno de ejecución › Cambiar tipo de entorno de ejecución** comprueba la GPU. En v16 se prefiere A100 y se admite T4. En las demás versiones elige T4.
3. Menú **Entorno de ejecución › Ejecutar todas**. Acepta el permiso de Drive y deja la pestaña abierta.
4. Si se desconecta, repite los pasos 2 y 3: continúa donde se quedó.
5. Revisa el `resultado.json` de la carpeta de ejecución en `Mi unidad/owen-entrenamiento-<versión>` antes de continuar.
   Desde la v14 compara los aciertos por familia, las pérdidas y las omisiones. Consulta el [diagnóstico de v14](../docs/validacion/V14.md) y la [guía de v15 a v19](../docs/validacion/V15_V19.md).

## El ZIP

La **v14** obtiene [el código fuente verificado](https://codeload.github.com/ChuyMap07/owen/zip/e58345e6e02124ba5696ca58574660d08931358d) de GitHub y conserva una copia en Drive.
Si falla la descarga automática, sube ese archivo como **owen-v14-fuentes.zip** a Mi unidad.

La **v15** usa [la revisión posterior a la prueba de v14](https://codeload.github.com/ChuyMap07/owen/zip/5aefa0ce16273cf36b7d75dc3bcba4822cd64b61). Si la descarga falla, guárdala en Mi unidad como **owen-v15-fuentes.zip**. Si ya empezaste con el cuaderno anterior, conserva su carpeta y usa ese mismo cuaderno para reanudarlo.

La **v16** usa [la misma revisión en ambas GPU](https://codeload.github.com/ChuyMap07/owen/zip/d7b40cf14e3e0afc2e4a2889e8307cb96aaf6e45). Si la descarga falla, guárdala en Mi unidad como **owen-v16-fuentes.zip**.

De la **v17 a la v19** se usa [esta revisión](https://codeload.github.com/ChuyMap07/owen/zip/3b1fa2b1c60566b87f59d9dc1fd50367142499ce). Si la descarga falla, guárdala en Mi unidad como **owen-v15-v19-fuentes.zip**.

Las versiones **v12 y v13** usan [`owen-entrenamiento.zip`](https://github.com/ChuyMap07/owen/raw/main/entrenamiento/owen-entrenamiento.zip) (Owen 2.85.0).
**No hace falta bajarlo**, los cuadernos lo toman solos de aquí. Si uno no pudiera, súbelo a `Mi unidad` y vuelve a ejecutar.

## Lo que hay que saber

- Las órdenes desde el celular (QField y Telegram) no llevan cuaderno: usan las mismas herramientas, no hay nada que enseñarle al modelo.
- Los mapas dibujados y la simbología avanzada pasaron de la v18 a la v19: así las dos quedan de un tamaño parecido.
- Cada ejecución guarda en Drive el código exacto y los ejemplos con los que empezó, así que actualizar esta carpeta no afecta a una que va a la mitad.
- Los cuadernos los escribe `training/hacer_cuadernos.py`; lo que estrena cada versión y su refuerzo están en `training/versiones.json`.
