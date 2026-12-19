"""Comprueba el evaluador con una frase de la batería anterior, fuera del examen."""
from examen_usuarios import evaluar, validar

s = {"tool": "download_inegi_charts", "args": {"codes": ["F14B24"]}}
row = {"idioma": "es", "frase": "descarga la carta F14B24", "pasos": [s]}
validar([row])
assert evaluar([row])["es", "exacto"] == 1
assert evaluar([row], [[s]])["es", "exacto"] == 1
assert evaluar([row], [[dict(s, args={"codes": ["G14D83"]})]])["es", "exacto"] == 0
assert evaluar([row], [[]])["es", "herramientas"] == 0
for rows in ([row, row], [dict(row, idioma="xx")], [dict(row, pasos=[])], [dict(row, frase="")], []):
    try:
        validar(rows, completo=not rows)
    except ValueError:
        continue
    raise AssertionError(rows)
print("9 / 9")
