#!/usr/bin/env bash
# Pruebas dentro de QGIS completo (iface real) en una pantalla virtual. Necesita qgis y xvfb.
# Uso: pruebas/qgis_ventana/correr.sh [nombres…]     Sale con 1 si algo falla.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
TMP="$(mktemp -d)"
status=0
[ $# -gt 0 ] || set -- general compat edge ui tables owen un_owen escena alturas botones simbologia
una() {
  local t="$1" PLUG
  PLUG="$TMP/$t/profiles/default/python/plugins"
  mkdir -p "$PLUG" "$TMP/$t/work"
  ln -s "$HERE/../../owen" "$PLUG/owen"
  HOME="$TMP/$t" PYTHONPATH="$HERE:${PYTHONPATH:-}" OWEN_OUT="$TMP/$t.txt" OWEN_WORK="$TMP/$t/work" timeout 400 \
    xvfb-run -a -s "-screen 0 1600x1000x24" qgis --lang es --profiles-path "$TMP/$t" --nologo --noversioncheck \
    --code "$HERE/$t.py" > "$TMP/$t.log" 2>&1
  [ -f "$TMP/$t.txt" ] || echo "FAIL no hubo resultado" > "$TMP/$t.txt"
}
for t in "$@"; do una "$t" & done      # cada una en su propio QGIS, a la vez
wait
for t in "$@"; do
  echo "== $t"
  cat "$TMP/$t.txt"
  grep -q "^FAIL\|^EXC\|^PYTHON" "$TMP/$t.txt" && status=1
done
echo "registros en $TMP"
exit $status
