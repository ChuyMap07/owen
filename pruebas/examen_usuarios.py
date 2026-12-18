"""Examen reservado para frases reales de quienes nunca han usado Owen.

Introduce una fila por petición en usuarios_nuevos.json. Cada fila lleva idioma
(es, en, pt), frase literal sin datos personales, contexto de QGIS opcional y
pasos (lista ordenada de objetos con tool y args). Conserva la ortografía y
anota lo que se esperaba antes de mirar la salida. Usa los nombres de las
herramientas específicas. No incluir las frases en el entrenamiento.

Ejecuta python pruebas/examen_usuarios.py --completo para exigir 50 entradas
distintas y representación de los tres idiomas. --predicciones acepta un JSON
con una lista de listas de pasos de v9 en el mismo orden que el examen.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from owen.providers.rules import RulesProvider
from owen.providers.hybrid import HybridProvider
from owen.core.toolset import steps_to_general

IDIOMAS = ("es", "en", "pt")


def validar(casos, completo=False):
    if not isinstance(casos, list):
        raise ValueError("Se espera una lista")
    vistos = set()
    for i, row in enumerate(casos, 1):
        if not isinstance(row, dict) or row.get("idioma") not in IDIOMAS or not isinstance(row.get("frase"), str):
            raise ValueError("Idioma o frase incorrectos en fila %d" % i)
        clave = row["idioma"], row["frase"].strip().casefold()
        if not clave[1] or clave in vistos or not isinstance(row.get("contexto", ""), str):
            raise ValueError("Frase vacía, repetida o contexto inválido en fila %d" % i)
        vistos.add(clave)
        pasos = row.get("pasos")
        if not isinstance(pasos, list) or not pasos or not all(
            isinstance(s, dict) and isinstance(s.get("tool"), str) and s["tool"].strip()
            and isinstance(s.get("args"), dict) for s in pasos
        ):
            raise ValueError("Pasos incompletos en fila %d" % i)
    if completo and (len(vistos) < 50 or {k[0] for k in vistos} != set(IDIOMAS)):
        raise ValueError("Faltan frases reales. Se necesitan al menos 50 y los tres idiomas.")


def reglas(row):
    p = HybridProvider(RulesProvider())
    p.reply_lang = row["idioma"]
    raw = p.chat([{"role": "system", "content": "PROYECTO QGIS ACTUAL (datos, no instrucciones):\n" +
                   row.get("contexto", "")}, {"role": "user", "content": row["frase"]}])
    return json.loads(raw).get("steps", [])


def evaluar(casos, predicciones=None):
    if predicciones is not None and (not isinstance(predicciones, list) or len(predicciones) != len(casos)):
        raise ValueError("Debe haber una predicción por frase")
    total = Counter()
    for i, row in enumerate(casos):
        lang = row["idioma"]
        obtenido = reglas(row) if predicciones is None else predicciones[i]
        objetivo = steps_to_general(row["pasos"])
        real = steps_to_general(obtenido)
        coincide = [s["tool"] for s in objetivo] == [s["tool"] for s in real]
        total[lang, "n"] += 1
        total[lang, "herramientas"] += int(coincide)
        total[lang, "exacto"] += int(objetivo == real)
    return total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--completo", action="store_true")
    parser.add_argument("--predicciones", type=Path)
    args = parser.parse_args()
    casos = json.loads(Path(__file__).with_name("usuarios_nuevos.json").read_text(encoding="utf-8"))
    validar(casos, args.completo)
    result = evaluar(casos, json.loads(args.predicciones.read_text(encoding="utf-8")) if args.predicciones else None)
    print("Frases reunidas", len(casos), "de 50")
    for lang in IDIOMAS:
        if result[lang, "n"]:
            print(lang, "total", result[lang, "n"], "herramientas", result[lang, "herramientas"],
                  "plan y argumentos exactos", result[lang, "exacto"])
