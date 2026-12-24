"""Traducciones de la comparación entre carta e informe del SGM (2.77.1). Una línea por texto: español|inglés|portugués|francés."""
import json
import os

T = [line.split("|") for line in """\
- Comparación con los símbolos de la carta: %d coinciden y %d no (con un círculo rojo; el campo «en_carta» dice qué dibuja la carta)|- Compared with the symbols on the chart: %d agree and %d do not (red circle; the “en_carta” field says what the chart shows)|- Comparação com os símbolos da carta: %d coincidem e %d não (com um círculo vermelho; o campo «en_carta» diz o que a carta mostra)|- Comparaison avec les symboles de la carte : %d concordent et %d non (cercle rouge ; le champ « en_carta » indique ce que montre la carte)
- La carta dibuja otras %d mediciones que el informe no trae. Si las quieres: «descarga la carta geológica %s con los símbolos de la carta»|- The chart shows %d more measurements that the report does not list. If you want them: “download the geological chart %s with the symbols on the chart”|- A carta mostra outras %d medições que o relatório não traz. Se quiser: «baixe a carta geológica %s com os símbolos da carta»|- La carte montre %d autres mesures absentes du rapport. Si vous les voulez : « télécharge la carte géologique %s avec les symboles de la carte »
Revisar: la carta dibuja otro valor|Check: the chart shows another value|Revisar: a carta mostra outro valor|À vérifier : la carte montre une autre valeur
Pseudoestratificación|Pseudo-bedding|Pseudoestratificação|Pseudostratification
Flujo de lava|Lava flow|Fluxo de lava|Coulée de lave
Foliación magmática|Magmatic foliation|Foliação magmática|Foliation magmatique""".split("\n")]

if __name__ == "__main__":
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "owen", "resources", "i18n")
    assert all(len(row) == 4 for row in T), [r for r in T if len(r) != 4]
    known = {}
    for name in os.listdir(here):
        if name.startswith("en") and "v2771_" not in name:
            with open(os.path.join(here, name), encoding="utf-8") as fh:
                known.update(json.load(fh))
    for k, lang in enumerate(("en", "pt", "fr"), 1):
        with open(os.path.join(here, lang + ".v2771_comparacion.json"), "w", encoding="utf-8") as fh:
            json.dump({row[0]: row[k] for row in T if row[0] not in known}, fh, ensure_ascii=False, indent=1, sort_keys=True)
