# Owen v11 · Serie temporal de NDVI

Abre **Acciones → Automatizar → Tendencia de NDVI**. Elige entre tres y ocho rásteres locales de una banda con el NDVI ya calculado. Escribe la fecha de adquisición de cada uno en formato AAAA-MM-DD. Revisa la lista ordenada por fecha y pulsa **Aplicar**. La herramienta `ndvi_trend` recibe las listas paralelas `layers` y `dates`.

Owen exige archivos y fechas distintos, el mismo SRC, origen, dimensiones, resolución y rotación. Si las rejillas difieren, alinea previamente las imágenes. La herramienta lee la máscara de validez y NoData, aplica la escala y el desplazamiento del archivo y excluye valores fuera de [−1, 1]. Enmascara nubes y sombras previamente. Todas las medias se calculan sobre los píxeles válidos en todas las fechas.

La capa temporal muestra la pendiente de mínimos cuadrados de cada píxel en unidades de NDVI por año medio de 365,2425 días. El marrón indica disminución, el blanco estabilidad y el verde aumento. Los colores se saturan en ±0,1. Se conservan los valores numéricos. Guarda la capa si quieres conservarla. El chat informa la cobertura común y la media por fecha. Revisa estacionalidad, sensor, nubes y cobertura antes de interpretar la pendiente. Esta estimación descriptiva por sí sola no identifica deforestación ni significación estadística.

La lectura usa bloques de 256 × 256, con cancelación. En QGIS 4 la llamada de estilo ráster utiliza el argumento de estadísticas predeterminado para evitar la sobrecarga obsoleta.
