# Owen 🦉: plan a largo plazo

**Objetivo:** que Owen sea un asistente fiable para el trabajo cartográfico y de análisis espacial en QGIS, que
funcione en equipos modestos y que se pueda compartir.

**Estrategia (decidida en noviembre de 2026):**

- **Las herramientas son los cimientos y el entrenamiento es el acabado.** El trabajo continuo va en herramientas,
  reglas y planificador, porque mejoran Owen al instante y para cualquier modelo.
- **Modelo estable por versión mayor.** Se entrena «Owen N» unas pocas veces al año con todo lo acumulado
  (la receta es acumulativa) y queda fijo entre versiones.
- **Cada capacidad nueva se entrega con:**
  1. la herramienta;
  2. una prueba contra QGIS real;
  3. reglas o planificador;
  4. una plantilla de entrenamiento;
  5. casos de autoexamen.

---

## Fase A · Estabilizar y preparar para compartir (0–1 mes)

| Tarea | Por qué |
|---|---|
| Entrenar **Owen 1.7B v2** y compararlo con v1 en el autoexamen (89%) | Primer modelo estable con todo lo actual |
| Repositorio **público** `copiloto-modelos` con el `.gguf`, y catálogo apuntando a él | Que otras personas puedan descargar el modelo |
| ✅ **Processing en segundo plano** (QgsTask) con progreso y botón «Detener» (v1.4.0) | Antes QGIS se congelaba durante pendientes o flujos largos |
| ✅ Progreso paso a paso en planes largos («Paso 3/10: …») (v1.4.0) | Que el usuario vea en qué va el flujo |
| ✅ Licencia (GPL-2.0+) y aviso de privacidad (v1.4.0). Requisitos del repositorio oficial: los revisa `scripts/package.py`; faltan un correo real y que el repositorio del código sea público | Necesarios para publicar |
| Primera presentación de clase → ejercicios → reglas y lecciones | Validar el proceso con material real |

**Listo cuando:** v2 supera a v1 en el autoexamen, el flujo de cuenca no congela QGIS y el modelo se descarga
con «Instalar».

## Fase B · Cartografía completa (1–3 meses), pensada para clases de cartografía

**Layouts y diseño**

| Herramienta | Qué hace |
|---|---|
| `add_graticule` | Retícula geográfica (paralelos y meridianos) con etiquetas en grados |
| `add_locator_map` | Mapa de ubicación (recuadro) con rectángulo de la zona de estudio |
| `set_layout_map_crs` | Cambiar la proyección del mapa del layout (Lambert, UTM, igual área…) |
| `apply_layout_template` | Plantillas: carta institucional, póster, A3 técnico; logo y créditos |
| `add_layout_credits` | Fuente, autor, fecha y SRC al pie del mapa |
| `atlas_layout` | Un mapa por entidad (por ejemplo, uno por municipio) y exportación por lotes |
| `set_legend_style` | Leyenda editable: títulos, orden, columnas, filtrar por contenido del mapa |

**Simbología cartográfica**

| Herramienta | Qué hace |
|---|---|
| `set_proportional_symbols` | Símbolos proporcionales (círculos por población…) |
| `set_graduated_manual` | Clases manuales y redondeadas, paletas ColorBrewer, comprobación de daltonismo |
| `set_dot_density` / `set_heatmap_renderer` | Mapas de puntos y de calor |
| `set_rule_labels` | Etiquetas por reglas (solo capitales, tamaño según población) |
| `save_style` / `load_style` | Guardar y cargar estilos `.qml` y paletas de la institución |

**Base de conocimiento local («Owen explica»)**

- Resúmenes de tus presentaciones, más conceptos clave: proyecciones, métodos de clasificación, variables visuales,
  generalización y escala.
- Búsqueda local (sin Internet) para responder «¿qué proyección conserva áreas?» o «¿cuándo uso cuantiles?», y
  para **sugerir** buenas prácticas al hacer un mapa.

**Listo cuando:** Owen resuelve el 80% de los ejercicios de una presentación de clase y el modelo **v3** se entrena
con ellos.

## Fase C · Análisis espacial y datos (3–6 meses)

| Área | Herramientas |
|---|---|
| **Tablas** | Calculadora de campos (con confirmación), unir tablas por atributo, cargar CSV/Excel con coordenadas, resumir por categoría |
| **Ráster** | Estadísticas zonales, calculadora ráster, reclasificar, NDVI e índices espectrales, mosaico y reproyección |
| **Hidrología** | Delimitar cuencas desde el DEM (relleno de sumideros, dirección y acumulación de flujo con GRASS/SAGA si están), red de drenaje, perfiles longitudinales |
| **Redes** | Ruta más corta y áreas de servicio sobre la red vial |
| **Estadística espacial** | Agrupamientos (DBSCAN, k-means), vecino más cercano, interpolación IDW |
| **Calidad de datos** | Validación topológica, geometrías inválidas y duplicados con reporte |
| **Edición controlada** | Crear o editar entidades y atributos, siempre con vista previa y deshacer |

**Planificador:** más recetas además de la de cuenca, por ejemplo análisis de idoneidad, mapa de ubicación de un
proyecto, inventario de datos y comparación de periodos.

**Listo cuando:** existen 5 recetas de flujo probadas contra QGIS y el modelo **v4** está entrenado.

## Fase D · Un agente más capaz (6–12 meses)

| Capacidad | Descripción |
|---|---|
| **Recetas del usuario** | «Guarda este flujo como receta» y repetirlo con otras capas |
| **Verificación y autocorrección** | Comprobar cada resultado (¿tiene entidades?, ¿SRC correcto?, ¿valores razonables?) y corregir antes de seguir |
| **Memoria por proyecto** | Recordar alias de capas y preferencias de estilo de cada proyecto |
| **Revisión visual** | Con un modelo pequeño multimodal: mirar el mapa exportado y sugerir mejoras de diseño |
| **MCP opcional** | Exponer las herramientas de Owen a clientes externos (Claude, otros agentes) |
| **Modelos para equipos potentes** | Owen 4B/8B en el catálogo, entrenados con la misma receta |

## Siempre activo: ciclo de mejora

```
uso real ─► 👎 / autoexamen / ejercicios de clase ─► reglas y herramientas (inmediato)
                                              └──► lecciones ─► Owen N+1 (por versión mayor)
```

- **Autoexamen:** pasar de 36 a unos 100 casos, incluidos ejercicios reales de clase, siempre fijos por versión
  para poder comparar.
- **Destilación:** usar un modelo grande en Colab como «maestro» para generar más ejemplos variados, filtrados por el
  evaluador.
- **Comunidad**, cuando se comparta: exportación voluntaria de fallos, guía para contribuir y plantillas de reporte.

## Métricas a vigilar

| Métrica | Hoy | Meta Fase B | Meta Fase D |
|---|---|---|---|
| Autoexamen (respuestas correctas) | ≈ 89% (v1) | ≥ 95% | ≥ 97% con 100 casos |
| Peticiones resueltas sin modelo (reglas y planificador) | — (medir) | ≥ 50% | ≥ 60% |
| Fallos reportados por cada 100 peticiones | — (medir) | < 10 | < 5 |
| Ejercicios de clase resueltos | — | ≥ 80% | ≥ 95% |
| Herramientas probadas contra QGIS | 68 | ~90 | ~130 |
