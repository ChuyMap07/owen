# Comparación ArcGIS Pro ↔ plugin

## Inventario del CIM de ArcGIS Pro 3.x (leído por el MCP `arcgis_pro`, 2026-11-09)

Renderizadores en `arcpy.mp`: Simple, Colores graduados, Símbolos graduados, Valor único, Colores sin clasificar.
En el CIM además: HeatMap, DotDensity, Proportional, Chart, ClassBreaks (con variaciones), Rule, Dictionary,
Representation, bivariado (`CIMBivariateRendererAuthoringInfo`), efectos geométricos y de capa.

| Función ArcGIS | Estado en el plugin |
|---|---|
| Simple, valores únicos, graduados (colores/símbolos), sin clasificar, proporcional, bivariado, densidad de puntos, mapa de calor, gráficos, agrupamiento, bins, variar por atributo, filtros, dibujo de capas | ✅ (fases 1-3) |
| Ráster: estirar, clasificar, valores únicos, RGB, relieve sombreado | ✅ (fase 4) |
| Galería, importar .stylx/.lyrx | ✅ (fases 4-5) |
| Efectos de línea al importar: guiones, desplazamiento (nativos); onda, recorte, extensión, mover, rotar, invertir (0.5.2, `core/line_effects.py`, generador de geometría en píxeles) | ✅ solo importación; sin interfaz propia aún |
| Efectos de línea pendientes: flecha, zigzag (jog), escala, buffer, donut, polígono cónico, suprimir | ⏳ |
| **Etiquetado** (`CIMLabelClass`, Maplex, ubicación) | ⏳ por construir |
| **Renderizador por reglas** (`CIMRuleRenderer`) | ⏳ por construir |
| **Efectos de capa** (sombra, desenfoque, escala de grises, etc.) | ⏳ por construir (QGIS: efectos de dibujo) |
| Ráster: discreto, campo vectorial | ✅ comparados en 0.37.0 y 0.40.0 |
| Variables visuales al importar .lyrx | ✅ comparadas en 0.7.2 y 0.37.0 |
| Nube de puntos, TIN, vóxel, red, diccionario | fuera de alcance por ahora |

## Siguiente paso propuesto
Configurar a mano en ArcGIS una simbología por vez sobre `inegi_mina_p_50k_2000` (capa de puntos) o una
capa de líneas/polígonos; leer su CIM, comparar y construir lo que difiera, empezando por los ⏳.

## 0.5.2
Parámetros de cada efecto leídos del CIM de ArcGIS (valores por defecto). **No** se ha comparado el dibujo contra ArcGIS: falta aplicar los efectos en `RH20Aa_hl` y contrastar amplitud y periodo de la onda.

## 0.5.3
Aplicado en `RH20Aa_hl` (luego restaurado) por el MCP: onda `{amplitude 3, period 8, waveform Sinus, seed 1}` + recorte `{beginCut 2, endCut 2}`; ArcGIS los acepta y los devuelve tal cual. Corrección: el periodo de la onda va directo como longitud de onda de QGIS (antes se duplicaba por una suposición). Sigue sin compararse el dibujo píxel a píxel; falta confirmar si la amplitud de ArcGIS es de cresta a eje o pico a pico.

## 0.5.4
Efectos añadidos al importar: zigzag (Jog, aproximado), escala, suprimir, buffer y polígono cónico (estos dos dibujan un relleno del color del trazo). En QGIS 4 todos se dibujan; el cónico y el zigzag **no están verificados** contra ArcGIS. Onda de QGIS: pico a pico = 2 × amplitud (medido); falta confirmar lo mismo en ArcGIS. Sin convertir: flecha, donut. Siguen sin panel de edición.

## 0.5.5
- Cónico corregido: `taper()` no existe en QGIS; ahora `tapered_buffer()`.
- Pestaña **Efectos** (`ui/panel_effects.py`): lista ordenada de efectos con sus parámetros de ArcGIS, "Aplicar a la capa" y "Limpiar capa" (`cim.apply_line_effects` / `clear_line_effects`). Solo capas de líneas.
- Limitaciones: los efectos viven en el símbolo, no en la configuración del plugin; si otra pestaña reconstruye el símbolo, se pierden. Al limpiar un efecto que dio polígono solo se recupera el color de la línea. No probada la pestaña dentro del dock real (solo el panel suelto y el motor).

## 0.5.6
Los efectos de línea se guardan en la configuración de la capa (`line_effects`) y se reaplican en cada cambio del panel y al recargar. "Limpiar capa" vacía la lista. Probado en el dock real en QGIS 4 (aplicar, cambiar otra opción, recargar, limpiar). Sigue pendiente: al limpiar un efecto que dio polígono solo se recupera el color.

## 0.5.8
Revisión de efectos de línea: (a) pestaña Efectos desactivada con aviso fuera de capas de líneas; (b) los generadores del plugin llevan la marca `/*simbologia_avanzada` y `clear_line_effects` ya no toca los hechos a mano; (c) el grosor original se guarda en la marca y se restaura al limpiar un efecto que dio polígono. README y changelog actualizados.

## 0.5.9 (polígonos)
`RH20Aa_ha` en ArcGIS: `CIMSimpleRenderer` con trazo 0.7 pt RGB 110/110/110 y relleno RGB 197/252/252; el importador ya lo convertía. Los rellenos de ArcGIS (sólido, achurado, degradado, imagen, agua) ya tenían equivalente nativo; lo que faltaba eran los **efectos sobre polígonos**: ahora se aplican en la pestaña Efectos (a las capas de relleno) y al importar `.lyrx`, con donut nuevo. No comparados contra el dibujo de ArcGIS. Pendiente: trazo con degradado/imagen (se aproxima a sólido), efectos sobre el trazo del polígono, achurado desplazado.

## 0.6.0 (etiquetas)
Capa `inegi_mina_p_50k_2000`, clase de etiqueta leída del CIM: expresión Arcade `$feature.condicion`, Tahoma Regular 10 pt, negro, sin halo, sin límite de escala, sin superposición, `AroundPoint` con prioridades (arriba-derecha 1; arriba-izq., arriba-centro, centro-der., abajo-der. 2; resto 3).
El plugin lo convierte a `"condicion"`, Tahoma 10, mismas posiciones en ese orden; verificado con datos. Pestaña Etiquetas + importación desde `.lyrx`.
Sin replicar aún: Maplex (apilado, truncado, reducción de fuente, rutas de contorno), pesos de etiqueta/entidad, etiquetas por clases múltiples, llamadas (callouts), una etiqueta por nombre.

## 0.6.1 (efectos de capa, reglas, ráster)
Efectos de capa (`core/layer_effects.py`) leídos del CIM: brillo, contraste y saturación son % con 100 = sin cambio; gris, sepia, invertir y transparencia 0-100; sombra `{xOffset, yOffset, shadowRadius, color}`; desenfoque `{blurRadius}`. Se aplican como pila de efectos del renderizador y se guardan en la capa. Sin equivalente: invertir, rotar tono, brillo difuso (bloom). Gris parcial se aplica completo si ≥ 50 %. No comparados contra el dibujo de ArcGIS.
**Reglas:** `CIMRuleRenderer` de ArcGIS es el de *reglas de simbolización* (representaciones cartográficas, `CIMSymbolizationRule` solo trae escalas y símbolo); la simbología condicional de ArcGIS Pro se hace con valores únicos por expresión, que el plugin ya cubre. No se construyó.
**Ráster Discreto / Campo vectorial:** sin construir. No hay un ráster en el proyecto de ArcGIS para leer su CIM y QGIS no tiene renderizador de campo vectorial nativo; no quise inventar el comportamiento.

## 0.7.0 (fase 7) — comparado en 0.37.0 y 0.40.0
Construido desde la documentación del CIM / de ArcGIS Pro, **sin** ver el comportamiento real. Pendiente comparar:
- **Variables visuales de `.lyrx`** (`core/visual_variables.py`). Claves supuestas: `valueExpressionInfo.expression`, `minValue`/`maxValue`, `minSize`/`maxSize`, `valueRepresentation` (Radius/Diameter/Area), `colorRamp`, `visualVariableInfoZ` + `rotationTypeZ`, `minTransparency`/`maxTransparency`. Configurar a mano en ArcGIS una variación de cada tipo, exportar el `.lyrx`, y ver qué claves trae de verdad. En transparencia no se sabe cómo guarda el rango: hoy usa 0–70 % y avisa.
- **Ráster Discreto**: ¿ArcGIS parte el rango en intervalos iguales? ¿Cómo etiqueta?
- **Ráster Campo vectorial**: ¿misma convención de dirección (geográfica/aritmética, "de dónde viene")? ¿Tamaño de flecha por magnitud?
- **Estirar**: gamma (¿p^gamma o p^(1/gamma)?), invertir y ecualización de histograma.
- **Importar simbología de otra capa**: probar con capas reales (campos distintos, etiquetas, gráficos).

## 0.7.1
Prueba en QGIS 4 real de la fase 7 (29 pruebas de fase 7 + importar/deshacer/restablecer con capas de memoria: categorías con campo renombrado `tipo`→`clase`, deshacer y restablecer devuelven el símbolo único). Fallo encontrado: un id de renderizador desconocido en el selector lanzaba `AttributeError` (`panel` era `None`) y abría un diálogo modal; ahora se reporta en la barra de mensajes, con prueba.

## 0.7.2 — variables visuales VERIFICADAS contra ArcGIS Pro
Aplicadas por el MCP a `inegi_mina_p_50k_2000` (campo `gid`, 1–5005) y leídas del CIM; el símbolo original se restauró.
| Variable | Claves reales del CIM | Resultado |
|---|---|---|
| Tamaño | `valueExpressionInfo.expression`, `minValue`, `maxValue`, `minSize`, `maxSize`, `valueRepresentation` (Radius), `normalizationType` | coincide con lo supuesto |
| Color | `valueExpressionInfo`, `minValue`, `maxValue`, `colorRamp{fromColor,toColor}` | coincide |
| Rotación | `visualVariableInfoZ.valueExpressionInfo`, `rotationTypeZ` (Geographic) | coincide |
| Transparencia | **solo** `valueExpressionInfo` y `normalizationType`; **sin** rango | **corregido**: el plugin suponía `minTransparency/maxTransparency`; ahora la expresión es el % directo (identidad 0–100) |
Cambios: transparencia sin rango; expresiones Arcade aritméticas (`$feature.gid / 5005 * 80`) se convierten sustituyendo los campos y avisan. Sin verificar aún: si `Radius` implica duplicar en QGIS (diámetro), y Discreto, Campo vectorial y gamma (no hay ráster en ArcGIS).

## 0.7.3 — etiquetas Maplex (valores leídos del CIM de ArcGIS Pro)
Por defecto: apilado `maximumNumberOfLines 3`, `maximumNumberOfCharsPerLine 24`, `minimumNumberOfCharsPerLine 3`; `canStackLabel true`, `canTruncateLabel false`, `whereClause` por clase; llamadas `CIMSimpleLineCallout{lineSymbol,autoSnap}`, `CIMBackgroundCallout`, `CIMBalloonCallout`, `CIMPointSymbolCallout`.
- **Apilado**: solo si el `.lyrx` usa Maplex (`labelEngine`); `wordwrap` + límite de líneas (el resto se corta). Verificado en QGIS: 3 líneas de ≤10 caracteres.
- **Clases múltiples**: etiquetado por reglas; cada `whereClause` es el filtro de la regla (se copia tal cual: SQL simple sirve en QGIS).
- **Llamadas**: línea guía de QGIS (`QgsSimpleLineCallout`); fondo/globo se aproximan con aviso. No se copian estilos de la línea.
- **Truncado**: sin equivalente, se avisa. Sin verificar visualmente contra ArcGIS (no se comparó el dibujo).
- El panel Etiquetas edita una sola clase; un etiquetado por reglas importado se muestra apagado en el panel.

## 0.7.4 — efectos de capa verificados contra ArcGIS Pro
Aplicados por el MCP a `RH20Aa_ha` (restaurada después). Estructura real del CIM: `enableLayerEffects`, `layerEffectsMode: Layer` y `layerEffects = [ { effects: [...] } ]`; no se aceptan efectos sueltos en `layerEffects`, van dentro de un `CIMLayerEffect`. Claves leídas, iguales a las que usa el plugin: sombra `{xOffset, yOffset, shadowRadius, color}`, desenfoque `{blurRadius}`, brillo/contraste/saturación/grises/sepia/transparencia/invertir `{strength}`; cada efecto tiene `enabled`. El `.lyrx` ahora importa los efectos activos (los desactivados se omiten).
Fallo corregido: la lista de efectos de la pestaña fallaba al mostrar la sombra (el color es un diccionario). Sin verificar: que la escala de brillo/contraste (100 = neutro) sea la de ArcGIS: ArcGIS guarda el número tal cual, pero no se comparó el dibujo.

## 0.7.5 — trazo con degradado y achurado desplazado (4c)
Aplicados por el MCP a `RH20Aa_ha` y leídos del CIM (símbolo restaurado después).
- **`CIMGradientStroke`**: `gradientMethod` (`AcrossLine`), `gradientType` (`Discrete`/continuo), `interval`, `gradientSize`+`gradientSizeUnits` (`Relative`), `colorRamp{fromColor,toColor}`, `width`. Antes se convertía a línea sólida; ahora es `QgsLineburstSymbolLayer` (degradado a lo ancho; rampa de 2 colores; se midieron 9 tonos distintos en el corte transversal). Aproximado, con aviso: degradado discreto → continuo; `AlongLine` → a lo ancho.
- **`CIMHatchFill`**: `offsetX` y `offsetY` desplazan el origen del patrón; QGIS solo desplaza líneas en perpendicular, así que se proyecta `(x, y)` sobre la normal: `−x·sen(ángulo) + y·cos(ángulo)`. **El signo no se verificó contra el dibujo de ArcGIS.** Antes solo se usaba `offsetX` tal cual.
- **`CIMPictureStroke`**: sigue como línea sólida con aviso (no hay equivalente directo).

