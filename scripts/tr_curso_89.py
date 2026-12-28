"""Traducciones del mapa de oro «por roca y fallas» (es|en|pt|fr)."""
import json
import os

T = [row.split("|") for row in """%s por roca y fallas|%s by rock and faults|%s por rocha e falhas|%s par roche et failles
Pediste el mapa por roca y fallas junto con las zonas de alteración. Usé sólo las zonas: sumar las dos cosas no demostró mejorar.|You asked for the map by rock and faults together with the alteration zones. I used only the zones: adding both was not shown to improve it.|Você pediu o mapa por rocha e falhas junto com as zonas de alteração. Usei só as zonas: somar as duas coisas não demonstrou melhorar.|Vous avez demandé la carte par roche et failles avec les zones d'altération. J'ai utilisé seulement les zones : rien ne montre que cumuler les deux améliore le résultat.
Usé el mapa por roca y fallas. En %d cartas apartadas, %d de cada 100 minas de oro cayeron en el 20 %% mejor calificado; con el mapa normal, %d. La mejora podría ser de sólo %d punto o llegar a %d, y tampoco distingue bien el oro de otros metales.|I used the map by rock and faults. On %d charts set aside for testing, %d of every 100 gold mines fell in the best-rated 20 %%; with the normal map, %d. The gain could be as little as %d point or as much as %d, and it does not tell gold from other metals well either.|Usei o mapa por rocha e falhas. Em %d cartas reservadas para teste, %d de cada 100 minas de ouro caíram nos 20 %% mais bem avaliados; com o mapa normal, %d. A melhora pode ser de só %d ponto ou chegar a %d, e também não distingue bem o ouro de outros metais.|J'ai utilisé la carte par roche et failles. Sur %d cartes mises de côté pour l'essai, %d mines d'or sur 100 tombent dans les 20 %% les mieux notés ; avec la carte normale, %d. Le gain peut n'être que de %d point ou atteindre %d, et elle ne distingue pas bien non plus l'or des autres métaux.""".split("\n")]

if __name__ == "__main__":
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "owen", "resources", "i18n")
    assert all(len(row) == 4 for row in T), [r for r in T if len(r) != 4]
    for k, lang in enumerate(("en", "pt", "fr"), 1):
        with open(os.path.join(here, lang + ".v2840_roca_y_fallas.json"), "w", encoding="utf-8") as fh:
            json.dump({row[0]: row[k] for row in T}, fh, ensure_ascii=False, indent=1, sort_keys=True)
