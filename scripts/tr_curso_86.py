"""Traducciones de la 2.81.3: zonas de alteración de las cartas del SGM (es|en|pt|fr)."""
import json
import os

T = [row.split("|") for row in """Zonas de alteración %s|Alteration zones %s|Zonas de alteração %s|Zones d'altération %s
zonas de alteración|alteration zones|zonas de alteração|zones d'altération
Buscando zonas de alteración|Looking for alteration zones|Procurando zonas de alteração|Recherche des zones d'altération
No pude leer las zonas de alteración: %s|I could not read the alteration zones: %s|Não consegui ler as zonas de alteração: %s|Je n'ai pas pu lire les zones d'altération : %s
Saqué %d zonas de alteración del rayado de la carta en '%s'; su borde es aproximado.|I took %d alteration zones from the hatching of the chart into '%s'; their edge is approximate.|Extraí %d zonas de alteração do hachurado da carta em '%s'; a borda é aproximada.|J'ai extrait %d zones d'altération des hachures de la carte dans '%s' ; leur bord est approximatif.
%d no tienen rótulo cerca: compáralas con el fondo.|%d have no label nearby: compare them with the background chart.|%d não têm rótulo por perto: compare-as com o fundo.|%d n'ont pas d'étiquette à proximité : comparez-les avec le fond.
- Zonas de alteración: %d, sacadas del rayado de la carta (borde aproximado; %d sin rótulo, por revisar)|- Alteration zones: %d, taken from the hatching of the chart (approximate edge; %d without a label, to check)|- Zonas de alteração: %d, extraídas do hachurado da carta (borda aproximada; %d sem rótulo, a revisar)|- Zones d'altération : %d, tirées des hachures de la carte (bord approximatif ; %d sans étiquette, à vérifier)
La carta %s no trae zonas de alteración.|Chart %s has no alteration zones.|A carta %s não traz zonas de alteração.|La carte %s ne contient pas de zones d'altération.
%s se vectorizó antes de que Owen leyera las zonas de alteración: vuelve a descargar la carta geológica para tenerlas.|%s was vectorized before Owen could read alteration zones: download the geological chart again to get them.|%s foi vetorizada antes de o Owen ler as zonas de alteração: baixe a carta geológica de novo para tê-las.|%s a été vectorisée avant qu'Owen ne lise les zones d'altération : téléchargez de nouveau la carte géologique pour les avoir.
Las zonas de alteración: capa alteracion; su borde es aproximado, compáralo con el fondo.|Alteration zones: layer alteracion; their edge is approximate, compare it with the background chart.|As zonas de alteração: camada alteracion; a borda é aproximada, compare-a com o fundo.|Les zones d'altération : couche alteracion ; leur bord est approximatif, comparez-le avec le fond.""".split("\n")]

if __name__ == "__main__":
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "owen", "resources", "i18n")
    assert all(len(row) == 4 for row in T), [r for r in T if len(r) != 4]
    for k, lang in enumerate(("en", "pt", "fr"), 1):
        with open(os.path.join(here, lang + ".v2813_alteracion.json"), "w", encoding="utf-8") as fh:
            json.dump({row[0]: row[k] for row in T}, fh, ensure_ascii=False, indent=1, sort_keys=True)
