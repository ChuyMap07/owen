# Entrenar a Owen en Google Colab

Un cuaderno por versión. **Se entrenan en este orden**, porque cada una parte del modelo que dejó la anterior.

| Orden | Versión | Cuaderno | Necesita | Qué aprende |
|---|---|---|---|---|
| 1 | **v12** | [Abrir en Colab](https://colab.research.google.com/github/ChuyMap07/owen/blob/main/entrenamiento/owen_v12_colab.ipynb) | v11 | Mapas con diseño y edición de layouts, atlas y dashboards, animaciones en el tiempo, archivos de CAD y ArcGIS Pro, comparar versiones de capas |
| 2 | **v13** | [Abrir en Colab](https://colab.research.google.com/github/ChuyMap07/owen/blob/main/entrenamiento/owen_v13_colab.ipynb) | v12 | Trabajos de varios pasos en una sola petición («recorta, calcula las hectáreas y píntalo»), estudios de sitios («¿dónde conviene poner una clínica?») y varios mapas con pestañas; repasa más lo que falló en la v12: mapas y animaciones |
| 3 | **v14** | [Abrir en Colab](https://colab.research.google.com/github/ChuyMap07/owen/blob/main/entrenamiento/owen_v14_colab.ipynb) | v13 | Buscador mundial y servicios de mapas, consultas, selección y geoprocesos encadenados. Repasa sitios, mapas, animaciones y cómo seguir la conversación |
| 4 | **v15** | [Abrir en Colab](https://colab.research.google.com/github/ChuyMap07/owen/blob/main/entrenamiento/owen_v15_colab.ipynb) | v14 | Informes que se pueden rastrear y bitácora |
| 5 | **v16** | [Abrir en Colab](https://colab.research.google.com/github/ChuyMap07/owen/blob/main/entrenamiento/owen_v16_colab.ipynb) | v15 | Cambios entre fechas con imágenes de satélite |
| 6 | **v17** | [Abrir en Colab](https://colab.research.google.com/github/ChuyMap07/owen/blob/main/entrenamiento/owen_v17_colab.ipynb) | v16 | Guardar y repetir procedimientos |
| 7 | **v18** | [Abrir en Colab](https://colab.research.google.com/github/ChuyMap07/owen/blob/main/entrenamiento/owen_v18_colab.ipynb) | v17 | Reconocer objetos en imágenes y revisarlos; rumbos, echados y fallas del SGM; trazar carreteras y vías férreas; geomorfología de cuencas en Excel; escenas 3D |
| 8 | **v19** | [Abrir en Colab](https://colab.research.google.com/github/ChuyMap07/owen/blob/main/entrenamiento/owen_v19_colab.ipynb) | v18 | Mapas dibujados como los de John Nelson; simbología avanzada, sus símbolos dentro de los mapas y la galería de ArcGIS Pro; el trabajo de todos los días en QGIS (campos, tablas, geoprocesos, relieve, imágenes, layouts), que el repaso casi no traía; seguir la conversación («ahora con Caminos», «no, la otra», «cárgala») |

## Cómo se usa

1. Toca **Abrir en Colab** e inicia sesión con la cuenta de Google donde están los entrenamientos anteriores.
2. Menú **Entorno de ejecución › Cambiar tipo de entorno de ejecución › GPU T4** › Guardar.
3. Menú **Entorno de ejecución › Ejecutar todas**. Acepta el permiso de Drive y deja la pestaña abierta.
4. Si se desconecta, repite los pasos 2 y 3: continúa donde se quedó.
5. Revisa el `resultado.json` de la carpeta de ejecución en `Mi unidad/owen-entrenamiento-<versión>` antes de continuar.
   En v14 compara los aciertos por familia, las pérdidas y las omisiones. Consulta el [diagnóstico de v14](../docs/validacion/V14.md).

## El ZIP

La **v14** obtiene [el código fuente verificado](https://codeload.github.com/ChuyMap07/owen/zip/e58345e6e02124ba5696ca58574660d08931358d) de GitHub y conserva una copia en Drive.
Si falla la descarga automática, sube ese archivo como **owen-v14-fuentes.zip** a Mi unidad.

Los demás cuadernos usan [`owen-entrenamiento.zip`](https://github.com/ChuyMap07/owen/raw/main/entrenamiento/owen-entrenamiento.zip) (Owen 2.85.0).
**No hace falta bajarlo**, los cuadernos lo toman solos de aquí. Si uno no pudiera, súbelo a `Mi unidad` y vuelve a ejecutar.

## Lo que hay que saber

- Las órdenes desde el celular (QField y Telegram) no llevan cuaderno: usan las mismas herramientas, no hay nada que enseñarle al modelo.
- Los mapas dibujados y la simbología avanzada pasaron de la v18 a la v19: así las dos quedan de un tamaño parecido.
- Cada ejecución guarda en Drive el código exacto y los ejemplos con los que empezó, así que actualizar esta carpeta no afecta a una que va a la mitad.
- Los cuadernos los escribe `training/hacer_cuadernos.py`; lo que estrena cada versión y su refuerzo están en `training/versiones.json`.
