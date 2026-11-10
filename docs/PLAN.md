# Plan maestro — estado de implementación

Este documento resume el plan maestro del proyecto (redactado el 8 de noviembre de 2026) y registra qué se ha
construido en cada fase.

## Objetivo

Crear un complemento de QGIS con chat integrado que entienda peticiones GIS en español y las ejecute de forma
local con herramientas tipadas, sin claves de API ni créditos. Debe pedir confirmación antes de los cambios
relevantes, preguntar cuando haya ambigüedad y ser honesto sobre sus límites.

**Principios:** local por defecto · herramientas explícitas (nunca Python arbitrario) · contexto mínimo ·
confirmación proporcional · reversibilidad · honestidad ante la incertidumbre · modularidad · ninguna dependencia obligatoria de la nube.

## Decisiones provisionales tomadas en v0.1

Son valores por defecto explícitos que se pueden cambiar. Se tomaron porque las decisiones pendientes (§10 del plan) siguen abiertas.

| Tema | Decisión provisional | Motivo |
|---|---|---|
| Runtime | **Ollama** a través de su API HTTP en localhost | Instalación sencilla en Windows, descarga de modelos reanudable y *structured outputs*. Se llama con la biblioteca estándar, así que no se toca el Python de QGIS |
| Instalación del runtime | El usuario instala Ollama. El complemento lo detecta y abre la página de descarga | Instalar el runtime automáticamente es complejo (instalador, permisos, servicio). Queda como tarea de la fase 3 |
| Descarga del modelo | Automática desde el complemento (`/api/pull`), con progreso, cancelación, reanudación y eliminación | Requisito central del plan |
| Modelos | Ligero `qwen3:4b` · Equilibrado `qwen3:8b` · Personalizado (cualquiera) | Licencia Apache 2.0, buen español y buen uso de JSON. **Falta medirlos en el equipo real** (fase 0/1) |
| Protocolo | JSON `tools` / `ask` / `answer`, validado y con reintentos | Menos opciones de salida hacen más fiable a un modelo pequeño |
| Confirmación | `read` y `view` se ejecutan solos. `edit` (estilo, filtro, Processing) siempre se confirma | Decisión pendiente n.º 8; se eligió la opción conservadora |
| Processing | Lista blanca de 8 algoritmos con salida `TEMPORARY_OUTPUT` | Nunca se sobrescriben fuentes de datos |
| Versión de QGIS | Mínima 3.28 LTS. El código usa `qgis.PyQt` y enums compatibles con Qt5 y Qt6 | Hay que validarlo en QGIS 4 |
| Telemetría | Ninguna | Principio 10 |

## Fases

| Fase | Estado |
|---|---|
| 0. Descubrimiento (hardware, versiones, corpus de 20–50 órdenes) | ⏳ **Pendiente.** Hace falta información del usuario |
| 1. Prueba técnica fuera de QGIS | 🟡 Esquema JSON y agente probados con un proveedor simulado (`tests/`). Falta medir los modelos reales (latencia, memoria, % de JSON válido) |
| 2. Esqueleto del complemento | ✅ Panel, proveedor simulado, `ModelProvider` intercambiable y contexto acotado del proyecto |
| 3. Runtime/modelo y primer uso | 🟡 Detección de Ollama, descarga con progreso y cancelación, eliminación y aviso de espacio libre. Falta: instalar Ollama automáticamente, verificar la licencia y probar el funcionamiento sin conexión |
| 4. Herramientas de solo lectura | ✅ `list_layers`, `inspect_layer`, `sample_distinct_values` y `find_features` (normalización y coincidencia aproximada) |
| 5. Acciones de bajo riesgo + vista previa | ✅ Zoom, selección, colorear (renderizador por reglas que conserva el estilo), filtros, visibilidad, plan con confirmación y deshacer |
| 6. Geoprocesamiento inicial | 🟡 `run_processing` con lista blanca y validación de parámetros. Pendiente: avisos de unidades del SRC más completos y ejecución en segundo plano |
| 7. Pruebas con usuarios | ⏳ |
| 8. Distribución | 🟡 Script de empaquetado (`scripts/package.py`). Falta: licencia, repositorio de complementos y CI |

## Próximos pasos sugeridos

1. Probar en QGIS real con un proyecto de países o estados (por ejemplo, Natural Earth) en modo simulado y luego con `qwen3:4b`.
2. Crear `tests/prompts_es.jsonl` con 20–50 órdenes reales y un *runner* que mida el % de planes correctos por modelo.
3. Instalar Ollama automáticamente en Windows (descarga del instalador con verificación de hash), siempre con consentimiento del usuario.
4. Ejecutar Processing en segundo plano (`QgsProcessingAlgRunnerTask`) con opción de cancelar.
5. Añadir alias configurables (por ejemplo, «CDMX» = «Ciudad de México») y simbología graduada o categorizada.
6. Añadir diseño de mapa y exportación (`create_layout` y `export_layout`).

## Decisiones pendientes (del plan, §10)

Equipo objetivo (RAM, GPU) · versión de QGIS usada · solo Windows o más sistemas · las cinco primeras tareas prioritarias ·
formatos habituales · origen de las descargas · tamaño máximo aceptable · confirmar o no los cambios de estilo ·
uso personal o publicación · licencia · integración MCP.
