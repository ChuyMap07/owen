"""Traducciones de la 2.74.0: mapas dibujados como los de John Nelson. Escribe owen/resources/i18n/{en,pt,fr}.v274_arte.json."""
import json
import os

T = [tuple(p.strip() for p in row.split("|")) for row in """\
Los estilos dibujados (acuarela, plumilla, relieve…) son para un solo mapa: aquí usé un estilo parecido sin dibujo.|Drawn styles (watercolor, pen and ink, relief…) are for a single map: here I used a similar style without the drawing.|Os estilos desenhados (aquarela, bico de pena, relevo…) são para um só mapa: aqui usei um estilo parecido sem desenho.|Les styles dessinés (aquarelle, plume, relief…) sont pour une seule carte : ici j'ai utilisé un style proche sans dessin.
¿Qué lugar resalto?|Which place should I highlight?|Que lugar destaco?|Quel lieu dois-je mettre en évidence ?
Dime por ejemplo: resalta Jalisco con efecto %s.|Tell me, for example: highlight Jalisco with effect %s.|Diga, por exemplo: destaque Jalisco com efeito %s.|Dites-moi par exemple : mets en évidence Jalisco avec l'effet %s.
El estilo %s dibuja el terreno de una zona y no sirve para ver el planeta.|The %s style draws the terrain of an area and does not work for viewing the planet.|O estilo %s desenha o terreno de uma área e não serve para ver o planeta.|Le style %s dessine le terrain d'une zone et ne convient pas pour voir la planète.
Con el globo o los polos usa brillo, oscuro, atlas, acuarela o boceto.|With the globe or the poles use glow, dark, atlas, watercolor or sketch.|Com o globo ou os polos use brilho, escuro, atlas, aquarela ou esboço.|Avec le globe ou les pôles, utilisez brillant, sombre, atlas, aquarelle ou croquis.
Para el mapa tipográfico hace falta una capa con nombres (un campo como nombre, name o nomgeo).|A typographic map needs a layer with names (a field such as nombre, name or nomgeo).|O mapa tipográfico precisa de uma camada com nomes (um campo como nombre, name ou nomgeo).|La carte typographique a besoin d'une couche avec des noms (un champ comme nombre, name ou nomgeo).
Carga calles, ríos o municipios con sus nombres y te lo hago.|Load streets, rivers or municipalities with their names and I will make it.|Carregue ruas, rios ou municípios com seus nomes e eu faço.|Chargez des rues, des rivières ou des communes avec leurs noms et je la fais.
No encontré un campo de fecha con varios años para las barras de tiempo.|I found no date field with several years for the time bars.|Não encontrei um campo de data com vários anos para as barras de tempo.|Je n'ai pas trouvé de champ de date avec plusieurs années pour les barres de temps.
«%s» no tiene el campo «%s».|“%s” has no field “%s”.|«%s» não tem o campo «%s».|« %s » n'a pas le champ « %s ».
Tiene: %s.|It has: %s.|Tem: %s.|Elle a : %s.
El campo «%s» no es numérico: elige uno con números para el tamaño.|Field “%s” is not numeric: choose one with numbers for the size.|O campo «%s» não é numérico: escolha um com números para o tamanho.|Le champ « %s » n'est pas numérique : choisissez-en un avec des nombres pour la taille.
Bajo el terreno…|Downloading the terrain…|Baixando o terreno…|Je télécharge le terrain…
Preparo el terreno…|Preparing the terrain…|Preparando o terreno…|Je prépare le terrain…
Dibujo el relieve…|Drawing the relief…|Desenhando o relevo…|Je dessine le relief…
Pinto el mapa…|Painting the map…|Pintando o mapa…|Je peins la carte…
Altitud|Elevation|Altitude|Altitude
La zona es muy plana: casi no hay montañas que dibujar.|The area is very flat: there are hardly any mountains to draw.|A área é muito plana: quase não há montanhas para desenhar.|La zone est très plate : il n'y a presque pas de montagnes à dessiner.
Curvas cada %g m.|Contours every %g m.|Curvas a cada %g m.|Courbes tous les %g m.
No hay terreno en esta zona.|There is no terrain in this area.|Não há terreno nesta área.|Il n'y a pas de terrain dans cette zone.
No pude leer el terreno de la zona.|I could not read the terrain of the area.|Não consegui ler o terreno da área.|Je n'ai pas pu lire le terrain de la zone.
El modelo de elevación no tiene datos en esta zona.|The elevation model has no data in this area.|O modelo de elevação não tem dados nesta área.|Le modèle d'élévation n'a pas de données dans cette zone.
No pude guardar el dibujo del mapa en %s.|I could not save the map drawing in %s.|Não consegui salvar o desenho do mapa em %s.|Je n'ai pas pu enregistrer le dessin de la carte dans %s.
El terreno de la zona es plano: las crestas no se verían.|The terrain of the area is flat: the ridges would not show.|O terreno da área é plano: as cristas não apareceriam.|Le terrain de la zone est plat : les crêtes ne se verraient pas.
Prueba con una zona de montaña.|Try a mountain area.|Tente uma área de montanha.|Essayez une zone de montagne.
En esta zona no hay mar con fondo: aleja la vista hacia la costa o elige otro estilo.|There is no sea floor in this area: zoom out toward the coast or choose another style.|Nesta área não há mar com fundo: afaste a vista em direção à costa ou escolha outro estilo.|Il n'y a pas de fond marin dans cette zone : dézoomez vers la côte ou choisissez un autre style.
Hice un mapa con diseño: el título manda, la simbología va ordenada a un lado, el contexto queda en tonos suaves y los datos resaltan. Los colores nuevos sólo viven en este mapa: tus capas no cambiaron. Si pediste un estilo dibujado (relieve, acuarela, plumilla…), el dibujo es una imagen hecha a la medida de la hoja y queda guardada en Mapas_artisticos.|I made a designed map: the title leads, the legend sits neatly to one side, the context stays in soft tones and the data stand out. The new colors live only in this map: your layers did not change. If you asked for a drawn style (relief, watercolor, pen and ink…), the drawing is an image made to fit the sheet and is saved in Mapas_artisticos.|Fiz um mapa com design: o título lidera, a legenda fica organizada ao lado, o contexto fica em tons suaves e os dados se destacam. As cores novas vivem só neste mapa: suas camadas não mudaram. Se você pediu um estilo desenhado (relevo, aquarela, bico de pena…), o desenho é uma imagem na medida da folha e fica salvo em Mapas_artisticos.|J’ai fait une carte mise en forme : le titre domine, la légende est rangée sur un côté, le contexte reste en tons doux et les données ressortent. Les nouvelles couleurs n’existent que dans cette carte : vos couches n’ont pas changé. Si vous avez demandé un style dessiné (relief, aquarelle, plume…), le dessin est une image à la taille de la feuille, enregistrée dans Mapas_artisticos.""".split("\n")]

if __name__ == "__main__":
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "owen", "resources", "i18n")
    assert all(len(row) == 4 for row in T), [r for r in T if len(r) != 4]
    for k, lang in enumerate(("en", "pt", "fr"), 1):
        with open(os.path.join(here, lang + ".v274_arte.json"), "w", encoding="utf-8") as fh:
            json.dump({row[0]: row[k] for row in T}, fh, ensure_ascii=False, indent=1, sort_keys=True)
