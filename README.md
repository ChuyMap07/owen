# Copiloto — asistente de IA local y gratuito para QGIS

Copiloto es un complemento de QGIS que añade un **panel de chat**. En él puedes pedir tareas GIS en
lenguaje natural («pinta México de verde», «acércate a Jalisco», «¿qué capas hay?») y el asistente las
ejecuta con **herramientas controladas de PyQGIS**.

- **Gratis y local:** usa un modelo de lenguaje que corre en tu computadora mediante [Ollama](https://ollama.com).
  No necesita claves de API ni créditos. Sólo la primera descarga requiere Internet.
- **Privado:** los datos del proyecto no salen del equipo.
- **Tú decides:** las acciones que modifican el proyecto se muestran como un plan y se ejecutan sólo si las confirmas.
  También puedes deshacerlas pidiendo «deshaz».

> Estado: **prototipo 0.1 (experimental)**. Consulta [docs/PLAN.md](docs/PLAN.md) para ver la hoja de ruta.

## Instalación

1. Genera el ZIP con `python scripts/package.py`. El archivo se crea en `dist/copiloto-0.1.0.zip`.
2. En QGIS, ve a *Complementos → Administrar e instalar complementos → Instalar a partir de ZIP* y elige ese archivo.
3. Instala Ollama (gratis) desde <https://ollama.com/download> y ábrelo.
4. Pulsa el icono de Copiloto. La primera vez se abre la ventana **Modelo local**:
   - Elige un perfil: **Ligero** (`qwen3:4b`, unos 2.6 GB) o **Equilibrado** (`qwen3:8b`, unos 5.2 GB).
   - Pulsa **Descargar modelo**. Verás el progreso, y si la descarga se corta se reanuda.
   - Pulsa **Guardar**.

¿Quieres probarlo sin descargar nada? Elige el modo **Simulado**. Solo entiende órdenes básicas, pero
recorre el ciclo completo: buscar, mostrar el plan, confirmar, ejecutar y deshacer.

## Qué sabe hacer (v0.1)

| Herramienta | Qué hace | ¿Pide confirmación? |
|---|---|---|
| `list_layers`, `inspect_layer` | Muestra capas, campos, tipos, SRC, extensión y conteos | No (solo lectura) |
| `find_features` | Busca un texto en los campos de texto de todas las capas, sin importar acentos ni mayúsculas y tolerando errores leves (México/Mexico/Méjico) | No |
| `sample_distinct_values` | Muestra los valores distintos de un campo, con un límite | No |
| `zoom_to_features`, `select_features`, `set_layer_visibility` | Cambia la vista o la selección | No |
| `color_features` | Pinta las entidades que cumplen un filtro y conserva el estilo del resto | **Sí** |
| `set_layer_color` | Cambia el color de toda una capa | **Sí** |
| `set_layer_filter`, `clear_layer_filter` | Aplica o quita un filtro de capa sin borrar datos | **Sí** |
| `run_processing` | Ejecuta algoritmos permitidos (buffer, centroides, disolver, reproyectar, reparar, recortar, intersección, extraer por expresión). El resultado es siempre una capa temporal nueva | **Sí** |
| `undo_last_change` | Deshace el último cambio de estilo o filtro, o la última capa creada | **Sí** |

El modelo **no puede ejecutar código Python arbitrario**: solo puede llamar a estas herramientas. Antes de
ejecutar cualquiera, se comprueban sus parámetros, las capas, los campos y las expresiones.

## Cómo funciona

```
Usuario ─► ChatDock ─► Agent (protocolo JSON) ─► Proveedor (Ollama / Simulado) [en un hilo aparte]
                ▲                 │
                │      lectura/vista: se ejecuta sola · edición: plan + confirmación
                └── resultados ◄── ToolRegistry (valida) ─► QgisTools (PyQGIS, hilo principal)
```

El modelo siempre responde con un único objeto JSON (`copiloto/core/schema.py`):

```json
{"action": "tools", "message": "Busco México", "steps": [{"tool": "find_features", "args": {"text": "México"}}]}
{"action": "ask",    "message": "Hay «Mexico» en paises.NAME y «New Mexico» en estados.NAME, ¿cuál?"}
{"action": "answer", "message": "Pinté 1 entidad de 'paises' de verde."}
```

Con Ollama se usa *structured output* (`format` con esquema JSON), así que incluso los modelos pequeños
devuelven siempre JSON válido. Si una respuesta llega mal formada, se reintenta.

| Carpeta | Contenido |
|---|---|
| `copiloto/core/` | Agente, protocolo, prompts y utilidades de texto. Lógica pura que se prueba sin QGIS |
| `copiloto/providers/` | `ollama.py` (HTTP con la biblioteca estándar, sin dependencias extra) y `mock.py` |
| `copiloto/tools/` | `registry.py` (esquemas y validación) y `qgis_tools.py` (implementaciones en PyQGIS) |
| `copiloto/ui/` | Panel de chat, ventana de primer uso e hilos de trabajo |

## Desarrollo

```bash
python -m unittest discover -s tests -v   # pruebas del núcleo; no requieren QGIS
python scripts/package.py                 # genera el ZIP instalable
```

Para desarrollar dentro de QGIS, enlaza la carpeta `copiloto/` en el directorio de complementos de tu perfil
(por ejemplo, `%APPDATA%\QGIS\QGIS3\profiles\default\python\plugins\copiloto` en Windows) y usa *Plugin Reloader*.

Los registros aparecen en *Ver → Paneles → Registro de mensajes*, en la pestaña **Copiloto**.

## Licencia

Pendiente de decidir. Se sugiere GPL-2.0-or-later, como la mayoría de los complementos de QGIS.
