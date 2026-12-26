"""Traducciones de Owen y María: elegir con quién trabajar (es|en|pt|fr)."""
import json
import os

T = [row.split("|") for row in """¿Con quién quieres trabajar?|Who do you want to work with?|Com quem você quer trabalhar?|Avec qui voulez-vous travailler ?
Ligero y rápido|Light and fast|Leve e rápido|Léger et rapide
Más capaz y más lenta|More capable and slower|Mais capaz e mais lenta|Plus capable et plus lente
%.1f GB · desde %d GB de RAM|%.1f GB · from %d GB of RAM|%.1f GB · a partir de %d GB de RAM|%.1f Go · à partir de %d Go de RAM
Modelo entrenado de %s|%s’s trained model|Modelo treinado de %s|Modèle entraîné de %s
Son modelos abiertos, afinados para QGIS, que corren en tu computadora.|They are open models, fine-tuned for QGIS, that run on your computer.|São modelos abertos, ajustados para o QGIS, que rodam no seu computador.|Ce sont des modèles ouverts, affinés pour QGIS, qui tournent sur votre ordinateur.
Falta descargar el modelo de %s. Mientras tanto sigues con Owen.|%s’s model still has to be downloaded. Until then you keep working with Owen.|Falta baixar o modelo de %s. Enquanto isso, você continua com o Owen.|Il reste à télécharger le modèle de %s. En attendant, vous continuez avec Owen.
Logo animado|Animated logo|Logo animado|Logo animé
Se mueve y reacciona a lo que pasa en el chat|Moves and reacts to what happens in the chat|Move-se e reage ao que acontece no chat|Bouge et réagit à ce qui se passe dans le chat""".split("\n")]

if __name__ == "__main__":
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "owen", "resources", "i18n")
    assert all(len(row) == 4 for row in T), [r for r in T if len(r) != 4]
    for k, lang in enumerate(("en", "pt", "fr"), 1):
        with open(os.path.join(here, lang + ".maria.json"), "w", encoding="utf-8") as fh:
            json.dump({row[0]: row[k] for row in T}, fh, ensure_ascii=False, indent=1, sort_keys=True)
