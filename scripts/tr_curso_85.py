"""Traducciones de la 2.81.0: valores de las capas, operaciones de todos los días y cambios a lo último (es|en|pt|fr)."""
import json
import os

T = [row.split("|") for row in """Cuento «%s».|I count “%s”.|Conto «%s».|Je compte « %s ».
Cuento en «%s» donde %s.|I count in “%s” where %s.|Conto em «%s» onde %s.|Je compte dans « %s » où %s.
Mido en «%s» donde %s.|I measure in “%s” where %s.|Meço em «%s» onde %s.|Je mesure dans « %s » où %s.
Busco en «%s» donde %s.|I look in “%s” where %s.|Procuro em «%s» onde %s.|Je cherche dans « %s » où %s.
Selecciono en «%s» donde %s.|I select in “%s” where %s.|Seleciono em «%s» onde %s.|Je sélectionne dans « %s » où %s.
Filtro «%s»: sólo se verá donde %s. Los datos no se borran.|I filter “%s”: only features where %s will show. No data is deleted.|Filtro «%s»: só aparece onde %s. Os dados não são apagados.|Je filtre « %s » : seul s'affiche ce où %s. Les données ne sont pas supprimées.
Recorto «%s» con «%s» de «%s».|I clip “%s” with “%s” from “%s”.|Recorto «%s» com «%s» de «%s».|Je découpe « %s » avec « %s » de « %s ».
Cruzo «%s» con «%s»: cada pedazo queda con los datos de las dos.|I intersect “%s” with “%s”: each piece keeps the data of both.|Cruzo «%s» com «%s»: cada pedaço fica com os dados das duas.|Je croise « %s » avec « %s » : chaque morceau garde les données des deux.
Reparo las geometrías de «%s» en una capa nueva.|I repair the geometries of “%s” in a new layer.|Reparo as geometrias de «%s» em uma camada nova.|Je répare les géométries de « %s » dans une nouvelle couche.
Pinto «%s» con un color por cada valor de %s.|I color “%s” with one color per value of %s.|Pinto «%s» com uma cor para cada valor de %s.|Je colore « %s » avec une couleur par valeur de %s.
Doy a «%s» un tamaño según %s.|I size “%s” by %s.|Dou a «%s» um tamanho segundo %s.|Je dimensionne « %s » selon %s.
Pinto «%s» con colores según la altitud.|I color “%s” by elevation.|Pinto «%s» com cores segundo a altitude.|Je colore « %s » selon l'altitude.
Grafico %s de %s por %s.|I chart the %s of %s by %s.|Faço o gráfico de %s de %s por %s.|Je trace le graphique %s de %s par %s.
Lo repito con %s.|I repeat it with %s.|Repito com %s.|Je le refais avec %s.
Lo repito con %s clases.|I repeat it with %s classes.|Repito com %s classes.|Je le refais avec %s classes.
Lo repito en %s.|I repeat it in %s.|Repito em %s.|Je le refais en %s.
Lo cambio a %s.|I change it to %s.|Mudo para %s.|Je le change en %s.
Repito lo mismo con «%s».|I repeat the same with “%s”.|Repito o mesmo com «%s».|Je refais la même chose avec « %s ».
El campo '%s' es texto (%s): se compara con =, no con %s. Revisa qué campo tiene el número.|Field '%s' is text (%s): compare it with =, not with %s. Check which field holds the number.|O campo '%s' é texto (%s): compara-se com =, não com %s. Veja qual campo tem o número.|Le champ '%s' est du texte (%s) : il se compare avec =, pas avec %s. Vérifiez quel champ contient le nombre.""".split("\n")]

if __name__ == "__main__":
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "owen", "resources", "i18n")
    assert all(len(row) == 4 for row in T), [r for r in T if len(r) != 4]
    for k, lang in enumerate(("en", "pt", "fr"), 1):
        with open(os.path.join(here, lang + ".v2810_diario.json"), "w", encoding="utf-8") as fh:
            json.dump({row[0]: row[k] for row in T}, fh, ensure_ascii=False, indent=1, sort_keys=True)