## 0.8.0 — Terreno y mezcla (recetas de 3 videos de ArcGIS Pro)
Fuente: transcripciones de los videos "Make Your Map Depressed", "Trippy AI-Generated Terrain Contours" e "Hillshade that looks hand-drawn?" (el cuarto, "I Thought I Needed Photoshop", no tiene subtítulos: **no se pudo revisar**). Se descartó todo lo 3D real. **Todo POR VERIFICAR contra ArcGIS Pro**: se construyó desde lo que dicen los videos, no desde el CIM.
- **Modos de mezcla** (`core/blend.py`): 12 modos de capa y de entidades (Multiplicar, Luz suave, Luz fuerte, Burn…). En QGIS 4 `setBlendMode` pide `QPainter.CompositionMode`, no `Qgis.BlendMode`.
- **Sombreado grafito** (`core/terrain.py`): hillshade + curvatura fina + curvatura generalizada (dos medias móviles, la 2.ª de la mitad de tamaño) con Luz suave, estiradas a 4 desviaciones, remuestreo bilineal; el MDE arriba con Luz suave (opcional). La curvatura es el laplaciano negado (cresta > 0), **no** la fórmula exacta de la función Curvatura de ArcGIS; escribe 2 GeoTIFF float32 en la carpeta elegida.
- **Terrazas falso 3D**: `gdal:contour_polygon` sobre el MDE suavizado; desplazamiento Y = `-elevación / divisor` en puntos (propiedad definida por datos) y color por elevación; capa de iluminación aparte (borde negro grueso, Multiplicar, 50 %).
- **Sin equivalente / no hecho**: efecto Onda aleatoria (trazo a mano), recorte "enmascarar" con Luz fuerte del área hundida (en QGIS se resuelve con sombra interior nativa), grupo de capas con mezcla propia.

## 0.8.1 — ráster VERIFICADO contra ArcGIS Pro (`dem_prueba.tif`, 200×200, generado para esto)
Leído del CIM por el MCP (el MCP solo devuelve texto si el código lanza una excepción; `print` no se ve).
- **Estirado (`CIMRasterStretchColorizer`)**: por defecto `stretchType PercentMinimumMaximum`, `minPercent/maxPercent 0.5`, `standardDeviationParam 2`, `statsType Dataset`, `useGammaStretch False`, `gammaValue 1`, `invert False`. Corregido: el plugin recortaba 2 % y partía de Mínimo-máximo; ahora 0.5 % y Recorte por porcentaje. Gamma e invertir se guardan como `useGammaStretch`/`gammaValue`/`invert` (nombres confirmados); **la fórmula de gamma sigue sin verificar** (necesita comparar el dibujo).
- **Clasificar (`CIMRasterClassifyColorizer`)**: `classificationMethod EqualInterval`, `field Value`, `minimumBreak = mínimo`; con 5 clases los cortes son intervalos iguales entre mín y máx (coincide con `build_discrete`). Etiquetas reales: `-38.916 - 302.689`, `302.69 - 644.295`… (primera clase **también** es rango, sin "≤"; 3 decimales; la clase siguiente empieza en el corte + 0.001). Corregido en Clasificar y Discreto.
- **Discreto** (corregido en 0.11.0: la especificación sí tiene `CIMRasterDiscreteColorColorizer {numColors, colorRamp, colormap}`; `arcpy` no lo expone): `arcpy` solo acepta `RasterClassifyColorizer`, `RasterUniqueValueColorizer` y `RasterStretchColorizer`; no hay un CIM "Discreto" aparte, así que se toma Clasificar como equivalente.
- **Campo vectorial y curvatura**: sin verificar (no hay forma de leerlos por arcpy aquí).

## 0.8.2 — lo que no tenía equivalente
CIM leído de ArcGIS Pro: `CIMGeometricEffectWave {amplitude, period, seed, waveform}` (Sinus/Square/Triangle/Random), `CIMPictureStroke {url, width, tintColor}`.
- **Onda aleatoria**: `waveform Random` → `wave_randomized` de QGIS (periodo ±25 %, amplitud 50-100 %, misma semilla = mismo dibujo). Parecida, **no idéntica** a la de ArcGIS (otro generador aleatorio). Square y Triangle se dibujan senoidales. Disponible en la pestaña Efectos y al importar `.lyrx`.
- **Trazo de imagen**: con imagen incrustada (`data:image/...`) → `QgsRasterLineSymbolLayer`; con URL externa sigue siendo línea sólida con aviso. Tinte omitido.
- **Siguen sin equivalente**: efectos de capa Invertir, Rotar tono y Brillo difuso (`QgsColorEffect` no los tiene); grupo de capas con mezcla propia (en QGIS la mezcla es por capa); recorte por máscara con Luz fuerte (se usa sombra interior nativa); truncado de etiquetas.

## 0.8.3 — lo que "no tenía equivalente", resuelto de otra forma
CIM leído de ArcGIS Pro: `CIMInvertEffect {strength}`, `CIMHueRotateEffect {angle}`, `CIMBloomEffect {radius, intensity, threshold}`, `CIMMaplexLabelPlacementProperties {canTruncateLabel, truncationMinimumLength, truncationMarkerCharacter, truncationPreferredCharacters, truncationExcludedCharacters}`. Todo POR VERIFICAR contra el dibujo de ArcGIS.
- **Grupo con modo de mezcla** (`core/composite.py`): `QgsGroupLayer` dibuja varias capas como una sola, con su propia mezcla y opacidad. Las capas hijas no se dibujan aparte.
- **Máscara**: no hay recorte por máscara; la capa gris 50 % se construye con un hueco (`difference` del área con un rectángulo enorme, porque `@map_extent` no existe al dibujar). Probado con render: fuera del área y centro quedan en gris neutro (128 ± 3) con Luz fuerte y el borde interior queda oscuro (< 60).
- **Área hundida / elevada** (video 1): dos trazos de degradado sobre el borde (80 pt movido 12/-12 y 20 pt movido 6/-6) + borde gris claro; elevada = degradado invertido y relleno gris 50 %. Botón en la pestaña Terreno.
- **Invertir y Rotar tono**: ráster → filtro nativo `invertColors` (rotar tono no existe: aviso). Vector → expresión de color con el color original incrustado (`/*sa:#rrggbb*/`), así reaplicar o quitar no acumula. Solo colores de relleno y trazo.
- **Brillo difuso**: aproximado con resplandor exterior blanco.
- **Ondas cuadrada y triangular**: vértices a ± amplitud cada medio periodo, perpendiculares a la línea (periodo completo = `period`).
- **Truncado de etiquetas**: aproximado, recorta a un largo fijo (15 caracteres, o `truncationMinimumLength` si es mayor) con el marcador del CIM; ArcGIS recorta solo si no cabe. Caracteres preferidos/excluidos ignorados.

## 0.8.4 — ráster verificado numéricamente contra ArcGIS Pro (`dem_prueba.tif` 200×200, celda 30 m)
Método: `arcpy.sa` (Spatial Analyst) para curvatura e hillshade, y `MapView.exportToPNG` (200×200, solo la capa visible) para comparar el dibujo; las capas se dejaron visibles como estaban. Las imágenes y rásteres de ArcGIS no se copian al repositorio; la prueba lleva solo un parche de 6×6 números.
| Qué | Resultado |
|---|---|
| **Curvatura** | `arcpy.sa.Curvature` = Zevenbergen-Thorne `-2(D+E)·100`; correlación 1.0, diferencia máxima 1e-8. Mi laplaciano daba lo mismo ÷ 100: **corregido** (`terrain.curvature` ×100). |
| **Hillshade** (315°, 45°, Z=1) | correlación 0.99996 con el de QGIS (dif. media 0.66 de 255); GDAL 0.99997. Coincide. |
| **Gamma** | ArcGIS pinta `gris = p ^ (1/γ)` (error 0.002 con γ = 2 y 0.5). Es lo que ya hacía el plugin (γ > 1 aclara); queda fijado con prueba numérica. |
| **Estirados** (rampa negro→blanco) | Recorte 0.5 %: corr. 0.986, dif. media 3.8/255; Desviación estándar 2: 0.982, 5.4; Ecualización de histograma: 0.974, 6.7. Coinciden en forma; la diferencia viene de que ArcGIS usa un histograma aproximado (`stretchStats`). |
| **Campo vectorial** | **No verificable**: arcpy no acepta ese colorizer (solo Classify, UniqueValue, Stretch). Sigue desde la documentación. |
Truco del MCP de ArcGIS: `print` no se devuelve; solo el texto de una excepción (`raise Exception("OUT ...")`).

## 0.9.0 (fase 9) — POR VERIFICAR contra ArcGIS Pro
Construido sin el MCP de ArcGIS (sesión en la nube); probado en QGIS 3.34 (243 pruebas). Pendiente comparar en local:
- **Diccionario** (`core/dictionary.py`): ArcGIS arma las claves con el script Arcade del estilo de diccionario y superpone los símbolos. Aquí la clave sale de hasta 3 campos (unidos con un separador, o una clave por campo superpuesta) y el símbolo se busca **por nombre** en el estilo de QGIS. Verificar: ¿qué nombre reciben en `read_stylx` los símbolos de un `.stylx` de diccionario (columna `NAME` o `KEY`)? ¿Qué trae el CIM `CIMDictionaryRenderer` (`dictionaryName`, `fieldMap`, `symbolConfigurations`) para poder importarlo de un `.lyrx`?
- **Mapa de colores**: se muestran solo los valores presentes en la banda (la tabla de un ráster de 8 bits trae 256). Verificar si ArcGIS lista todas las entradas o solo las presentes, y cómo etiqueta. Lector de `.clr` nativo de QGIS (`valor R G B`).
- **Rotar tono en ráster**: giro HSV del color (los grises no cambian). Verificar contra `CIMHueRotateEffect` en un ráster de ArcGIS (¿HSV o HSL?, ¿afecta a rásteres en escala de grises?).
- **Imagen externa y tinte**: URL descargada con la red de QGIS y guardada en `<perfil>/simbologia_avanzada/imagenes`; `file://` y rutas locales. Tinte = multiplicación del color de cada píxel por el tinte. Verificar con un `.stylx` que traiga `tintColor`.
- **Correcciones** encontradas al correr las pruebas en QGIS 3.34: (1) `blend.current_blend` devolvía "Normal" siempre en QGIS 3 (PyQt5 da el modo como entero); (2) Invertir/Rotar tono de vectores se aplicaban al renderizador anterior y se perdían al poner el nuevo.
- Ya existía y no faltaba: "Todos los demás valores" en Valores únicos.

## 0.10.0 (fase 10, Maplex) — POR VERIFICAR contra ArcGIS Pro
**Corregido en 0.11.0**: `labelRepeatInterval`/`repetitionInterval` no existen (es `minimumRepetitionInterval`) y "nunca quitar" es `neverRemoveLabel`, no `canRemoveOverlappingLabel`.
Construido sin el MCP (sesión en la nube); 250 pruebas en QGIS 3.34. Los **nombres de las claves del CIM** salen de la
documentación y hay que confirmarlos leyendo `maplexLabelPlacementProperties` de una capa configurada a mano:
`featureWeight`, `labelBuffer`, `thinDuplicateLabels` + `thinningDistance`/`thinningDistanceUnit`, `minimumSizeForLabeling` +
`minimumFeatureSizeUnit`, `canOverrunFeature` + `maximumLabelOverrun`/`maximumLabelOverrunUnit`, `repeatLabel` + intervalo
(se aceptan `labelRepeatInterval`, `repetitionInterval` o `repeatInterval`), `canRemoveOverlappingLabel`, `canAbbreviateLabel` +
`dictionaryName`, `canKeyNumberLabel`, `canReduceFontSize`, `strategyPriorities`.
- **Peso de entidad**: factor de obstáculo = peso / 500 (500 → 1, el normal de QGIS; 1000 → 2). Verificar si el efecto se parece.
- **Unidades**: se supone que las distancias vienen en puntos (→ × 0.352778 mm). Si el CIM trae otra unidad por defecto, corregir `_distance_mm`.
- **Prioridad de la clase**: no se importa (no se sabe cómo guarda ArcGIS el orden de prioridad de las clases en el CIM).
- **Abreviaturas**: el diccionario vive en el mapa, no en el `.lyrx`; solo se avisa su nombre. Ver si `arcpy` puede leer las entradas.
- **Numeración de claves**: verificar el orden real de ArcGIS (aquí arriba→abajo, izquierda→derecha) y si numera por texto o por entidad.

## 0.11.0 (fase 11) — nombres según la especificación pública del CIM (github.com/Esri/cim-spec, v3)
Los **nombres y valores de las claves** están confirmados en la especificación. El **aspecto del dibujo** está probado en QGIS con
pruebas de píxeles, pero sigue **POR VERIFICAR** contra ArcGIS Pro (sesión en la nube, sin MCP).
- **Colocación de marcadores** (`core/cim_placement.py`): AtRatioPositions, OnLine (inicio, fin, medio, medio de segmento), OnVertices,
  AtExtremities (inicio/fin), AtMeasuredUnits (aprox.: distancia en unidades del mapa, no valores M), AroundPolygon, PolygonCenter con
  desplazamiento, InsidePolygon con cuadrícula girada, filas alternas, recorte y azar. Verificar: sentido de `offset` (se supone el mismo
  de `CIMGeometricEffectOffset`) y de `gridAngle`; que `beginPosition`/`endPosition` sean distancias en puntos.
