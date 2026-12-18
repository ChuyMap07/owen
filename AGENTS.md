# Instrucciones para agentes de IA (Codex, Cursor, Copilot, Aider…)

**Antes de hacer nada, lee completo [`CLAUDE.md`](CLAUDE.md).** Es la única fuente de contexto de este proyecto
(qué es Owen, su estado, decisiones tomadas, reglas y cómo probar). El nombre es histórico: aplica a cualquier IA,
no sólo a Claude. Este archivo sólo apunta ahí para que no haya dos versiones que se desincronicen.

Resumen mínimo, por si tu herramienta no sigue enlaces (lo que diga `CLAUDE.md` manda):

1. El proyecto se trabaja en **español**. Mensajes de commit, comentarios y textos para el usuario, en español.
2. Una tarea = un Issue de GitHub = una rama = un PR contra `main`. Lee [`CONTRIBUTING.md`](CONTRIBUTING.md).
3. Antes de abrir el PR corre `python3 scripts/correr_pruebas.py` (30 baterías, segundos, sin QGIS ni Internet).
   Ninguna debe empeorar. Si agregas una regla, ponla en su nivel de `owen/providers/priority.py` y corre
   `pruebas/prioridades_ml.py`.
4. No subas la versión de `owen/metadata.txt` ni generes ZIP; no toques el repositorio `owen-modelos` ni publiques
   modelos: eso lo hace el dueño (Chuy) al unir.
5. No metas datos fijos dentro del complemento: Owen baja los datos de la fuente oficial cuando se los piden.
6. Nunca copies marcas, logos ni mascotas de otros (por ejemplo, AI Agent de TerraLab). Nunca subas claves ni
   contraseñas (la clave del Apps Script de informes es secreta).
7. Al terminar, agrega una línea al final de la sección «Estado» de `CLAUDE.md` en el mismo PR.
