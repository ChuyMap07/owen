"""Traducciones de la 2.80.4: seguir la conversación con cartas (es|en|pt|fr)."""
import json
import os

T = [row.split("|") for row in """¿Qué carta geológica descargo? Dime su clave, p. ej. G14-C67, o el nombre, p. ej. «Pachuca». Para verlas en el mapa, pide «muestra el índice de geología».|Which geological chart should I download? Tell me its code, e.g. G14-C67, or its name, e.g. “Pachuca”. To see them on the map, ask “show the geology index”.|Que carta geológica eu baixo? Diga o código, p. ex. G14-C67, ou o nome, p. ex. «Pachuca». Para vê-las no mapa, peça «mostre o índice de geologia».|Quelle carte géologique dois-je télécharger ? Donnez son code, p. ex. G14-C67, ou son nom, p. ex. « Pachuca ». Pour les voir sur la carte, demandez « montre l'index de géologie ».
Cargo todas las capas de %s de INEGI.|I load all the layers of %s from INEGI.|Carrego todas as camadas de %s do INEGI.|Je charge toutes les couches de %s de l'INEGI.""".split("\n")]

if __name__ == "__main__":
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "owen", "resources", "i18n")
    assert all(len(row) == 4 for row in T), [r for r in T if len(r) != 4]
    for k, lang in enumerate(("en", "pt", "fr"), 1):
        with open(os.path.join(here, lang + ".v2804_cartas.json"), "w", encoding="utf-8") as fh:
            json.dump({row[0]: row[k] for row in T}, fh, ensure_ascii=False, indent=1, sort_keys=True)