- **Efectos**: Arrow (proporción de la punta supuesta: el doble del ancho del cuerpo), Radial, CircularSector, RegularPolygon,
  EnclosingPolygon, OffsetTangent. Sin equivalente: OffsetHatch, ControlMeasureLine, LocalizerFeather. Un trazo sobre un efecto que
  crea un polígono dibuja su contorno (antes lo rellenaba); un relleno en un símbolo de línea lo rellena.
- **Rampas**: multiparte con pesos, colores fijos y polar (por tono). Verificar el sentido `Clockwise` (se supone tono decreciente).
- **Maplex**: métodos de colocación de punto, línea y polígono, `constrainOffset`, `primaryOffset`, fuera del polígono, una por parte.
- **`.lyrx` ráster** (menú Más ▾): Estirar, Clasificar, Valores únicos, Mapa de colores, Discreto, RGB, Relieve. Se supone que
  las bandas del CIM empiezan en 0. Campo vectorial: se dice qué elegir en el panel. Raíz cuadrada = gamma 2; logarítmico → mínimo-máximo.
- **`.lyrx` vectorial**: proporcional (tamaño = mínimo × (valor/mínimo)^0.5, o ^0.57 con Flannery; líneas: ancho lineal, **suposición**),
  densidad de puntos, mapa de calor (la intensidad máxima la calcula QGIS), gráficos. Diccionario: se avisa qué estilo y campos usar.
- **Imágenes**: `colorSubstitutions` (color exacto), tinte blanco = sin tinte, giro y desplazamiento del relleno, y el ancho del mosaico
  sale de `height` (antes se usaba el alto como ancho). Falta `scaleX`.
- **Abreviaturas**: se leen los diccionarios de Maplex de un `.mapx` (botón en Etiquetas). El tipo (Traducción, Palabra clave, Final) se ignora.

## 0.12.0 — clases de etiqueta y orden de dibujo — POR VERIFICAR contra ArcGIS Pro
Construido sin el MCP, desde la especificación del CIM y la ayuda de Esri («Set the feature drawing order»); probado en QGIS 3.34.
- **Clases de etiqueta** (`CIMLabelClass`: `name`, `whereClause`, `visibility`): cada clase es una regla del etiquetado por reglas de QGIS. Una sola clase sin filtro sigue siendo etiquetado simple. `ELSE` en la consulta (el resto de las entidades) es de QGIS y no existe en ArcGIS. Una clase nueva copia la expresión y el formato de la actual: verificar con qué valores la crea ArcGIS.
- **Consultas**: el `whereClause` se copia tal cual; si no es una expresión válida de QGIS se avisa.
- **Numeración de claves con varias clases**: los números siguen de una clase a la siguiente. Verificar si Maplex los reinicia por clase.
- **Reglas anidadas hechas en QGIS**: no se editan, se avisa.
- **Orden de dibujo** (`featureSortInfos`: `fieldName`, `sortDirection`): orden de renderizado de QGIS. «Mayor encima» = `Ascending` (el valor más alto se dibuja al final); verificar esa correspondencia con una capa ordenada a mano. Los nulos cuentan como el valor más bajo, como en geodatabases de archivo y shapefiles; en otras bases de datos ArcGIS sigue el orden de la base.
- ArcGIS no permite el orden en mapa de calor ni en colores bivariados; aquí el panel no lo impide en bivariados.

## 0.13.0 — tabla de clases de Valores únicos (de la ayuda pública de ArcGIS Pro; POR VERIFICAR contra ArcGIS Pro)
Código en `core/class_table.py` y `ui/panel_unique.py`; pruebas en `tests/test_phase12_class_table.py`.
- **Encabezados** (`CIMUniqueValueGroup.heading`): QGIS no agrupa categorías, así que cada encabezado es una categoría que ningún dato
  cumple, con el símbolo apagado; se ve en la leyenda sin el plugin. Las clases sin encabezado van primero. Al importar un `.lyrx`, un
  único grupo titulado como el campo no se trae (se supone que es el encabezado automático).
- **Aplicar color a** relleno, contorno o ambos: mismos nombres que `PolygonSymbolColorTarget`. Todavía no se lee de un `.lyrx`.
- **Más**: ordenar (nulos al final, **suposición**), invertir símbolos, valores no listados o escritos a mano, regenerar. "Dar formato a
  todos" pone el mismo símbolo a cada clase y conserva su color; ArcGIS solo cambia las propiedades comunes.
- Falta: forma del parche de leyenda, escalas por clase, descripción de la clase.

## 0.14.0 — clases de los graduados (colores y símbolos) — POR VERIFICAR contra ArcGIS Pro
Construido sin el MCP, desde la especificación del CIM y la ayuda de Esri (*Graduated colors*, *Use symbology histograms*); probado en QGIS 3.34.
- **Insertar corte / combinar clases** (Editar clases o clic derecho): pasa a Intervalo manual y conserva etiquetas y símbolos editados de las demás clases. En ArcGIS combinar es *Remove break*; verificar qué símbolo queda (aquí, el de la primera).
- **Corte crítico** (`criticalBreak`): las clases de abajo usan la primera mitad de la rampa y las de arriba la segunda. El reparto exacto es una **suposición**: leer los colores del CIM con cortes desiguales (p. ej. 1 clase abajo y 3 arriba).
- **Mínimo y máximo editables**: lo que queda fuera no se dibuja. Antes, bajar el último corte agregaba otra clase hasta el máximo.
- **Fuera de rango** (`useDefaultSymbol`, `defaultSymbol`, `defaultLabel`): nulos y valores sin clase, como clase nativa extra (valor -1e30 en la expresión). Verificar la etiqueta por defecto.
- **Exclusión** (`exclusionClause`, `useExclusionSymbol`, `exclusionSymbol`, `exclusionLabel`): expresión de QGIS (valor -2e30). El SQL que QGIS no entiende se avisa y se omite. Con Porcentaje del total, el total aún incluye lo excluido; verificar.
- **Muestra** (`sampleSize`): 10 000 por defecto, como ArcGIS. No se sabe qué registros toma ArcGIS; aquí es uniforme y siempre incluye mínimo y máximo, así que con más de 10 000 los cortes pueden diferir. El recuento usa todos los valores.
- **Aplicar color a** (`polygonSymbolColorTarget`, también desde un `.lyrx`) e **invertir símbolos** (invierte la rampa, o intercambia los tamaños).
- **Corregido**: `normalizationType` de un `.lyrx` se lee con los nombres de la especificación (`Field`, `Log`, `PercentOfTotal`); antes esa normalización se ignoraba. Los campos con espacios ya se pueden clasificar.

## 0.15.0 — ráster: vista actual, fondo, NoData, estirados y viento — POR VERIFICAR contra ArcGIS Pro
Claves de la especificación del CIM (`CIMImageLayers.md`, `CIMEnumerations.md`); probado con píxeles en QGIS 3.34. Pruebas en `tests/test_phase12_raster.py`.
- **Estadísticas** (`statsType` / `stretchStatsType`: `Dataset`, `AreaOfView`, `GlobalStats`): la vista actual (DRA) usa el recálculo nativo de
  QGIS, así que funciona sin el plugin. Desde QGIS 3.44 el recálculo solo afecta al dibujo: el mínimo y máximo del panel no se mueven con el mapa. Con Ecualización, Esri, Ninguno o un valor de fondo no sigue al mapa: hay un botón de recalcular.
- **Estirados**: Raíz cuadrada = `t^0.5`. Ninguno = 0 a 255 en 8 bits; en otros tipos, el rango de los datos (**suposición**). **Fórmulas supuestas**
  (Esri no las publica): Logarítmico = `log(1 + 255 t) / log(256)`; Esri = sigmoide centrada en la media, contraste 6
  (`ESRIStretchContrast` y `ESRIStretchMean` no se leen). Verificar exportando el mapa, como en 0.8.4.
- **Fondo** (`displayBackgroundValue`, `backgroundValue`, `backgroundColor`): en Estirar se pinta el valor exacto. En RGB QGIS solo permite
  transparencia y compara colores ya estirados: también desaparecen los píxeles que acaban con el mismo color que el fondo.
- **NoData** (`noDataColor`): nativo, en todas las simbologías ráster. QGIS también pinta con él los huecos al reproyectar.
- **Saturación** (`saturation`): filtro de la capa de QGIS, de -100 a 100. Escala sin verificar; al importar un `.lyrx` solo se avisa.
- **Viento** (`symbolizationType`): barbas de 5, 10 y 50 nudos (convención del NWS, hemisferio norte) y Beaufort con límites 1, 4, 7, 11, 17, 22, 28,
  34, 41, 48, 56 y 64 nudos; colores y tamaños propios. Flecha clasificada: 5 intervalos iguales (**suposición**).
- Falta: realce de nitidez, barbas del hemisferio sur.

## 0.16.0 — símbolo dentro del panel, tamaño por escala y máscaras — POR VERIFICAR contra ArcGIS Pro
Desde la ayuda de ArcGIS Pro 3.7 y la especificación del CIM; probado con píxeles y valores en QGIS 3.34. Pruebas en `tests/test_phase12_panel_scale_mask.py`.
- **Formato del símbolo**: el editor nativo de QGIS se abre dentro del panel (también color, rampa y texto) y cada cambio se aplica al momento.
  ArcGIS espera al botón Aplicar; aquí se usa Deshacer (menú Más ▾). La galería sigue en su propia pestaña.
- **Tamaño por escala** (`CIMScaleDependentSizeVariation`: `scale`, `size`): lineal entre paradas, mínimo dos. **Suposiciones**: lineal sobre el
  denominador de la escala, y fuera de las paradas se mantiene el tamaño de la más cercana. En ArcGIS las paradas son de cada símbolo; aquí son de la
  capa, en % de cada símbolo o en tamaño fijo. Se importa del `.lyrx`; si las clases tienen paradas distintas se usan las primeras y se avisa.
- **Máscaras** (`layerMasks`, `maskedSymbolLayers`, `featureMasks`): de capa, solo algunas capas de símbolo, o por entidad con un campo en común
  o una tabla de relación (ArcGIS usa una clase de relación muchos a muchos). ArcGIS borra píxeles; aquí se recorta la geometría al dibujar: un punto se
  oculta entero o nada (según su centro), el remate del trazo puede asomar en el corte y un efecto geométrico se reinicia en cada tramo.
  En rellenos con centroide, el centroide es el de la parte visible. Al importar un `.lyrx` solo se avisa: las capas de máscara se eligen a mano.

## 0.16.1 — ancho de los paneles ráster y Terreno
Ancho mínimo medido sin pantalla en QGIS 3.34: todos caben en 350 px (Terreno pedía 453, Mapa de colores 385, RGB 353). Falta revisarlo en Windows, donde la fuente cambia.

## 0.16.2 — ancho de Etiquetas y Efectos
Solo reparte controles en más filas y acorta textos para caber en 380 px; medido sin pantalla en QGIS 3.34, sin revisión visual.

## 0.17.0 — escala, descripción y parche de leyenda por clase — POR VERIFICAR contra ArcGIS Pro
`core/class_details.py` y `ui/class_details.py` (común a Valores únicos y Graduados); pruebas en `tests/test_class_details.py`.
- **Escalas**: `CIMSymbolReference.minScale` / `maxScale`. Usa la propiedad "capa activada" del símbolo, combinada (Y) con los filtros
  de visualización. "Todos los demás valores", excluidos y fuera de rango no tienen límite.
- **Descripción** (`description`): segunda línea de la etiqueta de la clase; también se ve en el árbol de capas de QGIS.
- **Parche** (`patch`, enumeration PatchShape): formas propias, no las de Esri. Se ve en la leyenda de las composiciones, no en el árbol
  de capas, y la capa debe estar en el proyecto. No se importan los parches 3D.

## 0.18.0 — demás tipos de simbología — POR VERIFICAR contra ArcGIS Pro
Claves tomadas de la especificación pública del CIM (`CIMRenderers.md`, v3); pruebas en `tests/test_phase13_other_types.py`.
- **Variaciones**: `normalizationType` se escribe `Field`/`Log`/`PercentOfTotal`; antes solo se leía `ByField`… y se perdía sin aviso.
  También `polygonSymbolColorTarget`, variables al azar (`randomMin`/`randomMax`, semilla = id de la entidad) y `dataValues` con
  `sizeValues`/`transparencyValues` (solo el primero y el último, con aviso).
- **Proporcional**: `unitSymbolization` (radio, área, distancia o ancho en m, km, pies, millas), `legendSymbolCount` (leyenda solo en
  puntos), `useDefaultSymbol`. Sin tamaño máximo = mínimo × (valor/mínimo)^exponente. Con valores fuera de rango el renderizador nativo es
  por categorías (dentro / fuera). Símbolo cuadrado por área: se calcula como círculo.
- **Sin clasificar** (`classBreakType` = `UnclassedColor`): se **supone** que la rampa y el rango van en `CIMColorVisualVariable`.
- **Bivariado** (`CIMBivariateRendererAuthoringInfo`): la especificación **no dice** qué valor lleva cada clase. Se aceptan pares `HL`
  (campo 1 alto, campo 2 bajo) o números `0-1`; si no se reconocen, se usa un esquema propio y se avisa. Hace falta un `.lyrx` real.
  La orientación de la leyenda (`gridOrientation`) no se aplica.
- **Densidad de puntos**: con `maintainDensity` el CIM no dice si cambia el tamaño o el valor; se cambia el tamaño y se avisa. En el panel
  se elige. Conserva la proporción de tinta (probado dibujando a dos escalas). Tope: 50 000 puntos por entidad y campo.
- **Gráficos**: `proportionalPieSizeOptions` (suma, campo o expresión, Flannery 0.57), `clockwise`, contorno, barras y `preventChartOverlap`.
  Dónde empieza el pastel no está en el CIM: queda a la derecha y se cambia en el panel. Agrupar porciones pequeñas no tiene equivalente.
