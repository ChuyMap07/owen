"""Traducciones de la 2.80.2: pestaña de Simbología en la barra lateral (es|en|pt|fr)."""
import json
import os

T = [row.split("|") for row in """Mostrar u ocultar la simbología de la capa. Con la X del panel se quita esta pestaña.|Show or hide the layer symbology. The panel's X removes this tab.|Mostrar ou ocultar a simbologia da camada. O X do painel remove esta aba.|Afficher ou masquer la symbologie de la couche. Le X du panneau retire cet onglet.""".split("\n")]

if __name__ == "__main__":
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "owen", "resources", "i18n")
    assert all(len(row) == 4 for row in T), [r for r in T if len(r) != 4]
    for k, lang in enumerate(("en", "pt", "fr"), 1):
        with open(os.path.join(here, lang + ".v2802_pestana.json"), "w", encoding="utf-8") as fh:
            json.dump({row[0]: row[k] for row in T}, fh, ensure_ascii=False, indent=1, sort_keys=True)
