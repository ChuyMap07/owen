---
titulo: Carreteras y vías férreas
icono: road
grupo: Estudios completos
resumen: Un trazo nuevo con las curvas, pendientes y obras que pide la norma.
herramientas: design_route, route_standards
---
## Pide un trazo

- `Traza una carretera tipo C de Ciudad Victoria a Jaumave, Tamaulipas, a 60 km/h`
- `Traza una vía férrea de carga de Reynosa a Matamoros`
- `Traza una carretera y una vía férrea de Reynosa a Matamoros` para comparar las dos

![Plano y perfil de una carretera trazada por Owen](img/trazo.png)

Con el origen y el destino basta. Owen baja el terreno, busca por dónde conviene pasar y calcula el trazo completo. Una ruta de 60 km tarda uno o dos minutos la primera vez, porque también baja el terreno.

Si escribes el nombre de un lugar, Owen usa la población y no el centro de su municipio. Al terminar te dice qué lugares usó: revísalos, porque hay nombres repetidos.

## Lo que calcula

1. **Planta:** tangentes, curvas circulares y espirales de transición, con la sobreelevación y la ampliación de cada curva.
2. **Perfil:** la rasante con sus pendientes y sus curvas verticales.
3. **Obra:** cortes, terraplenes, volúmenes acumulados, puentes, viaductos, túneles y alcantarillas propuestas.
4. **Terreno que ocupa:** el derecho de vía y los cruces con caminos, vías y ríos que ya existen.
5. **Revisión:** mide el eje terminado y dice qué cumple, qué no cumple y en qué kilómetro.

## Agregar condiciones

- `Traza una carretera tipo B a 80 km/h de Ciudad Victoria a Jaumave pasando por Güémez`
- `Traza una carretera de Jaumave a Tula, Tamaulipas, evitando la capa zonas inundables`
- `Traza una vía férrea de Reynosa a Matamoros con pendiente máxima de 1 %`
- `Traza una carretera de 23.72, -99.13 a 23.41, -99.38`

Los tipos de carretera son **ET, A, B, C y D**; para cuatro carriles, **ET4** o **A4**. Una vía férrea puede ser **de carga**, **mixta** o **de pasajeros**, con una o dos vías.

## Corregirlo

Después de un trazo, di sólo el cambio: **«ahora a 60 km/h»**, **«lo mismo evitando la capa zonas inundables»**, **«ahora como vía férrea de carga»**. Cada versión se guarda aparte y puedes compararlas.

## Con tu propia línea o tu propio terreno

- `Traza una carretera tipo D siguiendo la línea ríos`
- `Traza una carretera de Jaumave a Tula, Tamaulipas, con el MDE`

Dibuja una línea con un vértice en cada cambio de dirección: Owen le pone las curvas y la rasante, y te dice si cumple. También puedes usar una capa de puntos en el orden en que debe pasar.

## ¿Qué pide la norma?

- `¿Qué pide la norma para una carretera tipo B a 90 km/h?`
- `¿Cuál es el radio mínimo de una vía férrea de carga a 80 km/h?`

Cada valor lleva el documento de donde sale. Para carreteras se usa el **Manual de Proyecto Geométrico de Carreteras** de la SICT. Para vías férreas, la **NOM-003-ARTF-2023** y el **Reglamento del Servicio Ferroviario**; donde México no fija un límite, como la pendiente máxima, se usan referencias ferroviarias y Owen lo dice.

## Los archivos

Quedan en **Trazos**, dentro de tu carpeta de descargas:

- **trazo.gpkg** y **trazo.dxf**: el plano, para QGIS y para CAD. El eje lleva su elevación.
- **perfil.png**: el perfil con cortes, terraplenes, puentes y túneles.
- **memoria.docx** y **memoria.pdf**: valores, revisión, obras, documentos consultados y límites.
- Tablas en CSV: curvas, rasante, estaciones cada 20 m y revisión.

> Es un **anteproyecto**: sirve para comparar rutas, no para construir. El terreno mundial tiene celdas de 30 m e incluye árboles y edificios. Owen no revisa geología, hidrología, propiedad de la tierra, impacto ambiental ni costo, y no sustituye la firma de un perito.