- **Mapa de calor**: `referenceScale` = radio en metros del terreno; `minLabel`/`maxLabel` solo se ven en versiones de QGIS con leyenda de mapa de calor.

## 0.19.0 — símbolos alternativos y parches personalizados — POR VERIFICAR contra ArcGIS Pro
De la ayuda "Use scale-based symbol classes" y `CIMRenderers.md`; código en `core/class_details.py` y `ui/class_details.py`.
- **Alternativos** (`alternateSymbols`): sus capas van en el mismo símbolo nativo y cada una se activa en su rango. Los topes comunes se
  mueven juntos y no se aceptan rangos encimados. La opacidad de cada símbolo pasa a sus colores. El esquema de color no los cambia
  (la ayuda no dice qué hace ArcGIS).
- **Límites**: se dibuja si máxima < escala ≤ mínima, que es la opción de los mapas nuevos ("Draw up to and including the maximum scale"
  apagada). Cambia lo que decía 0.17.0.
- **Leyenda**: las composiciones muestran solo el principal; ArcGIS muestra el que se ve a la escala actual. En el árbol de capas de QGIS,
  un alternativo más grande que el principal asoma por detrás en el icono.
- **Parche personalizado**: se crea desde la entidad seleccionada. Del `.lyrx`, `CIMLegendPatch.geometryURI` apunta a datos en base64 cuyo
  formato no está documentado: se intenta el formato público de los shapefiles (**suposición**) y, si no cuadra exactamente, se avisa.

## 0.19.1 — ancho del panel Bivariado
En QGIS LTR (GitHub) pedía 395 px por el texto de una casilla; se acortó (medido en QGIS 3.34: de 375 a 249 px).

## 0.20.0 — máscara de densidad de puntos y escala del diccionario — POR VERIFICAR contra ArcGIS Pro
Las dos se hacen con renderizadores nativos y se ven sin el plugin.
- **Máscara** (`useMasking`, `maskingLayer`, `excludeDotsFromMaskedArea`): un generador de geometría recorta el polígono y los mismos puntos se
  reparten en lo que queda. Se **supone** que `excludeDotsFromMaskedArea` apagado significa puntos solo dentro. La capa de máscara debe
  seguir en el proyecto. Del `.lyrx` se trae el modo y se avisa el nombre de la capa, que se elige a mano. Un polígono sin nada de la máscara
  encima se queda sin puntos en el modo "solo dentro".
- **Diccionario** (`scalingExpressionInfo`): la expresión multiplica el tamaño (1 = original). **Suposiciones**: sin valor queda el tamaño
  original y un negativo cuenta como 0. Al importar solo se dice la expresión Arcade: hay que escribirla como expresión de QGIS en "Escalar por".

## 0.21.0 — técnicas publicadas por John Nelson (blog de Esri y adventuresinmapping.com) — POR VERIFICAR contra ArcGIS Pro
Hechas desde el **texto** de sus artículos; los videos no se vieron. Colores propios; no se copió ningún estilo, textura ni imagen suya.
- **Valores que él publica**: sombra de límite (trazo 1 pt al 50 %, degradado de 7 pt al 80 % de transparencia), costa (recorte −1 pt, playa
  movida 1/−1, barranco −1/1, ocho líneas de agua con guiones irregulares), ambiental (MDE y copias de 10 y 20 px; hillshades con Luz suave,
  pendientes invertidas con Multiplicar, hillshade de la pendiente invertido con Luz suave), cromático (rojo, verde y azul con Trama),
  guijarros (315° y 135°), achurado (8 orientaciones), Tanaka (gris neutro + mezcla). Todo lo demás (anchos, opacidades, rumbos 315/75/195,
  colores) es **elección nuestra**.
- **Cambios frente a lo suyo**: la sombra de límite va centrada y no a 3 pt por fuera; las pendientes del ambiental van al 50 % de opacidad
  (completas ennegrecían el relieve de prueba); la mezcla del Tanaka es Luz fuerte (él no dice cuál).
- **A medias**: acuarela, papel recortado y punteado no llevan textura de imagen (punteado con puntos al azar; las otras dos, lisas).
- **Comprobado con datos** (QGIS 3.34, dibujo sin pantalla): hillshade propio frente a `gdaldem` ≤ 1.5 niveles de 255; los trazos del achurado
  caen cuesta abajo con las curvas de `gdal:contour` (otro programa puede orientar las líneas al revés); luz arriba a la izquierda y sombra
  abajo a la derecha en Tanaka y costa; el velo no se corta en el borde del mapa. Relieve sintético: falta verlo con un MDE real.
- Un MDE en grados se pasa a metros con la latitud media. Las celdas sin datos quedan vacías.

## 0.22.0 — especificación de histograma y corrientes oceánicas — POR VERIFICAR contra ArcGIS Pro
Desde la especificación del CIM y la ayuda de Esri («Raster histogram stretching»). Pruebas en `tests/test_phase12_raster.py`.
- **Especificación de histograma** (`HistogramSpecification`): puntos entrada → salida (0 a 255) unidos con líneas o con una curva cúbica
  monótona (**suposición**: ArcGIS dice «spline» sin decir cuál), o igualación con el histograma de otro ráster (se guarda su forma, no la capa).
  Solo en Estirar: el realce RGB de QGIS es lineal. Un `.lyrx` trae `specificationHistogram`; los puntos (`breakPointsX/Y`) solo se avisan,
  porque la especificación no dice en qué unidades van. No se lee el `.xml` de histograma de ArcGIS: su formato no está documentado ahí.
- **Corriente oceánica** (`OceanCurrentKnots`, `OceanCurrentMetersPerSecond`): **los límites NO son los de Esri**; no aparecen en su ayuda ni en la
  especificación. Se proponen 0.25, 0.5, 0.75 y 1 m/s, editables en el panel, que también lo dice. Colores y tamaños propios.

## 0.23.0 — más técnicas de John Nelson, texturas propias y prueba con un MDE real — POR VERIFICAR contra ArcGIS Pro
- **Valores que él publica**: punto de cruz (cuadrícula de 12 pt; hilo de 2 pt, aquí 2.4; brillo 0.75 pt al 50 %; sombra 4 pt al 70 % de
  transparencia; sin la ondulación del hilo). De las demás (línea con borde, río, banda interior, límites suaves, oleaje, rayado con sombra,
  generalizar, borde despegado, destello, madera) solo se conoce el procedimiento: los números son **elección nuestra**.
- **Cambios frente a lo suyo**: el oleaje es un mosaico, no un achurado con efecto Onda; el río usa ancho interpolado, no polígonos afilados;
  generalizar abre y cierra el contorno (−d, +2d, −d); límites suaves usa un degradado, no desenfoque.
- **Texturas** (`core/textures.py`): papel, acuarela, tinta, madera y oleaje se calculan con ruido y van incrustadas en el símbolo.
- **MDE real**: Copernicus GLO-30, Iztaccíhuatl y Popocatépetl (1080 × 1080, 2174 a 5408 m), en UTM y en grados; cada sombreado tarda
  cerca de 1 s. Encontró un error: el **grafito salía negro con el MDE en grados** (factor Z sin convertir); corregido.
- **Sin equivalente**: mezclas Luminosidad, Color y Destination Out (QGIS no las ofrece), oblicua plana, símbolos dibujados de libro
  de fantasía, cubos electorales, viñeta (es de la composición) y todo lo 3D o animado.

## 0.24.0 — igualar a un estilo, y rampas y colores de un .stylx — POR VERIFICAR contra ArcGIS Pro
Desde la ayuda de Esri («Match Layer Symbology To A Style») y la especificación del CIM (`CIMColor.md`). Pruebas en `tests/test_phase15_styles.py`.
- **Igualar a un estilo** (Valores únicos, menú Más): símbolo con el nombre del valor, o de su descripción si el campo tiene un mapa de valores
  (equivale al dominio codificado). **Diferencias**: lo que no tiene símbolo conserva el suyo (ArcGIS pone el predeterminado); si no hay nombre
  exacto se ignoran mayúsculas y espacios (la ayuda no dice qué hace ArcGIS); se reconoce el « (2)» que agrega la importación.
- **Esquemas de color**: lineal, polar, fijo, multiparte y aleatorio (`minH`…`maxV`). El aleatorio no usa la semilla de ArcGIS, así que los
  colores exactos cambian; el bivariado queda como rampa en fila. **Colores**: paleta `ArcGIS: <estilo>`, sin transparencia (el formato GPL no la guarda).
- Rampas y colores se reconocen por su tipo CIM, no por el número de clase del `.stylx`, que Esri no documenta.

## 0.25.0 — lo que "no se podía" de John Nelson — POR VERIFICAR contra ArcGIS Pro
- **Luminosidad, Color, Tono, Saturación y Destination Out** (`core/bake.py`): Qt no los tiene. Se dibujan las dos capas aparte, se mezclan con
  las fórmulas del W3C y se guarda un GeoTIFF de la vista. **Es una foto**: no se actualiza sola. Se supone que ArcGIS usa esas fórmulas.
- **Viñeta**: capa de polígonos vacía con el renderizador invertido y degradado radial; sigue a la vista y a la composición.
- **Vista oblicua**: cada celda sube `altura / tan(ángulo)` y tapa lo de atrás; 25° es el valor que publica él. Sale un MDE nuevo. No se comparó
  con la herramienta Plan Oblique. No es 3D: el mapa sigue plano.
- **Montañas, cerros y árboles a pluma** (`core/drawings.py`): SVG propios, cuatro versiones de cada uno.
- **Cubos por valor**: el área del cubo interior sigue al campo (0 al máximo); encaja exacto con hexágonos regulares de vértice arriba. Su
  artículo no dice qué codifica el tamaño: es suposición.
- 3D real y animación: desde 0.32.0 y 0.31.0, ver sus secciones.

## 0.26.0 — efectos por capa de símbolo, editor de esquemas de color y aplicar a varias capas — POR VERIFICAR contra ArcGIS Pro
Desde la ayuda de Esri («Work with color schemes») y la especificación del CIM. Pruebas en `tests/test_phase15_*.py`.
- **Efectos geométricos por capa** (pestaña Efectos): cada efecto va a todas las capas o a una; se pueden cambiar y reordenar. En un polígono,
  un efecto dirigido a su contorno trabaja sobre la línea del borde, así que sirven Recorte y Extensión (solo con una parte y sin huecos:
  es lo que admite QGIS). La capa se recuerda por su posición: si cambias el orden de las capas del símbolo, revisa el efecto.
  Una capa que ya es un generador de geometría no recibe otro efecto; se avisa.
- **Editor de esquemas de color** (menú Más ▾): partes continuas y discretas con peso; mezcla RGB, HSV (con sentido) y CIE Lab; invertir y guardar
  en el estilo. QGIS no mezcla en Lab ni une partes: se guardan paradas calculadas (8 por tramo), así que al reabrirlo la mezcla sale como RGB
  con más colores. **Falta**: el tipo aleatorio (está en el botón de rampa de QGIS).
- En 0.27.1 cada color de una parte continua tiene posición libre; el primero y el último quedan en 0 % y 100 %.
- **Bivariado**: Girar 90° y Restablecer.
- **Aplicar a otras capas** (menú Más ▾): empareja campos que solo cambian en mayúsculas; si falta un campo, la capa no se puede marcar. ArcGIS Pro
  lo hace capa por capa con su herramienta de aplicar simbología.

## 0.27.0 — exportar la simbología a `.lyrx` — comparado en 0.37.0
`core/lyrx_export.py` (capa y renderizador) y `core/cim_export.py` (símbolos); menú **Más → Exportar simbología a ArcGIS Pro**. Pruebas en `tests/test_lyrx_export.py`.
- **Exporta**: símbolo único, valores únicos (varios campos, agrupados, encabezados, nulos, otros), colores y símbolos graduados, proporcionales, sin
  clasificar y mapa de calor; variaciones, escalas y símbolos alternativos por clase, tamaño por escala, orden de dibujo y efectos geométricos y de capa.
- **Comprobado con datos** (exportar y volver a importar, QGIS 3.34): valores, cortes, etiquetas, colores, tamaños en puntos, guiones, colocaciones y
  rangos. De los 116 símbolos del estilo de fábrica de QGIS se convierten 114; una flecha y una geometría por expresión dan un error claro.
- **Marcadores**: formas y SVG pasan a `CIMVectorMarker` con su trazado; los que llevan degradado, imagen o texto, a imagen.
- **Proporcionales con tamaño máximo**: ArcGIS no pone tope, así que en puntos y líneas salen como símbolo único con variable de tamaño (conserva
  los dos extremos); en polígonos se pierde el máximo y se avisa.
- **No se exporta, y se avisa** (etiquetas, filtros, densidad de puntos, gráficos, diccionario y ráster: ver 0.29.0): etiquetas, filtros, niveles de símbolo, máscaras, agrupamiento, modos de mezcla, desplazamiento por atributo,
  propiedades definidas por datos, geometría por expresión y efectos de dibujo de una capa de símbolo. Dan error: bivariado, densidad de puntos,
  gráficos, diccionario, reglas y ráster.
- **POR VERIFICAR**: que ArcGIS Pro abra el archivo; las claves salen de la especificación salvo `uRI` y `url` (la especificación pone `URI` y `URL`;
  se escriben como en los archivos de ArcGIS, de memoria), el prefijo `CIMPATH=`, el grupo de `layerEffects` sin `type`, el formato de la conexión
  a shapefile y geodatabase, y el orden de los gráficos dentro de un marcador.
- **Importador corregido**: los símbolos graduados de polígonos (marcador más `backgroundSymbol`) se rechazaban; el ancho de un marcador de imagen no
  cuadrado salía con el alto; los marcadores de imagen y de carácter perdían desplazamiento, y los de imagen también la rotación.

