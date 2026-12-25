"""Traducciones de la 2.80.0: Simbología avanzada desde el chat. Escribe owen/resources/i18n/{en,pt,fr}.v273_simbologia.json."""
import json
import os

T = [tuple(p.strip() for p in row.split("|")) for row in """\
Simbología avanzada|Advanced symbology|Simbologia avançada|Symbologie avancée
Abrir Simbología avanzada|Open Advanced symbology|Abrir Simbologia avançada|Ouvrir la Symbologie avancée
Efecto cartográfico|Cartographic effect|Efeito cartográfico|Effet cartographique
Relieve artístico|Artistic relief|Relevo artístico|Relief artistique
Simbología para ArcGIS Pro|Symbology for ArcGIS Pro|Simbologia para o ArcGIS Pro|Symbologie pour ArcGIS Pro
Sombreado grafito|Graphite shading|Sombreamento grafite|Ombrage graphite
Sombreado cromático|Chromatic shading|Sombreamento cromático|Ombrage chromatique
Sombreado ambiental|Ambient shading|Sombreamento ambiental|Ombrage ambiant
Bruma en los valles|Mist in the valleys|Névoa nos vales|Brume dans les vallées
Guijarros|Pebbles|Seixos|Galets
Achurado por orientación|Aspect hachures|Hachuras por orientação|Hachures par orientation
Terrazas con falso 3D|Fake 3D terraces|Terraços com falso 3D|Terrasses en faux 3D
Curvas iluminadas (Tanaka)|Illuminated contours (Tanaka)|Curvas iluminadas (Tanaka)|Courbes éclairées (Tanaka)
Relieve oblicuo|Oblique relief|Relevo oblíquo|Relief oblique
Luciérnaga|Firefly|Vaga-lume|Luciole
Luciérnaga con destello|Firefly with sparkle|Vaga-lume com cintilação|Luciole scintillante
Achurado de curvas|Contour hachures|Hachuras de curvas|Hachures de courbes
Agua con costa|Water with coast|Água com costa|Eau avec côte
Punteado costero|Coastal stippling|Pontilhado costeiro|Pointillé côtier
Acuarela y lápiz|Watercolor and pencil|Aquarela e lápis|Aquarelle et crayon
Papel recortado|Cut paper|Papel recortado|Papier découpé
Banda interior (político)|Inner band (political)|Faixa interna (político)|Bande intérieure (politique)
Límites suaves|Soft boundaries|Limites suaves|Limites douces
Oleaje|Surf|Ondas do mar|Vagues
Grabado en madera|Woodcut|Xilogravura|Gravure sur bois
Punto de cruz|Cross stitch|Ponto cruz|Point de croix
Rayado con sombra|Shadowed hatching|Hachura com sombra|Hachures ombrées
Generalizar al vuelo|Generalize on the fly|Generalizar em tempo real|Généraliser à la volée
Montañas a pluma|Pen-drawn mountains|Montanhas à pena|Montagnes à la plume
Cerros a pluma|Pen-drawn hills|Colinas à pena|Collines à la plume
Árboles a pluma|Pen-drawn trees|Árvores à pena|Arbres à la plume
Cubos por valor|Cubes by value|Cubos por valor|Cubes par valeur
Borde despegado|Peeled edge|Borda descolada|Bord décollé
Desvanecer el exterior|Fade the outside|Esmaecer o exterior|Estomper l'extérieur
Panel de estilos al modo de ArcGIS Pro · Su botón está arriba de las capas|ArcGIS Pro-like styling panel · Its button is above the layers|Painel de estilos ao modo do ArcGIS Pro · O botão fica acima das camadas|Panneau de styles à la ArcGIS Pro · Son bouton est au-dessus des couches
Owen ya trae Simbología avanzada. Para usar la de Owen hay que desactivar el complemento suelto; la simbología de tus proyectos se conserva.|Owen now includes Advanced symbology. To use Owen's, the separate plugin must be turned off; the symbology of your projects is kept.|O Owen já traz a Simbologia avançada. Para usar a do Owen é preciso desativar o complemento separado; a simbologia dos seus projetos é mantida.|Owen contient déjà la Symbologie avancée. Pour utiliser celle d'Owen, il faut désactiver l'extension séparée ; la symbologie de vos projets est conservée.
Esfera de vidrio|Glass sphere|Esfera de vidro|Bille de verre
Límite con sombra|Boundary with shadow|Limite com sombra|Limite avec ombre
Línea con borde|Cased line|Linha com borda|Ligne bordée
Río que se ensancha|River that widens|Rio que se alarga|Rivière qui s'élargit
Cometa|Comet|Cometa|Comète
Iluminar el mapa base|Illuminate the basemap|Iluminar o mapa base|Illuminer le fond de carte
Está activo el complemento Simbología avanzada suelto: usa su botón, arriba de las capas.|The separate Simbología avanzada plugin is active: use its button, above the layers.|O complemento Simbología avanzada separado está ativo: use o botão dele, acima das camadas.|L'extension Simbología avanzada séparée est active : utilisez son bouton, au-dessus des couches.
El panel Simbología avanzada está apagado. Enciéndelo en Configuración › General › Simbología avanzada.|The Advanced symbology panel is off. Turn it on in Settings › General › Advanced symbology.|O painel Simbologia avançada está desligado. Ligue-o em Configuração › Geral › Simbologia avançada.|Le panneau Symbologie avancée est éteint. Activez-le dans Configuration › Général › Symbologie avancée.
Abrí Simbología avanzada con «%s».|I opened Advanced symbology with “%s”.|Abri a Simbologia avançada com «%s».|J'ai ouvert la Symbologie avancée avec « %s ».
Abrí Simbología avanzada. Elige una capa.|I opened Advanced symbology. Choose a layer.|Abri a Simbologia avançada. Escolha uma camada.|J'ai ouvert la Symbologie avancée. Choisissez une couche.
La pestaña %s no aplica a esa capa.|The %s tab does not apply to that layer.|A aba %s não se aplica a essa camada.|L'onglet %s ne s'applique pas à cette couche.
«%s» no sirve para «%s». Para esa capa puedes usar: %s.|“%s” does not work for “%s”. For that layer you can use: %s.|«%s» não serve para «%s». Para essa camada você pode usar: %s.|« %s » ne convient pas à « %s ». Pour cette couche, vous pouvez utiliser : %s.
Las curvas iluminadas se dibujan con el terreno, no con líneas. Pídeme «haz curvas iluminadas del MDE».|Illuminated contours are drawn from the terrain, not from lines. Ask me “make illuminated contours from the DEM”.|As curvas iluminadas são desenhadas com o terreno, não com linhas. Peça-me «faça curvas iluminadas do MDE».|Les courbes éclairées se dessinent avec le terrain, pas avec des lignes. Demandez-moi « fais des courbes éclairées du MNT ».
¿Con qué campo numérico de «%s»? Tiene: %s.|Which numeric field of “%s”? It has: %s.|Com qual campo numérico de «%s»? Tem: %s.|Avec quel champ numérique de « %s » ? Il y a : %s.
«%s» con el efecto %s.|“%s” with the %s effect.|«%s» com o efeito %s.|« %s » avec l'effet %s.
Conservé sus clases y colores.|I kept its classes and colors.|Mantive as classes e as cores.|J'ai gardé ses classes et ses couleurs.
Luce mejor sobre un fondo oscuro.|It looks best on a dark background.|Fica melhor sobre um fundo escuro.|C'est plus beau sur un fond sombre.
«%s» no es un ráster. El relieve necesita un modelo de elevación.|“%s” is not a raster. The relief needs an elevation model.|«%s» não é um raster. O relevo precisa de um modelo de elevação.|« %s » n'est pas un raster. Le relief a besoin d'un modèle d'élévation.
«%s» tiene %d bandas: parece una imagen, no un modelo de elevación.|“%s” has %d bands: it looks like an image, not an elevation model.|«%s» tem %d bandas: parece uma imagem, não um modelo de elevação.|« %s » a %d bandes : on dirait une image, pas un modèle d'élévation.
«%s» no tiene desniveles.|“%s” has no height differences.|«%s» não tem desníveis.|« %s » n'a pas de dénivelé.
Con %g m saldrían demasiados escalones. Prueba con %g m.|With %g m there would be too many steps. Try %g m.|Com %g m haveria degraus demais. Tente com %g m.|Avec %g m il y aurait trop de marches. Essayez %g m.
No pude abrir el relieve que calculé.|I could not open the relief I computed.|Não consegui abrir o relevo que calculei.|Je n'ai pas pu ouvrir le relief calculé.
No pude preparar el modelo de elevación.|I could not prepare the elevation model.|Não consegui preparar o modelo de elevação.|Je n'ai pas pu préparer le modèle d'élévation.
Listo: «%s» con «%s».|Done: “%s” with “%s”.|Pronto: «%s» com «%s».|C'est fait : « %s » avec « %s ».
Una curva cada %g m.|One contour every %g m.|Uma curva a cada %g m.|Une courbe tous les %g m.
Una terraza cada %g m.|One terrace every %g m.|Um terraço a cada %g m.|Une terrasse tous les %g m.
Las montañas se ven levantadas, así que ya no coincide exactamente con las otras capas.|The mountains look raised, so it no longer lines up exactly with the other layers.|As montanhas aparecem levantadas, então não coincide mais exatamente com as outras camadas.|Les montagnes paraissent relevées, donc cela ne coïncide plus exactement avec les autres couches.
El modelo es muy grande: usé celdas %.1f veces mayores.|The model is very large: I used cells %.1f times bigger.|O modelo é muito grande: usei células %.1f vezes maiores.|Le modèle est très grand : j'ai utilisé des cellules %.1f fois plus grandes.
No existe la carpeta «%s».|The folder “%s” does not exist.|A pasta «%s» não existe.|Le dossier « %s » n'existe pas.
Ya existe «%s». Dime otro nombre.|“%s” already exists. Tell me another name.|«%s» já existe. Diga-me outro nome.|« %s » existe déjà. Donnez-moi un autre nom.
Guardé la simbología de «%s» para ArcGIS Pro.|I saved the symbology of “%s” for ArcGIS Pro.|Salvei a simbologia de «%s» para o ArcGIS Pro.|J'ai enregistré la symbologie de « %s » pour ArcGIS Pro.
No pasó igual:|Not identical:|Não ficou igual:|Pas identique :
Abro Simbología avanzada con «%s».|I open Advanced symbology with “%s”.|Abro a Simbologia avançada com «%s».|J'ouvre la Symbologie avancée avec « %s ».
Abro Simbología avanzada.|I open Advanced symbology.|Abro a Simbologia avançada.|J'ouvre la Symbologie avancée.
Aplico el efecto a «%s».|I apply the effect to “%s”.|Aplico o efeito a «%s».|J'applique l'effet à « %s ».
Aplico el efecto a la capa activa.|I apply the effect to the active layer.|Aplico o efeito à camada ativa.|J'applique l'effet à la couche active.
Guardo la simbología de «%s» para ArcGIS Pro.|I save the symbology of “%s” for ArcGIS Pro.|Salvo a simbologia de «%s» para o ArcGIS Pro.|J'enregistre la symbologie de « %s » pour ArcGIS Pro.
Guardo la simbología de la capa activa para ArcGIS Pro.|I save the symbology of the active layer for ArcGIS Pro.|Salvo a simbologia da camada ativa para o ArcGIS Pro.|J'enregistre la symbologie de la couche active pour ArcGIS Pro.
¿De qué capa guardo la simbología para ArcGIS Pro?|Which layer's symbology should I save for ArcGIS Pro?|De qual camada salvo a simbologia para o ArcGIS Pro?|De quelle couche dois-je enregistrer la symbologie pour ArcGIS Pro ?
¿Con qué modelo de elevación? Carga un MDE o pídeme «descarga el MDE de…».|Which elevation model? Load a DEM or ask me “download the DEM of…”.|Com qual modelo de elevação? Carregue um MDE ou peça-me «baixe o MDE de…».|Avec quel modèle d'élévation ? Chargez un MNT ou demandez-moi « télécharge le MNT de… ».
Hago un sombreado grafito con «%s».|I make a graphite shading with “%s”.|Faço um sombreamento grafite com «%s».|Je fais un ombrage graphite avec « %s ».
Hago un sombreado cromático con «%s».|I make a chromatic shading with “%s”.|Faço um sombreamento cromático com «%s».|Je fais un ombrage chromatique avec « %s ».
Hago un sombreado ambiental con «%s».|I make an ambient shading with “%s”.|Faço um sombreamento ambiental com «%s».|Je fais un ombrage ambiant avec « %s ».
Hago bruma en los valles con «%s».|I make mist in the valleys with “%s”.|Faço névoa nos vales com «%s».|Je fais de la brume dans les vallées avec « %s ».
Hago un relieve de guijarros con «%s».|I make a pebble relief with “%s”.|Faço um relevo de seixos com «%s».|Je fais un relief de galets avec « %s ».
Hago un achurado por orientación con «%s».|I make aspect hachures with “%s”.|Faço hachuras por orientação com «%s».|Je fais des hachures par orientation avec « %s ».
Hago terrazas con falso 3D con «%s».|I make fake 3D terraces with “%s”.|Faço terraços com falso 3D com «%s».|Je fais des terrasses en faux 3D avec « %s ».
Hago curvas de nivel iluminadas con «%s».|I make illuminated contours with “%s”.|Faço curvas de nível iluminadas com «%s».|Je fais des courbes de niveau éclairées avec « %s ».
Hago un relieve oblicuo con «%s».|I make an oblique relief with “%s”.|Faço um relevo oblíquo com «%s».|Je fais un relief oblique avec « %s ».""".split("\n")]

if __name__ == "__main__":
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "owen", "resources", "i18n")
    assert all(len(row) == 4 for row in T), [r for r in T if len(r) != 4]
    for k, lang in enumerate(("en", "pt", "fr"), 1):
        with open(os.path.join(here, lang + ".v273_simbologia.json"), "w", encoding="utf-8") as fh:
            json.dump({row[0]: row[k] for row in T}, fh, ensure_ascii=False, indent=1, sort_keys=True)
