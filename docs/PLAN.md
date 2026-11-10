# Plan maestro — estado de implementación

Este documento resume el plan maestro del proyecto (redactado el 8 de noviembre de 2026) y registra qué se ha
construido en cada fase.

## Objetivo

Crear un complemento de QGIS con chat integrado que entienda peticiones GIS en español y las ejecute de forma
local con herramientas tipadas, sin claves de API ni créditos. Debe pedir confirmación antes de los cambios
relevantes, preguntar cuando haya ambigüedad y ser honesto sobre sus límites.

**Principios:** local por defecto · herramientas explícitas (nunca Python arbitrario) · contexto mínimo ·
confirmación proporcional · reversibilidad · honestidad ante la incertidumbre · modularidad · ninguna dependencia obligatoria de la nube.

## Decisiones tomadas

Valores actuales; se pueden revisar. Desde la v0.2 se conocen dos datos del usuario: su equipo tiene **8 GB de RAM** y
quiere que todo se instale desde el complemento, sin APIs ni programas externos.

| Tema | Decisión | Motivo |
|---|---|---|
| Runtime | **llama.cpp (`llama-server`) integrado.** Se descarga solo, en una versión fija (catálogo), se verifica con SHA-256 y se ejecuta en 127.0.0.1 | No hay que instalar nada aparte. Licencia MIT. Salida con esquema JSON por gramática |
| Ollama | Queda como opción avanzada | Para quien ya lo tenga instalado |
| Modelo por defecto | **Qwen3 1.7B Q4_K_M (1.1 GB)**, recomendado según la RAM. Alternativas: 0.6B (0.64 GB) y 4B (2.5 GB) | Cabe en 8 GB con QGIS abierto. Licencia Apache-2.0 |
| Peso mínimo | **Motor de reglas** (0 MB) para las órdenes comunes. El modelo solo se usa cuando las reglas no bastan | Útil incluso sin descargar nada |
| Mejora continua | Memoria local de ejemplos + catálogo de modelos actualizable + plan de *fine-tuning* QGIS ([MODELO.md](MODELO.md)) | Petición del usuario |
| Interfaz | **Pestaña vertical «Copiloto» en el borde derecho** que abre y cierra el panel | Petición del usuario |
| Protocolo | JSON `tools` / `ask` / `answer`, validado y con reintentos | Fiabilidad con modelos pequeños |
| Confirmación | `read` y `view` se ejecutan solos; `edit` siempre se confirma | Opción conservadora |
| Processing | Lista blanca con salida `TEMPORARY_OUTPUT` | Nunca se sobrescriben fuentes |
| QGIS | Mínimo 3.28. Enums compatibles con Qt5 y Qt6 | Falta validarlo en QGIS 4 |
| Telemetría | Ninguna | Principio 10 |

## Fases

| Fase | Estado |
|---|---|
| 0. Descubrimiento (hardware, versiones, corpus de 20–50 órdenes) | ⏳ **Pendiente.** Hace falta información del usuario |
| 1. Prueba técnica fuera de QGIS | 🟡 Esquema JSON y agente probados con un proveedor simulado (`tests/`). Falta medir los modelos reales (latencia, memoria, % de JSON válido) |
| 2. Esqueleto del complemento | ✅ Panel, proveedor simulado, `ModelProvider` intercambiable y contexto acotado del proyecto |
| 3. Runtime/modelo y primer uso | ✅ Instalación con un clic de motor y modelo: progreso, cancelación, reanudación, SHA-256, aviso de espacio, recomendación según la RAM y paquete sin conexión. Falta probarlo en Windows real |
| 4. Herramientas de solo lectura | ✅ `list_layers`, `inspect_layer`, `sample_distinct_values` y `find_features` (normalización y coincidencia aproximada) |
| 5. Acciones de bajo riesgo + vista previa | ✅ Zoom, selección, colorear (renderizador por reglas que conserva el estilo), filtros, visibilidad, plan con confirmación y deshacer |
| 6. Geoprocesamiento inicial | 🟡 `run_processing` con lista blanca y validación de parámetros. Pendiente: avisos de unidades del SRC más completos y ejecución en segundo plano |
| 7. Pruebas con usuarios | ⏳ |
| 8. Distribución | 🟡 Script de empaquetado (`scripts/package.py`). Falta: licencia, repositorio de complementos y CI |

## Próximos pasos sugeridos

1. Probar en QGIS real (Windows, 8 GB) con un proyecto de países o estados: primero en modo reglas y después con Qwen3 1.7B. Medir la RAM y la latencia.
2. Crear `tests/prompts_es.jsonl` con 20–50 órdenes reales y un *runner* que mida el % de planes correctos por modelo.
3. Generar el conjunto de datos sintético y afinar un modelo especializado en QGIS (ver MODELO.md).
4. Ejecutar Processing en segundo plano (`QgsProcessingAlgRunnerTask`) con opción de cancelar.
5. Añadir alias configurables (por ejemplo, «CDMX» = «Ciudad de México») y simbología graduada o categorizada.
6. Añadir diseño de mapa y exportación (`create_layout` y `export_layout`).

## Decisiones pendientes (del plan, §10)

Equipo objetivo (RAM, GPU) · versión de QGIS usada · solo Windows o más sistemas · las cinco primeras tareas prioritarias ·
formatos habituales · origen de las descargas · tamaño máximo aceptable · confirmar o no los cambios de estilo ·
uso personal o publicación · licencia · integración MCP.