## 0.28.0 — herramientas de cartografía (proveedor de Procesos, `carto/`) — comparado en 0.38.0
Parámetros tomados de la ayuda pública de Esri (caja *Cartography*). Lo que se midió en ArcGIS Pro está en la sección 0.38.0, que manda sobre esta tabla.

| ArcGIS Pro | Aquí | Diferencias |
|---|---|---|
| Feature Outline Masks | Máscaras de contorno de entidades | «Muy pequeña» = menos de 1 pt (Esri no publica el límite). Guiones como línea continua |
| Feature Outline Masks (anotación) | Máscaras de contorno de etiquetas | Usa las etiquetas con `native:extractlabels`; solo rectángulo |
| Intersecting Layers Masks | Máscaras de intersección de capas | El margen se aplica a los dos símbolos |
| Create Overpass / Underpass | Crear puente / Crear túnel | Tabla en vez de clase de relación; con una misma capa la expresión es obligatoria |
| Disperse Markers | Dispersar marcadores (10 patrones) | Capa nueva, no modifica la original. El acomodo dentro de cada patrón es propio |
| Calculate Polygon Main Angle | Ángulo principal de polígono | Capa nueva; resultado de −90 a 90; «parecido» = 5° (Esri no publica ninguno de los dos) |
| Simplify Line / Polygon | Simplificar | Douglas-Peucker es el de GEOS. Wang-Müller y Zhou-Jones **aproximados**. Nada se elimina: no hay puntos de líneas colapsadas ni área mínima |
| Smooth Line / Polygon | Suavizar (PAEK, Bézier) | Los pesos de PAEK son nuestros; Bézier sale en segmentos |
| Aggregate Polygons / Points | Agregar polígonos / puntos | Los puentes son un cierre (ampliar y reducir) entre entidades distintas |
| Collapse Hydro Polygon | Colapsar polígonos de agua | Sin Taper Length; un solo identificador de origen |
| Collapse Dual Lines To Centerline | Colapsar líneas dobles | Sin tipo 3 (origen dudoso) |

- De QGIS se reutilizan GEOS (simplificar, ampliar, unir, Delaunay) y «Extraer etiquetas». Sus algoritmos de simplificar y suavizar no
  bastaban: rompen los bordes compartidos o no usan tolerancia de distancia.
- La silueta de los símbolos se comparó píxel a píxel con lo que dibuja QGIS (línea con desplazamiento a ambos lados).
- No se conservan Z ni M al simplificar y suavizar. No hay particiones cartográficas.
- Sin construir de esas cajas: Cul-De-Sac Masks, Merge Divided Roads, Thin Road Network, Collapse Road Detail, Delineate Built-Up Areas,
  Simplify Building, Simplify/Smooth Shared Edges (los bordes compartidos ya se cuidan dentro de la misma capa).

## 0.29.0 — exportar a `.lyrx` etiquetas, filtros, densidad de puntos, gráficos, diccionario y ráster — comparado en 0.37.0
`core/lyrx_export_labels.py`, `core/lyrx_export_fields.py` y `core/lyrx_export_raster.py`; pruebas en `tests/test_lyrx_export_more.py` (exportar, volver a
importar y comparar valores). Siguen dando error los bivariados (falta un `.lyrx` real) y las reglas.
- **Etiquetas**: cada clase con su texto, fuente, color, halo, escalas, consulta y colocación, en las propiedades estándar y en las de Maplex (el motor lo
  decide el mapa). Las expresiones pasan a Arcade solo si son un campo, aritmética o textos unidos con `||`; con otras, la clase se omite y se avisa.
  Se omiten con aviso: fondo, sombra, línea guía, abreviaturas y propiedades por datos.
- **Filtros**: ArcGIS usa un filtro a la vez. Sin escalas van por elección, y si hay varios encendidos se unen con OR en uno; con escalas van por escala, y se
  avisa si se enciman. El filtro propio de la capa sale como consulta de definición. Lo que no es SQL simple se copia y se avisa.
- **Densidad de puntos**: un marcador por campo y el fondo. No van la máscara ni la forma de mantener la densidad cambiando el valor del punto.
- **Gráficos**: pastel, barras y apiladas con campos, colores, contorno y tamaño; los pasteles también con tamaño por la suma o por un campo.
- **Diccionario**: sale como valores únicos con las claves que hay en los datos (hasta 3 campos), sin escala por expresión: los símbolos sueltos del plugin
  no son un estilo de diccionario de ArcGIS.
- **Ráster**: estirar, clasificar, discreto, valores únicos, mapa de colores, RGB y relieve. Si el rango del panel no es el de los datos completos, va como
  personalizado. Los puntos de una especificación de histograma no se exportan (sale mínimo-máximo, con aviso); una imagen de referencia, sí.
- **POR VERIFICAR**: que ArcGIS Pro abra estos archivos; el texto SQL de los filtros, la conexión a ráster y que `Dataset` dé el mismo rango que el plugin.
- **Importador corregido**: un pastel o barra apilada con `outlineSymbol` daba error; el color del halo de las etiquetas se ignoraba; ahora también se leen
  los filtros de visualización.
- **QGIS 4**: el aviso «modo de mezcla omitido» salía siempre en 0.27.0 (12 pruebas fallaban); corregido.

## 0.30.0 — conflictos gráficos, cartograma y anotación — conflictos comparados en 0.38.0; anotación y cartograma, sin comparar
Desde la ayuda de Esri («Detect Graphic Conflict», «Generate Contiguous Cartogram», «Convert Labels To Annotation»). Están en la Caja de
herramientas, con las demás de cartografía. Pruebas en `tests/test_phase16_*.py`.
- **Detectar conflictos gráficos**: compara la huella dibujada (`carto/footprint.py`) de dos capas o de una consigo misma. Distancia mínima (0 por
  omisión) y tolerancia de unión de líneas (1 pt), como ArcGIS; campos `FID_<capa>`. No evalúa mapa de calor, agrupamiento ni desplazamiento.
- **Cartograma contiguo** (`carto/cartogram.py`): flujo de Gastner, Seguy y More (2018), con la FFT de numpy; ArcGIS llama «Flow-Based» a su método
  predeterminado, pero no se sabe si el resultado es idéntico. Se omiten cero, negativos y vacíos, igual que ArcGIS. Agrega `error_pct`. Pide una
  capa proyectada; que sea de áreas iguales no se comprueba. El método de difusión llegó en 0.35.0.
- **Convertir etiquetas en anotación** (`carto/annotation.py`): capas de anotación nativas con escala de referencia; el texto queda a ≤ 1.5 px de la
  etiqueta (≤ 5 px en curvas). Conserva tamaño y color por entidad; avisa si se pierden otras propiedades o las líneas guía. **Diferencias**: no se
  liga a las entidades, y no se guarda en una geodatabase sino en el proyecto.
- El resto del grupo de conflictos llegó en 0.35.0. **Falta** del de anotación: contornos,
  mosaicos y actualizar la escala de referencia.

## 0.30.1 — cierre de QGIS
El editor de símbolos del panel liberaba su copia con la señal `destroyed`; si se destruía mientras corría un algoritmo de Procesos
(por ejemplo, máscaras de etiquetas), QGIS se cerraba. Lo encontraron las pruebas de GitHub en QGIS LTR y 4.x.

## 0.31.0 — animación de mapas — POR VERIFICAR contra ArcGIS Pro
Paquete aparte `animacion/`, que no importa nada de `core` ni de `ui` (hay una prueba que lo vigila) porque se unirá a otro complemento.
Desde la ayuda de Esri («Animation», «Export an animation», «Animated symbols») y la especificación del CIM (`CIMKeyframe*`,
`AnimationTransition`, `CIMAnimatedSymbolProperties`). Pruebas en `tests/test_phase17_animation.py`.

| ArcGIS Pro | Aquí |
|---|---|
| Cámara 2D, tiempo, visibilidad y transparencia de capas en cada fotograma | ✅ Al apagar una capa se desvanece |
| Fija, Ajustable, Lineal, Salto, Escalonada, Pausa; 3 s entre vistas y 2 s de pausa | ✅ ⚠ Las fórmulas de las curvas son nuestras: Fija es una curva que no se pasa del punto; Salto abre la escala con una parábola |
| Marcadores (vuelo y recorrido), seguir una línea, pasos de tiempo | ✅ |
| Textos, imágenes y texto dinámico | ✅ Con expresiones de QGIS |
| Formas: punto, elipse, rectángulo y flecha | ✅ (0.33.0) Contorno, relleno, rotación y desvanecido; no cambian de lugar entre vistas |
| Crecimiento de línea | ✅ Como símbolo animado; solo se ve al exportar y en la vista previa |
| MP4, AVI, GIF e imágenes | ✅ AVI (Motion JPEG) sin programas externos; MP4 y GIF con ffmpeg, que instala el usuario |
| Símbolos animados (GIF en 2D, solo dentro de escenas) | ✅ Propios, con `@symbol_frame`, y se mueven en el mapa. Un GIF se pone con el «Marcador animado» de QGIS |
| Inclinación, giro alrededor de un punto, exageración vertical | — 3D |
| Intervalo (`CIMKeyframeRange`) | ✅ ⚠ (0.33.0) Una capa y un campo o expresión; límites incluidos (`Overlaps`). Se filtra al dibujar: la capa no cambia y el mapa no lo muestra |
| Barrido (`swipeDirection`, `swipePercent`) | ✅ ⚠ (0.33.0) Una capa por animación, por los cuatro lados. Usa la transición de las capas |
| Transformación de geometrías (*morph*) | ✅ ⚠ (0.33.0) Capa temporal con los pasos. Entre pasos solo cuenta la parte más grande y sin huecos; los originales salen completos |
| Puntos de control de la curva, exclusión de intervalo, capas en grupo de formas | — por construir |

- **Viento** (inspirado en el mapa «silky wind» de John Nelson): solo se leyó su artículo, que remite los valores a un video; colores y tamaños son
  nuestros. Las líneas se trazan una vez en una capa temporal. Probado con el viento a 10 m de GFS (NOAA). No cruza el meridiano 180°.
- **Símbolos animados**: si otra pestaña rehace la simbología, se pierde la animación y hay que volver a aplicarla.
- Los grupos que se dibujan como una sola capa pierden su mezcla si las capas cambian entre vistas.

## 0.32.0 — simbología 3D — POR VERIFICAR contra ArcGIS Pro
Paquete `simbologia_avanzada/simbologia_3d/`, sin dependencias del resto (se unirá a otro complemento). El panel (`Symbology3DPanel`) se conecta en
`dock.py`; sin el módulo `qgis._3d` la pestaña no aparece. Pruebas en `tests/test_simbologia_3d.py`. Claves tomadas de la especificación del CIM.

| ArcGIS Pro | QGIS | Estado |
|---|---|---|
| Extrusión base, mínima, máxima y absoluta, con unidad | altura definida por datos (polígonos); una regla por valor (puntos y líneas) | hecho; más de 60 valores se agrupan en 40 intervalos |
| Techo plano con mínima o máxima en geometrías inclinadas | sube cada vértice por igual | aproximado, se avisa |
| Elevación: en el suelo, relativa, absoluta, por campo y desplazamiento | fijación de altitud y altura | hecho |
| Color por clase o por atributo en 3D | una regla 3D por clase; color por datos en polígonos | hecho; en puntos y líneas no hay color por atributo |
| Marcadores 3D: cono, cubo, cilindro, esfera, modelo glTF | mismas formas, plano, aro y modelo | hecho; sin diamante ni tetraedro |
| Símbolo 2D de frente a la cámara | cartel | hecho; sin el modo «poste» |
| Líneas: cinta, muro, cuadrada, rectangular | ancho más extrusión | hecho; el tubo redondo sale cuadrado |
| Material, textura, caras ocultas, capa sin iluminar | Phong, Gooch, textura, ocultar caras | hecho; textura solo en polígonos |
| Relieve, exageración, posición del sol | relieve del proyecto y luz direccional | hecho; la vista se abre sola desde QGIS 3.36 |
| Sombras y oclusión ambiental | existen, sin API de Python | se activan en la configuración de la vista 3D de QGIS |
| Distancia de visibilidad, agua animada, símbolos por reglas (CityEngine), edición de multiparche | no existe | fuera |

- **Comprobado con datos**: filtros de cada clase (cortes compartidos, nulos, «todos los demás», reglas anidadas), alturas, matrices y lectura del `.lyrx` con
  documentos armados desde la especificación. **Dibujo revisado** en QGIS 3.34.4 y 4.4.1 (Linux), con formas, clases, textura, modelo OBJ y cartel.
- **POR VERIFICAR**: un `.lyrx` real de una escena, sobre todo cómo distingue ArcGIS «relativa» de «absoluta» (se usa `elevationSurfaceLayerURI`);
  el botón Abrir vista 3D dentro de QGIS; y un modelo glTF.
- La orientación de los puntos cambió en QGIS 3.42 (eje Z arriba) y en QGIS 4 (las formas giran solas): un proyecto con puntos 3D guardado en una versión y
  abierto en otra necesita volver a aplicar el 3D desde el panel.

## 0.34.0 — exportar el 3D a `.lyrx` — POR VERIFICAR contra ArcGIS Pro
`simbologia_3d/lyrx_export.py`; lo llama `core/lyrx_export.py` cuando la capa tiene 3D. Comprobado con datos (exportar y volver a leer) en QGIS 3.34 y 4.4.
- **Exporta**: extrusión con unidad y exageración (dentro de la expresión), elevación, desplazamiento, sin sombreado, caras ocultas, perfil y anclaje de
  líneas en metros, cono, cubo, cilindro y esfera (`CIMglTFMarker3D` con `primitiveShapeType`), carteles y color único.
- **El alto por campo de un punto** sale como variable de tamaño en el eje de altura; en ArcGIS extruir un punto da una línea vertical.
- **No va, y se avisa**: superficie de «Relativa al suelo», modelos, plano y aro, materiales, bordes, solo muros o solo techo, y expresiones que no son aritmética.
- **POR VERIFICAR**: si ArcGIS dibuja las formas sin un modelo dentro del archivo (`modelURI`); el signo del anclaje y del rumbo; «en el suelo» como
  elevación `0` sin superficie; y la variable de tamaño por expresión con unidad.
- «Aplicar capa de ArcGIS Pro» no lee formas 3D de puntos como símbolo 2D: usa «Leer 3D de un .lyrx» en la pestaña 3D.

## 0.35.0 — resolver conflictos, propagar desplazamiento y difusión — comparado en 0.38.0, salvo la difusión
Desde la ayuda de Esri («Resolve Road Conflicts», «Propagate Displacement», «Resolve Building Conflicts», «Generate Contiguous Cartogram»).
Pruebas en `tests/test_phase17_*.py`. **Diferencia general**: ArcGIS edita la capa original; aquí se crea una nueva con la misma simbología.
- **Caminos** (`carto/displacement.py`): jerarquía (1 = más importante, 0 = fijo), 0.3 mm libres entre símbolos (orilla con orilla si empatan) y 0.5 mm
  en los extremos sueltos. Capa de desplazamiento con `dx`, `dy` y `distancia`. Se mueve lo que esté a menos de 35° de ser paralelo: ese límite es
  nuestro, Esri no lo publica. Lo que no cabe se avisa con su FID. **Falta**: agrandar glorietas cerradas y separar un camino de sí mismo.
- **Propagar**: automático, sólido o elástico. El alcance (10 veces el mayor desplazamiento) es nuestro y se puede cambiar.
- **Edificios** (`carto/buildings.py`): barreras, alineación, separaciones, tamaño mínimo y jerarquía. `oculto` = 1 no se dibuja (filtro de la
  capa); en puntos, `angulo` gira el símbolo. En ArcGIS el tamaño y la separación de barrera van por capa; aquí son iguales para todas.
  **Falta**: reducir un poco los edificios para que quepan y límites de partición.
- **Cartograma por difusión**: Gastner y Newman (2004), en `METHOD`.
- Medido con datos inventados: 292 caminos en 6 s y 1000 edificios en 4 s, sin edificios visibles encimados.

## 0.36.0 — interfaz del panel como en ArcGIS Pro
Nombres y orden tomados de la ayuda en español de Esri (doc.esri.com/es/arcgis-pro, versión vigente). **POR VERIFICAR** en pantalla: la ayuda
traduce algunos nombres de más de una forma. Pruebas en `tests/test_phase18_interface.py`.
- **Pestañas de solo icono** con el nombre arriba: Simbología principal, Variar la simbología por atributo, Filtros de visualización, Dibujo de capa
  de símbolos y Opciones avanzadas de simbología. Después van las que ArcGIS tiene en otra parte (agregación, etiquetas, efectos, terreno, galería y 3D).
- **Opciones avanzadas**: decimales de las etiquetas, exclusión, tamaño de muestra, enmascaramiento y orden de dibujo de entidades (antes repartidos).
- **Tipos** en el orden de ArcGIS; «bivariados» pasa a «bivariantes».
- **Menú Más de los graduados**: fuera de rango, excluidos, recuento, descripción, estadísticas, refrescar valores, formatear, regenerar e invertir
  símbolos; en la tabla, insertar corte encima o debajo y combinar cortes. **Falta**: Invertir valores, «Usar valores de entidades en etiquetas» y
  «Actualizar siempre las etiquetas de clase».
- **Pendiente**: nombres del ráster (la ayuda usa «Extender» y «Tipo de extensión» para el estirado), menú Más de sin clasificar, proporcionales y gráficos.

### Comprobado en ArcGIS Pro 3.4 (exportar a `.lyrx`, 0.27.0 a 0.34.0)
Ver 0.37.0: la comparación completa, con lo corregido.


## 0.37.0 — comparación con ArcGIS Pro 3.4 (simbología y `.lyrx`)

Hecha con capas de prueba y `arcpy` (dibujo a PNG con el motor de ArcGIS Pro, mismas extensiones en QGIS, diferencia media por píxel).

**Coincide** (67 archivos exportados, todos abren con sus datos enlazados; menos de 1.5 niveles de 255): símbolo único, valores únicos, graduados,
bivariantes de 2, 3 y 4 clases, sin clasificar, proporcionales, pasteles, mapa de calor, diccionario, efectos de línea y por capa, marcadores, filtros de
visualización, consulta de definición, etiquetas convertibles, tamaño por escala, ráster clasificado, único, mapa de colores, Discreto, y los
estirados mínimo-máximo, porcentaje, desviación, ecualización, raíz cuadrada y gamma. Relieve tradicional: diferencia media de 0.3 a 2.4.

**Corregido** (así dibuja ArcGIS Pro 3.4):
- *Onda*: la onda completa mide **dos** periodos, ajustados a `max(1, round(largo / 2 periodos))` ondas; la amplitud es la altura total. Cuadrada y
  triangular salen de la línea y vuelven a ella. La aleatoria es aproximada.
- *Desplazamiento* de trazos y de marcadores en línea: positivo = a la izquierda (en QGIS, a la derecha).
- *Efectos*: se dibujan en puntos de papel, no en píxeles. Antes, en una hoja a 300 ppp salían a un tercio de su tamaño.
- *Tamaño por atributo*: siempre crece en línea recta entre `minSize` y `maxSize`; `valueRepresentation` no cambia nada (antes, «Radius» se duplicaba al
  importar). Respeta tramos `dataValues` / `sizeValues`, y así se exportan las escalas por área y de Flannery.
- *Proporcionales*: el tamaño va en una `CIMSizeVisualVariable`; si falta, ArcGIS pone la suya de 4 a 90 pt. Ahora se exporta y se importa, con máximo o sin él.
- *Pasteles* con tamaño máximo: el diámetro crece en línea recta. *Barras apiladas*: el primer campo va arriba.
- *Discreto*: el color es `piso(valor) módulo número de colores` (los colores se repiten). Los intervalos iguales de antes quedan como opción.
- *Raíz cuadrada*: interpola en `√valor` y sus límites se guardan ya en raíz. *Esri*: `v² / (v² + media²)`, ajustada a 8 bits (error de 3 niveles o menos
  desde 50). *Ninguno*: todo el rango del tipo de píxel entero.
- *Relieve*: la clave es `zFactor`; con `ZFactor` el factor Z se perdía. Mapa de calor: solo `radius` (puntos enteros).
- *Bivariantes*: se exportan. Códigos y orden de colores comprobados con `Sabre_BivariateColors_Features.lyrx`, que instala ArcGIS Pro.
- *Extrusión*: los `.lyrx` creados en una escena local (Base, MinZ, MaxZ, Absolute) se importan bien.

**Diferencias que quedan**
- Relieve multidireccional: ArcGIS combina las direcciones de otra forma que el renderizador nativo de QGIS; en pendientes fuertes se ven distintos.
- Barras y barras apiladas: ArcGIS apoya la base en el punto; QGIS centra el gráfico.
- Estirado Esri y Ninguno en rásteres decimales: ArcGIS dibuja un solo color; el plugin usa el rango de los datos.
- Logarítmico: puesto desde el CIM, ArcGIS satura los valores en todos los rásteres probados. **No se pudo verificar** su fórmula.
- Ancho y alto 3D: solo se comprobó que el archivo abre y que las claves se conservan, no el dibujo en una escena.
- El código de clase de la cuadrícula de 4 × 4 de Esri no se conoce; la expresión exportada trae el suyo y ArcGIS la dibuja bien.

## 0.38.0 — herramientas de cartografía comparadas con ArcGIS Pro 3.4
Las mismas entradas (`arcpy.cartography`, escala 1:5000) en ArcGIS Pro y en el complemento, comparando geometrías y valores.

**Coincide**: Simplificar con puntos críticos y con áreas efectivas (líneas idénticas), Agregar puntos (idéntico), Crear puente y Crear túnel (máscaras y
adornos), máscaras exactas (diferencia de área menor que 0.1 % en líneas y polígonos, 2 % en puntos), Detectar conflictos (menos de 0.5 %), Resolver caminos (0.2 m),
Bézier (0.6 m), Líneas dobles (1.2 m).

**Corregido** (así trabaja ArcGIS Pro 3.4):
- *PAEK*: regresión cuadrática local con peso `exp(-3·d / tolerancia)`; la tolerancia no pasa de 1/5 del largo; en líneas abiertas el resultado se jala al extremo
  con `(1 - d / tolerancia)²`. Error menor que 0.13 m con tolerancia de 150 m (antes, 17 m).
- *Curvas críticas*: superficie × `√(0.75 / compacidad)` contra el semicírculo de diámetro igual a la tolerancia; el principio y el final de la curva se
  conservan. *Áreas ponderadas*: superficie × (alargamiento), salvo en vértices de 90° ± 15°, que pesan 1. Los límites salen de más de 5 000 líneas de prueba; en una
  línea irregular coinciden de 75 a 97 % de los vértices, porque el orden en que ArcGIS los quita no se conoce del todo.
- *Dispersar*: anillo de radio `n·paso / 2π`, cuadros con esquinas primero, cruces con radio 0.8 o 0.9 del símbolo; mismos lugares (0.01 m) y mismo orden
  si los puntos coinciden. En anillos y cruces ArcGIS puede dejar esquinas de símbolos cuadrados algo encimadas.
- *Ángulo principal*: aritmético de 0 a 180, gráfico de −90 (sin incluir) a 90, geográfico de −90 a 90 (sin incluir).
- *Agregar polígonos*: el puente cubre las rectas que miden la distancia o menos entre los dos; con lados ortogonales, solo las perpendiculares.
- *Máscaras*: rectángulo, envolvente y simplificada solo cambian los puntos; en líneas y polígonos ArcGIS siempre da la exacta.
- *Caminos*: dos que salen del mismo nudo y se abren despacio no se separan. *Propagar*: se apaga desde 85 % junto al camino movido y no lo frena el camino
  fijo; la curva se ajustó a 9 edificios (error menor que 1.5 m con 5.3 m de desplazamiento), la fórmula de Esri no se conoce.

**Diferencias que quedan**
- Dispersar: *Expandido* y *Aleatorio* acomodan distinto, y el lugar de cada punto cambia si no coinciden. Símbolos no cuadrados: sin medir.
- Agregar: en diagonal o con polígonos que ya se tocan, el puente puede ser hasta 5 % (18 % en un caso) más grande que el de ArcGIS.
- Ángulo de un cuadrado: hay dos respuestas válidas y ArcGIS no siempre elige la misma que el complemento.
- Polígonos de agua: la línea central coincide por dentro, pero en las puntas ArcGIS va a una esquina y aquí al centro del lado.
- Líneas dobles: ArcGIS une los tramos en una sola línea; aquí salen separados. Puentes: el adorno sale en dos líneas y no en una multiparte.
- Edificios: ArcGIS también los encoge y deforma un poco y puede ocultar alguno; aquí se mueven sin deformarse. Los lugares se parecen, pero no son iguales.
- Cartograma contiguo y difusión: no están en `arcpy.cartography` 3.4, no hay con qué comparar. Anotación: sin comparar.

## 0.39.0 — nombres de la interfaz leídos de ArcGIS Pro 3.4
Los textos se leyeron de los recursos en español que instala ArcGIS Pro 3.4 (panel Simbología y simbología ráster), no de la ayuda; la ayuda y el programa no
siempre dicen lo mismo. No se copió ningún archivo, icono ni imagen.
- *Ráster*: Extender, RGB, Mapa de color, Relieve con sombra; Tipo de extensión (Mínimo Máximo, Desviación Típica, Porcentaje recortado, Histograma de
  nivelación, Especificación del histograma, Logaritmo); estadísticas Dataset, Extensión actual de la vista y Personalizado; Sistema de referencia angular.
- *Clasificación*: Rupturas naturales (Jenks), Intervalos iguales, Desviación Típica, Tamaño del intervalo, Establecer como ruptura crítica.
- *Valores únicos*: Incluir todos los demás valores, Agregar valores no registrados, Nuevo encabezado, Dar formato a todos los símbolos.
- *Proporcionales, densidad, gráficos y mapa de calor*: Los datos representan, Recuento de leyendas, Valor y Tamaño de puntos, Enmascaramiento, Tipo de gráfico,
  Tipo de tamaño (Tamaño fijo, Suma de campos seleccionados, Campo), Impedir superposición de gráficos, Campo de peso, Etiqueta superior e inferior.
- Menú *Más* nuevo en Colores sin clasificar (Invertir esquema de colores, Refrescar valores, Mostrar valores nulos) y en Símbolos proporcionales.

## 0.40.0 — segunda ronda de comparación con ArcGIS Pro 3.4
Medido con `arcpy` y capas de prueba (tamaños y posiciones en píxeles).
- **Tamaño por escala — corregido**: entre dos paradas ArcGIS interpola con el **logaritmo** de la escala, no en línea recta (8 pt en 1:1 000 y 40 pt en
  1:10 000 dan 24 pt en 1:3 250, no 16). Fuera de las paradas conserva el tamaño de la más cercana, como se suponía.
- **Achurado desplazado — corregido**: el patrón se mueve entero (`offsetX` a la derecha, `offsetY` hacia arriba). QGIS invierte el sentido en 0° y 90° y en las
  líneas que bajan a la derecha, y salía al revés. A menos de 5° de los ejes QGIS redondea y puede no coincidir.
- **Campo vectorial — coincide**: `Geographic` = rumbo desde el norte, `Arithmetic` = desde el este en sentido antihorario, `From` gira 180°, y U-V ignora el sistema
  de referencia angular. La flecha mide de `minimumSymbolSize` a `maximumSymbolSize` % del cuadro (20 a 80 % de 50 píxeles), en línea recta con la magnitud;
  el tamaño por defecto pasa a 3.4–13.6 mm. ArcGIS solo lo ofrece si el ráster tiene el tipo `VECTOR_MAGDIR` o `VECTOR_UV`.
  Barbas, Beaufort y corrientes: ArcGIS crea sus clases desde el panel, no desde el archivo, así que **no se pudieron comparar**.
- **Gráfico circular**: *Usar umbral de división en zonas* junta las porciones menores que el porcentaje en «Otros valores», y *Mostrar valores no válidos* dibuja un
  pastel liso si todos los campos son nulos, cero o negativos. Se leen y se escriben en el `.lyrx`. Hecho desde la especificación, dibujo **POR VERIFICAR**.
- **Graduados, menú Más**: *Actualizar siempre las etiquetas de clase* y *Utilizar valores de entidades en etiquetas* (menor y mayor valor de cada clase).
  El formato de esas etiquetas es una **suposición**: la especificación no tiene una clave para esto.
- **Falta**: *Invertir valores* de Sin clasificar (solo cambia el orden de la leyenda) y *Dibujar símbolos sobre todas las capas*. El orden de los controles viene de la
  ayuda, no de la pantalla. Sin medir todavía: orden de dibujo, límites de escala por clase, efectos de color y modos de mezcla.

## 0.41.0 — el panel, no solo sus nombres, como en ArcGIS Pro
Estructura tomada de la ayuda de Esri (*Unique values*, *Modify symbols*, *Symbolize feature layers*) y de los textos de ArcGIS Pro 3.4. **No se comparó con el panel
en pantalla** (ArcGIS Pro no estaba abierto).
- **Cinco pestañas**, las de ArcGIS Pro. Etiquetas, efectos, agrupamiento, terreno, galería y 3D, que allá no están en este panel, pasan al menú ≡.
- **Todo se abre dentro del panel, con flecha para volver**: esas herramientas, el formato de símbolo, el editor de esquemas de color, importar y aplicar simbología,
  valores no registrados, cortes, descripción y nombres. En ventana quedan los archivos, el generador de expresiones y el selector de un color suelto del editor de esquemas.
- **Formato de símbolo**: pestañas *Galería* y *Propiedades*. Se abre con un clic en el símbolo de la clase (antes, doble clic). Los cambios se ven al momento, como con
  *Auto Apply*; no hay botón Aplicar. *Propiedades* es el editor nativo de QGIS: no tiene las subpestañas Símbolo, Capas y Estructura.
- **Valores únicos**: botones y *Más* dentro de *Clases*; *Incluir todos los demás valores* y *Mostrar recuento* en *Más*; opciones de esquema de color (relleno, contorno,
  ambos) en un botón junto al esquema; un encabezado nuevo se nombra en la tabla. La plantilla queda en *Más → Dar formato a todos los símbolos*.
- **Graduados**: mismo reparto; recuento y descripción ocultos al abrir. *Símbolos graduados* conserva *Plantilla*, como ArcGIS.
- El panel ya no se desplaza entero: crece la tabla. Los iconos vacíos de los tipos ráster y gráficos se cambiaron por iconos de QGIS que existen.

## 0.42.0 — orden de dibujo y combinación, medidos en ArcGIS Pro 3.4 (arcpy, capas de prueba)
- **Valores únicos: se dibujan en el orden de las clases**, la última encima; «todos los demás valores» queda debajo de todo. No importa el orden de la tabla. QGIS usaba
  el de la tabla: ahora el complemento pone un orden de renderizado con el lugar de la clase (marca `sa:orden de clases`). Se aplica también a colores bivariados, que en
  ArcGIS son valores únicos (este caso no se midió). En capas muy grandes QGIS tarda más, porque ordena antes de dibujar. Graduados: orden de la tabla, igual que QGIS.
- **Orden por campo**: coincide, nulos incluidos (ascendente, debajo; descendente, encima); manda sobre el de las clases.
- **Límites de escala por clase**: la escala mínima exacta sí dibuja. En la máxima exacta depende del mapa (`includeMaximumInScaleRanges`): el de prueba la tenía activa y
  dibujó; el complemento sigue el caso contrario, el de un mapa nuevo.
- **Modos de combinación**: 64 pares de colores por modo. Los 12 de QGIS y los 4 calculados (Luminosidad, Color, Tono, Saturación) dan lo mismo, con 8 niveles de 255 de
  diferencia como máximo y solo en canales casi en cero. *Dodge lineal* es el modo Adición de QGIS y se agregó. Sin equivalente: Quemadura lineal, Luz lineal, Luz de chincheta
  y Luz intensa. `Add` se dibujó como `Alpha`.
- **Fallo corregido**: el `.lyrx` no leía ni escribía `blendingMode` y `featureBlendingMode`. Nombres de los modos, los de ArcGIS Pro.
- **No se pudo medir**: brillo, contraste, saturación, grises, sepia, invertir, tono y transparencia como *efectos de capa*. arcpy los guarda en la capa pero no los dibuja al
  exportar (hoja, marco, vista ni TIFF); hace falta ArcGIS Pro abierto. Siguen **POR VERIFICAR**.

## 0.42.1 — páginas del panel
- **Fallo corregido** (de la 0.41.0, visto en QGIS 4.0.2 en Windows y repetido aquí): el recolector de basura de Python borraba la página abierta y la herramienta de dentro, o
  desconectaba su botón Aceptar. Ahora la página es de Qt y se guarda hasta que Qt la borra (`open_page` en `ui/inline.py`).

## 0.43.0 — el panel, comparado con el real en pantalla

La 0.41.0 se hizo con la documentación; esta se hizo con capturas del panel de ArcGIS Pro 3.4 abierto en la PC del usuario, con las
mismas capas de prueba (colonias, círculos, puntos). Las capturas no están en el repositorio.

| Parte | ArcGIS Pro 3.4 | Ahora en el plugin |
|---|---|---|
| Título y pestañas | «Symbology - capa»; 5 iconos sueltos con raya azul; ≡ en la misma fila; Dibujo de capa va antes que Filtros | Igual |
| Tabla de clases | Cuadrícula, filas alternas, símbolo centrado con flecha, «≤ 38»; graduados sin casillas; únicos con casilla en el encabezado | Igual. En graduados la casilla sale solo si QGIS trae una clase apagada. En únicos el campo y el número de clases van encima de la tabla, no como una fila |
| Símbolos graduados | Tamaño mínimo y máximo en filas propias, plantilla y fondo en una fila, sin pestaña Escalas; la fila crece con el símbolo | Igual (tamaños en la unidad del símbolo; dibujo limitado a 36 px) |
| Histograma | Vertical, mínimo arriba, barra de color, cortes a la izquierda, conteos grises, línea x̄ | Igual. Con los 25 valores de prueba salen las mismas 10 barras; con más datos el número de barras es nuestro (hasta 40), **POR VERIFICAR** |
| Escalas | Barra con el rango por clase | Barra de 1:100 000 000 a 1:100; se cambia con los controles de abajo, no arrastrando |
| Menú Más (graduados) | Orden leído del menú real | Mismo orden; falta *Invertir valores* |
| Opciones avanzadas | Cinco secciones plegadas | Igual |
| Filtros y Dibujo de capa | Interruptor «Habilitar…» | Igual; el filtro activo y la lista *Orden de dibujo* llegaron en la 0.44.0 |
| Formato de símbolo | Galería (tarjetas blancas, contador) y Propiedades con Símbolo, Capas y Estructura, vista previa y Aplicar automáticamente | Igual en la distribución. La galería no agrupa por estilo (favoritos primero). Capas y Estructura usan los editores de QGIS, por eso sus textos salen en el idioma de QGIS |
| Símbolo único | Símbolo, Etiqueta, Descripción | Igual: van a la leyenda y al `.lyrx` (`label`, `description` de `CIMSimpleRenderer`) |

- Al importar un `.lyrx` graduado se leen `classificationMethod`, `numberFormat.roundingValue`, `alwaysUpdateClassLabels` y `colorRamp`
  (antes: siempre «Intervalo manual», 2 decimales y la rampa por defecto). En valores únicos, también la rampa.
- Valores únicos arranca con colores aleatorios claros, con los límites que escribe ArcGIS (`CIMRandomHSVColorRamp`: S 15–30, V 99–100).
- Sin comparar en pantalla todavía: bivariado, proporcional, densidad de puntos, gráficos, sin clasificar, mapa de calor, diccionario y ráster.

## 0.44.0 — dibujo de capa de símbolos, filtro activo y variaciones por campo

- **Orden de dibujo** (pestaña *Dibujo de capa de símbolos*): lista de clases, la primera encima, con *Unir* o *Unir y fusionar*, y *Restablecer*.
  En el `.lyrx` es `symbolLayerDrawing` (`CIMSymbolLayerDrawing`) con los nombres de `CIMSymbolLayer.name`; las capas con el mismo nombre se
  dibujan juntas. **Medido en ArcGIS Pro 3.4** con vías cruzadas de tres clases: apagado, Unir, orden cambiado, todo fusionado y mixto. Los cinco
  `.lyrx` exportados se dibujan como en QGIS (1.6–1.8 % de píxeles distintos, en los bordes, igual que con la función apagada).
- Diferencia: *No unir* no existe en QGIS, que dibuja por capas de símbolo; al importar queda como *Unir* y se avisa. La pestaña *Avanzado*
  (grupos numerados a mano) no está.
- **Fallo corregido** (desde la 0.42.0): con Valores únicos, el orden de clases que pone el complemento hacía que QGIS ignorara los niveles de
  símbolo. Con un orden de entidades elegido a mano sigue pasando, y el panel lo dice.
- Capas guardadas antes con niveles: conservan lo que hacían (todas las clases fusionadas).
- **Filtro activo**: *Por escala* o un filtro por su nombre, como *Set active display filter*.
- **Variar por atributo**: sin casillas; se enciende al elegir un campo y se apaga al dejarlo vacío.

## 0.45.0 — paneles de los demás tipos

Rehechos contra capturas del panel de ArcGIS Pro 3.4 con una capa de prueba por tipo:

- **Proporcionales**: mismo orden (Campo, Normalización, Unidad, Los datos representan, Plantilla, tamaños, Apariencia), casilla *Tamaño máximo* y
  pestañas *Clases* e *Histograma* con la cuña de tamaños.
- **Sin clasificar**: barra vertical con la rampa junto al histograma; sus extremos se arrastran.
- **Bivariado**: esquema con cuadrícula de colores y pestañas *Histograma* de cada campo y *Leyenda*.
- **Densidad de puntos y gráficos**: lista de campos arriba, con *Campos*, *Símbolo* y *Etiqueta*; debajo, secciones plegables.
- **Mapa de calor**: *Método* Dinámico o Constante (Constante = densidad máxima escrita), calidad con deslizador de *Más rápida* a *Mejor*.
- **Ráster**: *Estadísticas / Máscara / Histograma* en Extender, *Clases / Máscara / Histograma* en Clasificar, *Valores / Máscara*, *Colores / Máscara*,
  *Sombreado / Máscara*. Cada página cabe en 360 px (antes sobresalían).
- **Diferencias que quedan**: tamaños en mm, no en puntos; en bivariado las pestañas se llaman *Histograma 1* y *2* para que quepan; el relieve con
  sombra no tiene esquema de color ni escalado; en sin clasificar no se editan las etiquetas superior e inferior; las etiquetas del mapa de calor
  solo se activan si QGIS lo muestra en la leyenda.
- **.lyrx de gráficos**: ArcGIS Pro lo dibujaba, pero su panel decía "Requested operation could not be completed" y no mostraba los campos. Se
  agregaron `fieldTotals`, `drawChartSymbolsAboveAllLayers`, colores de la leyenda de tamaños, `display3D` y `value` de cada parte (claves de
  cim-spec). Verificado en la 0.51.0: el panel ya lo abre. Sin comparar por lo mismo: el panel *Gráficos*. Tampoco se capturaron
  Mapa de color, RGB, Campo vectorial ni Diccionario.
- **Pruebas en GitHub**: desde la 0.43.0 a veces se quedaban sin memoria, porque los paneles cerrados no se borraban entre pruebas. Ahora se borran
  y el estilo de las pestañas ya no se recalcula en todos los controles.

## 0.46.0 — la galería de ArcGIS Pro 3.4, completa

El complemento lee `Resources/Styles/Styles.stylx` del ArcGIS Pro instalado en la computadora del usuario y guarda lo convertido solo en
su perfil de QGIS (`simbologia_avanzada/galeria_arcgis_pro.db`). Nada de Esri va en el repositorio ni en el complemento.

| De 16,309 elementos | Traídos | Dónde quedan |
|---|---|---|
| Puntos | 2,254 (con 27 flechas de norte) | Galería, grupos `ArcGIS Pro: …` |
| Líneas / polígonos | 178 / 198 de 203 | Galería |
| Esquemas de color | 1,002 | Menú de cada rampa. Los 292 en CMYK llevan `(CMYK)`: sin perfil de color pueden verse más vivos |
| Colores | 156, y 12,267 tintas Pantone por su equivalente Lab | Paletas del selector de color |
| Estilos de texto / colocación de etiquetas | 85 / 27 | Gestor de estilos de QGIS |

**No se convierte** (los edificios, los modelos y las flechas de norte, desde la 0.50.0 sí): 17 materiales de malla 3D, barras de escala, cuadrículas, leyendas, marcos de tabla, cotas y parches de leyenda: QGIS no tiene un estilo
equivalente. **Aproximado:** 593 modelos 3D se ven con su miniatura (igual que ArcGIS en un mapa 2D); 15 imágenes animadas quedan en un
cuadro fijo; 54 esquemas bivariados quedan como rampa con sus colores en fila; los globos de texto, como recuadro. Los estilos de
diccionario (militares, náuticos) no son de la galería: van con *Importar .stylx…*.

**Comparación:** 1,932 símbolos dibujados con arcpy y con QGIS 4.0.2 a 144 ppp, uno junto a otro. La silueta coincide (99 % de lo dibujado, con 1
píxel de tolerancia) en 1,521 de 1,556 puntos, 149 de 178 líneas y 167 de 198 polígonos. Los demás difieren en dónde empieza un patrón de guiones,
marcadores, tramas o puntos al azar, o son imágenes animadas. Aparte, revisados los colores a ojo en los más distintos: el degradado con tamaño en
puntos (1 símbolo) llega en QGIS hasta el último color, y el círculo blanco de *Circle (Large)* sale más chico, sin explicación.

Reglas medidas y corregidas:
- El trazo dentro de un marcador con `scaleSymbolsProportionally` se mide en unidades del marco; con ancho 0 no se dibuja. Si se sale del marco, no se recorta.
- Arcos: `c` = [fin, punto intermedio]; `a` = [fin, centro, menor, sentido horario, giro, semieje mayor, proporción].
- El desplazamiento de un marcador no gira con su `rotation`; `anchorPoint` relativo es una fracción del tamaño desde el centro.
- Marcadores en los extremos: el del inicio va girado 180° y `offsetAlongLine` los mete hacia la línea. Sin restricción, el patrón empieza
  `offsetAlongLine` antes de la línea. ArcGIS ajusta el intervalo para que quepan enteros; QGIS no, y se nota en líneas cortas.
- Degradado lineal: el primer color queda del lado del ángulo (0 = derecha, 90 = arriba). Circular y rectangular: del borde al centro. CIELAB se mezcla en Lab.
- Polígono ahusado: puntas rectas en los extremos de la línea.
- El efecto Desplazamiento en un relleno lo hace crecer o encoger. Los efectos del símbolo van antes que los de cada capa.
- Achurados y tramas se cuentan desde la vista, no desde cada polígono: siguen de uno a otro. Con el mosaico que usa QGIS por omisión la
  separación salía hasta 12 % menor; ahora es exacta.

## 0.46.1 — valores únicos de ráster con tabla de ArcGIS

- Con un `.vat.dbf` que solo trae *Value* y *Count*, QGIS 4 pinta todos los valores del mismo color y usa la cuenta como etiqueta; ArcGIS Pro
  da un color a cada uno. El panel ahora lo avisa y *Volver a leer los valores* lo arregla. No se cambia la capa sin que lo pidas.
- **Fallo corregido** (anterior a la 0.45.0): al cambiar el símbolo de un botón quedaba en Python una referencia al símbolo ya borrado. Si otro
  símbolo ocupaba esa memoria, las herramientas de cartografía a veces no encontraban conflictos o máscaras, o decían
  «QgsFillSymbol has no attribute width». Era intermitente y salió en las pruebas de GitHub.

## 0.49.0 — Propiedades del símbolo: Capas y Estructura

Hechas con las capturas de ArcGIS Pro 3.4 al lado (*Format Polygon Symbol > Properties*).

- **Capas**: una fila por capa (casilla, muestra de 58 px, lista de tipos, candado de color) y debajo sus secciones plegables, con el
  control pegado a la derecha. **Estructura**: *Efectos globales*, *Agregar capa de símbolo*, y por capa arrastrar, duplicar, quitar y efectos.
- Los efectos por capa son un generador de geometría con la lista de efectos en un comentario (`core/layer_edit.py`); los que llegan de un
  `.lyrx` se guardan igual y vuelven a salir al exportar. Desplazamiento y guiones son propiedades nativas de la línea.
- 0.49.1: la Galería abre en *ArcGIS Pro: todos* si ya se trajo; antes abría en los estilos de QGIS.
- **Corregido**: la clave de Escala en el CIM es `XScaleFactor`/`YScaleFactor` (se leía `xScaleFactor` y quedaba siempre 1.15). *Invertir* en
  un polígono daba geometría vacía.
- **Diferencias**: *Efectos globales* agrega el efecto a cada capa, no al símbolo. No está *Salida* (Output). ArcGIS Pro lista siempre los efectos
  de desplazamiento y guiones en los trazos; aquí solo cuando están en uso. *Opciones de QGIS* y *Editor de QGIS* no existen en ArcGIS Pro.
- **POR VERIFICAR** en ArcGIS Pro: secciones de los marcadores y de los rellenos degradado, rayado y de marcador (no hay captura), y el efecto en
  un trazo de polígono cuando parte de una línea (aquí se aplica al contorno).

## 0.48.0 — aspecto del panel

Chuy: "Todavía siento que los paneles no se parecen de todo". Se midieron colores, alturas y bordes en las capturas de ArcGIS Pro 3.4 (tema oscuro):

- Fondo `#333333`, página de pestaña `#3b3b3b`, campos `#1e1e1e` con borde `#7a7a7a`, encabezado de tabla `#434343`, filas `#242424` y `#474747`.
- Campos planos de unos 22 px con flecha fina, pestañas *Clases / Histograma* en caja unida a su página, muestra de símbolo pequeña sin botón,
  títulos más grandes, secciones con flecha fina, ⓘ con la explicación en vez de párrafos, barra de título con el nombre de la capa.
- Iconos dibujados para este complemento (`ui/iconos/`), con la misma idea que los de ArcGIS Pro; no son copias.
- Solo cambia el panel, no el resto de QGIS. Con un tema claro de QGIS se usa una variante clara, **aproximada**: no hay capturas del tema claro.
- Discreto y Relieve con sombra no muestran la banda si solo hay una. *Transparencia y tono* del ráster va plegado: ArcGIS Pro lo tiene en la cinta.
- **Siguen distintas**: *Propiedades > Capas* y *Estructura* usan los editores de QGIS; las tablas de campos no llevan el combo dentro de la fila;
  los textos son en español y su ArcGIS Pro está en inglés; los tamaños van en mm.

## 0.50.0 — flechas de norte, modelos y edificios 3D de la galería

**Flechas de norte (12):** topográficas (TLM, ICM, US Topo), rosa de los vientos y de aviación. ArcGIS las calcula para el centro del marco; aquí se
arman al aplicarlas para el centro del mapa y la fecha de hoy, y la Galería dice qué declinación usó. Declinación: WMM2025 (dominio público, vale
de fines de 2024 a 2030), igual a otra implementación en 5 lugares y 2 fechas. Convergencia: la de la proyección del mapa, o la de su zona UTM.
Comparado con 45 flechas exportadas a SVG por ArcGIS Pro en 4 lugares: 436 textos, diferencia mediana de 0.30 pt y máxima de 2.1 pt. ArcGIS separa
un poco las líneas casi encimadas; aquí no. Los meses van en español y lo demás en inglés, como en el estilo. No cambian solas al mover el mapa.

**Modelos 3D (593):** 469 pasan a la vista 3D; 124 llevan `isRestricted` en el CIM y no se copian: queda su imagen y se avisa. El modelo se saca del
`Styles.stylx` instalado al aplicarlo y se guarda en el perfil (`simbologia_avanzada/modelos`). Medido en QGIS 4.0.2:

- QGIS carga los `.glb` de ArcGIS pero no se ven: se convierten a `.obj` con sus imágenes.
- QGIS no recorta lo transparente de una imagen: las hojas se recortan en la geometría (borde algo dentado de cerca).
- Los colores del modelo ya están en sRGB (10 modelos lisos contra su miniatura); `tintColor` multiplica o reemplaza según `ESRI_externalColorMixMode`.
- Tamaño, ancho, fondo y ancla salen del CIM. No se aplica el giro propio de 2 modelos ni se animan los animados.

**Edificios (5):** sus reglas (`.rpk`) solo las ejecuta ArcGIS, así que se repiten las medidas de un polígono exportado con cada símbolo, con la nueva
extrusión *Edificio de la galería* (pisos con su propio aspecto): Stacked Blocks 20 + 20 m; Extruded Building Shape 20 m con ladrillo y teja;
International Building 5 + 10 m; Parcel Cage 5 × 10 m; Region Cage 5 × 500 m. **Diferencias**: International Building sortea en ArcGIS fachada y
techo por edificio y remata con un piso retranqueado, aquí todos llevan la misma fachada y techo liso; las jaulas son líneas de 3 píxeles; las
imágenes se alinean con el mapa y la altitud 0, no con cada esquina. El campo *Altura* es opcional y estira el edificio. En el mapa 2D va su huella.

**De QGIS 4.0.2:** una textura de exactamente 256 × 256 píxeles sale gris (el panel avisa), y las de los muros salen de cabeza (aquí se corrige en las de la galería).

## 0.51.0 — Gráficos y Propiedades del símbolo, con capturas del panel real

Capturado en ArcGIS Pro 3.4 el 24-dic-2026 con capas de prueba exportadas por el complemento. El `.lyrx` de *Gráficos*
**ya abre en el panel de ArcGIS Pro** (barras, circular y apilado); deja de estar por verificar.

| ArcGIS Pro | Aquí |
|---|---|
| Gráficos: pestañas Simbología principal, Filtros y Opciones avanzadas | Igual; también Densidad de puntos, Proporcionales (esta con *Variar*) y Mapa de calor |
| Tabla Campos, Símbolo, Etiqueta con el campo en la fila y una última fila vacía | Igual; quitar, subir, bajar y expresión en *Más* |
| Fondo; Apariencia; Líneas directrices; Opciones de visualización, según el tipo de gráfico | Igual; el umbral de división y los valores no válidos pasan a *Opciones avanzadas* |
| Marcador de forma en polígono: Apariencia, Posición, Rotación, Distancia de desplazamiento, Ubicación de marcador | Igual, en un solo panel (antes el marcador se abría aparte) |
| Relleno tramado: símbolo, color, ancho de línea; Patrón: ángulo, separación, desplazamiento | Igual |
| Relleno en gradiente: colores; Patrón: dirección, ángulo, tipo, intervalo, extensión, tamaño | Colores, dirección y ángulo. *Zona de influencia* es el tipo «Gradiente desde el borde». El gradiente en franjas no existe en QGIS |
| Símbolo de punto: color, contorno, ancho, tamaño, ángulo | Igual |

**Sin equivalente en QGIS, no se muestran:** Salida → Sobreimpreso (es para imprenta), líneas directrices de los gráficos, gráficos
en 3D, *Respetar marco*, *Escalar proporcionalmente*, símbolo de relleno de la forma, símbolo de los ejes.
**Falta:** *Dibujar símbolos de gráfico sobre todas las capas* (lo demás de esta lista, en la 0.52.0). El tamaño por escala sigue en el menú ≡, no dentro del símbolo. Sin capturar: las opciones de visualización de las barras.
Los nombres en español salen de los textos de ArcGIS Pro 3.4, salvo los topes («Botón» es una mala traducción de *Butt*; aquí «Recto») y dos
nombres de barras acortados para que quepan.
En QGIS 4 cambiar la ubicación de un marcador en línea cerraba el programa (API retirada); se usa `Qgis.MarkerLinePlacement`.
- 0.51.1: la forma del marcador elíptico sale de su propia lista (`QgsEllipseSymbolLayer`); antes ponía otra y en QGIS 4 daba error.

## 0.52.0 — halo, normalización y leyenda de tamaño de los gráficos

| ArcGIS Pro | Aquí |
|---|---|
| Símbolo de punto → Halo: símbolo, color, color y ancho del contorno, tamaño (1 pt); apagado sin símbolo | Igual, con el halo propio de QGIS (3.40 o posterior; antes, la sección dice qué falta y el `.lyrx` avisa) |
| Gráficos de barras y apilados → Normalización, sobre Fondo; el circular no la tiene | Igual: divide cada campo por el elegido; donde el divisor es 0 no hay barra |
| Mostrar leyenda, color de contorno y de línea directriz; marcada en barras, sin marcar en el circular; no sale con tamaño fijo | Igual |

Claves: `haloSize`, `haloSymbol`; `showSizeLegend`, `sizeLegendHeading`, `sizeLegendOutlineColor`, `sizeLegendLeaderlineColor`.
`CIMChartRenderer` **no tiene** claves de normalización en la especificación: se exporta como expresión
`IIf($feature.n == 0, null, $feature.x / $feature.n)`, y al importar, si todos los campos se dividen por el mismo, vuelve a *Normalización*.
**POR VERIFICAR** en ArcGIS Pro: cómo guarda su panel la normalización, qué valores pone en la leyenda de tamaño (aquí, hasta tres
redondos: el mayor, su mitad y su quinta parte) y si el dibujo del halo coincide.
Probado en QGIS 3.34, 3.40 y 4.4. En Qt 6.11 los marcadores poligonales se exportaban como imagen; corregido.

## 0.53.0 — cuatro idiomas

El panel, las herramientas de cartografía, el 3D, la animación y los mensajes salen en español, inglés, portugués (de Brasil) o francés,
según el idioma de QGIS; con cualquier otro, en inglés. El español sigue siendo el de ArcGIS Pro 3.4. Los otros tres **no** se han comparado
con los textos de ArcGIS Pro en esos idiomas ni los ha revisado un hablante nativo.

- Con la interfaz en otro idioma, lo que se guarda en el proyecto no cambia, salvo los nombres y etiquetas que se crean (leyendas, capas nuevas).
- El valor de los nulos sigue siendo `<Nulo>` en los cuatro idiomas: va dentro de las expresiones guardadas.
- Probado en QGIS 3.34 y 4.4: todas las pruebas en español; en los otros idiomas, todos los tipos y herramientas abren y caben en 360 px.
