"""Textos de la 2.49.0: cambios a un layout que ya existe, colores pastel y estilos nuevos."""
T = [tuple(row.split("|")) for row in """Listo, cambié '%s' en el layout '%s': %s.|Done, I changed '%s' in the layout '%s': %s.|Pronto, mudei '%s' no layout '%s': %s.|C’est fait, j’ai modifié '%s' dans la mise en page '%s' : %s.
 Ojo: quedó encima de '%s'.| Note: it is now on top of '%s'.| Atenção: ficou em cima de '%s'.| Attention : il est maintenant au-dessus de '%s'.
Leyenda de '%s': %s.|Legend of '%s': %s.|Legenda de '%s': %s.|Légende de '%s' : %s.
Quité '%s' del layout '%s'.|I removed '%s' from the layout '%s'.|Removi '%s' do layout '%s'.|J’ai retiré '%s' de la mise en page '%s'.
Quité la cuadrícula del mapa de '%s'.|I removed the grid from the map in '%s'.|Removi a grade do mapa de '%s'.|J’ai retiré le quadrillage de la carte de '%s'.
El mapa de '%s' no tiene cuadrícula.|The map in '%s' has no grid.|O mapa de '%s' não tem grade.|La carte de '%s' n’a pas de quadrillage.
El layout '%s' no tiene mapa de ubicación.|The layout '%s' has no location map.|O layout '%s' não tem mapa de localização.|La mise en page '%s' n’a pas de carte de situation.
El layout '%s' no tiene %s.|The layout '%s' has no %s.|O layout '%s' não tem %s.|La mise en page '%s' n’a pas de %s.
El layout '%s' no tiene textos.|The layout '%s' has no texts.|O layout '%s' não tem textos.|La mise en page '%s' n’a pas de textes.
No tienes instalada la letra «%s». Prueba con: %s.|The font «%s» is not installed. Try: %s.|A fonte «%s» não está instalada. Tente: %s.|La police «%s» n’est pas installée. Essayez : %s.
Eso no es una flecha de norte.|That is not a north arrow.|Isso não é uma seta norte.|Ce n’est pas une flèche du nord.
No encontré las flechas de norte de QGIS.|I could not find QGIS’s north arrows.|Não encontrei as setas norte do QGIS.|Je n’ai pas trouvé les flèches du nord de QGIS.
Hay flechas del %d al %d.|There are arrows from %d to %d.|Há setas de %d a %d.|Il y a des flèches de %d à %d.
No reconozco el color «%s».|I don’t recognize the color «%s».|Não reconheço a cor «%s».|Je ne reconnais pas la couleur «%s».
No conozco la unidad «%s»: usa km, m, millas, pies o millas náuticas.|I don’t know the unit «%s»: use km, m, miles, feet or nautical miles.|Não conheço a unidade «%s»: use km, m, milhas, pés ou milhas náuticas.|Je ne connais pas l’unité «%s» : utilisez km, m, milles, pieds ou milles nautiques.
Las columnas son de la leyenda.|Columns belong to the legend.|As colunas são da legenda.|Les colonnes concernent la légende.
Las unidades y los segmentos son de la barra de escala.|Units and segments belong to the scale bar.|As unidades e os segmentos são da barra de escala.|Les unités et les segments concernent la barre d’échelle.
Ese tamaño es demasiado: usa entre 10 y 600 %.|That size is out of range: use between 10 and 600 %.|Esse tamanho está fora do limite: use entre 10 e 600 %.|Cette taille est hors limites : utilisez entre 10 et 600 %.
No puedo alinear un elemento con él mismo.|I can’t align an item with itself.|Não posso alinhar um elemento com ele mesmo.|Je ne peux pas aligner un élément avec lui-même.
A ese elemento no se le puede cambiar el color; sí su marco o su fondo.|The color of that item can’t be changed, but its frame or background can.|Não dá para mudar a cor desse elemento; dá para mudar a moldura ou o fundo.|La couleur de cet élément ne peut pas changer ; son cadre ou son fond, oui.
Sólo los textos se alinean a la izquierda, al centro o a la derecha.|Only texts can be aligned left, center or right.|Só os textos se alinham à esquerda, ao centro ou à direita.|Seuls les textes s’alignent à gauche, au centre ou à droite.
Sólo el mapa se acerca o se aleja.|Only the map can zoom in or out.|Só o mapa se aproxima ou se afasta.|Seule la carte peut zoomer.
No entendí el lugar «%s»: di por ejemplo abajo a la derecha.|I didn’t understand the place «%s»: say, for example, bottom right.|Não entendi o lugar «%s»: diga, por exemplo, embaixo à direita.|Je n’ai pas compris l’endroit «%s» : dites par exemple en bas à droite.
Dime qué cambio: tamaño, letra, color, fondo, marco, lugar…|Tell me what to change: size, font, color, background, frame, place…|Diga o que mudar: tamanho, fonte, cor, fundo, moldura, lugar…|Dites-moi quoi changer : taille, police, couleur, fond, cadre, place…
En la leyenda no hay «%s». Tiene: %s.|There is no «%s» in the legend. It has: %s.|Na legenda não há «%s». Tem: %s.|La légende n’a pas «%s». Elle contient : %s.
Dime qué cambio en la leyenda: título, quitar una capa o cambiarle el nombre.|Tell me what to change in the legend: title, remove a layer or rename it.|Diga o que mudar na legenda: título, tirar uma camada ou renomeá-la.|Dites-moi quoi changer dans la légende : titre, retirer une couche ou la renommer.
La hoja ya está en %s.|The page is already %s.|A folha já está em %s.|La feuille est déjà en %s.
La hoja de '%s' ahora es de color %s.|The page of '%s' is now %s.|A folha de '%s' agora é da cor %s.|La feuille de '%s' est maintenant de couleur %s.
Agregué una página a '%s' (ahora tiene %d).|I added a page to '%s' (it now has %d).|Adicionei uma página a '%s' (agora tem %d).|J’ai ajouté une page à '%s' (elle en a maintenant %d).
Dime qué cambio en la hoja: color, orientación, estilo o agregar una página.|Tell me what to change on the page: color, orientation, style or add a page.|Diga o que mudar na folha: cor, orientação, estilo ou adicionar uma página.|Dites-moi quoi changer sur la feuille : couleur, orientation, style ou ajouter une page.
Cambié la hoja de '%s' a %.0f x %.0f mm y reacomodé sus elementos.|I changed the page of '%s' to %.0f x %.0f mm and rearranged its items.|Mudei a folha de '%s' para %.0f x %.0f mm e reorganizei seus elementos.|J’ai changé la feuille de '%s' en %.0f x %.0f mm et réorganisé ses éléments.
Puedo poner título, subtítulo, fuente, autor, fecha o una nota.|I can set a title, subtitle, source, author, date or note.|Posso pôr título, subtítulo, fonte, autor, data ou uma nota.|Je peux mettre un titre, un sous-titre, une source, un auteur, une date ou une note.
¿Qué texto pongo?|What text should I write?|Que texto coloco?|Quel texte dois-je mettre ?
Listo: el layout '%s' ahora dice «%s».|Done: the layout '%s' now says «%s».|Pronto: o layout '%s' agora diz «%s».|C’est fait : la mise en page '%s' indique maintenant «%s».
Agregué al layout '%s': «%s».|I added to the layout '%s': «%s».|Adicionei ao layout '%s': «%s».|J’ai ajouté à la mise en page '%s' : «%s».
No encontré «%s» para resaltarlo: revisa el nombre o carga una capa que lo tenga.|I could not find «%s» to highlight it: check the name or load a layer that has it.|Não encontrei «%s» para destacar: confira o nome ou carregue uma camada que o tenha.|Je n’ai pas trouvé «%s» pour le mettre en valeur : vérifiez le nom ou chargez une couche qui le contient.
Puse los colores a %s.|I applied the colors to %s.|Coloquei as cores em %s.|J’ai appliqué les couleurs à %s.
«%s» por %s (%d clases)|«%s» by %s (%d classes)|«%s» por %s (%d classes)|«%s» par %s (%d classes)
«%s» por %s (%d grupos)|«%s» by %s (%d groups)|«%s» por %s (%d grupos)|«%s» par %s (%d groupes)
«%s» (los vecinos no repiten color)|«%s» (neighbors never share a color)|«%s» (vizinhos não repetem cor)|«%s» (les voisins n’ont pas la même couleur)
Para pintar por «%s» dime una sola capa.|To color by «%s», give me a single layer.|Para colorir por «%s», diga uma só camada.|Pour colorer par «%s», indiquez une seule couche.
El campo '%s' no tiene valores en '%s'.|The field '%s' has no values in '%s'.|O campo '%s' não tem valores em '%s'.|Le champ '%s' n’a pas de valeurs dans '%s'.
Mapa bivariado de '%s' en tonos pastel: %s contra %s. Crema = las dos bajas, amarillo = alta sólo la primera, azul = alta sólo la segunda, verde fuerte = altas las dos. La clase quedó en el campo 'bivariado' de '%s'.|Bivariate map of '%s' in pastel tones: %s against %s. Cream = both low, yellow = only the first is high, blue = only the second is high, strong green = both high. The class is in the field 'bivariado' of '%s'.|Mapa bivariado de '%s' em tons pastel: %s contra %s. Creme = as duas baixas, amarelo = alta só a primeira, azul = alta só a segunda, verde forte = as duas altas. A classe ficou no campo 'bivariado' de '%s'.|Carte bivariée de '%s' en tons pastel : %s contre %s. Crème = les deux basses, jaune = seule la première est haute, bleu = seule la seconde est haute, vert soutenu = les deux hautes. La classe est dans le champ 'bivariado' de '%s'.
Pongo los colores pastel y armo el mapa.|I’ll apply the pastel colors and make the map.|Coloco as cores pastel e monto o mapa.|J’applique les couleurs pastel et je fais la carte.
Pongo los colores pastel.|I’ll apply the pastel colors.|Coloco as cores pastel.|J’applique les couleurs pastel.
¿Qué dato quieres en el mapa: población, crecimiento, migración, escolaridad, viviendas con internet u otra variable del Censo? También puedo usar un campo de una capa tuya.|What data do you want on the map: population, growth, migration, schooling, homes with internet or another Census variable? I can also use a field from one of your layers.|Que dado você quer no mapa: população, crescimento, migração, escolaridade, casas com internet ou outra variável do Censo? Também posso usar um campo de uma camada sua.|Quelle donnée voulez-vous sur la carte : population, croissance, migration, scolarité, logements avec internet ou une autre variable du recensement ? Je peux aussi utiliser un champ d’une de vos couches.
¿Dónde está la imagen de tu logo? Pásame la ruta del archivo (png, jpg o svg) o arrástralo al chat.|Where is your logo image? Give me the file path (png, jpg or svg) or drag it into the chat.|Onde está a imagem do seu logo? Passe o caminho do arquivo (png, jpg ou svg) ou arraste-o para o chat.|Où est l’image de votre logo ? Donnez-moi le chemin du fichier (png, jpg ou svg) ou glissez-le dans le chat.
Resalto ese lugar y apago lo demás.|I’ll highlight that place and dim the rest.|Destaco esse lugar e apago o resto.|Je mets ce lieu en valeur et j’atténue le reste.
Hago los cambios en el layout.|I’ll make the changes in the layout.|Faço as mudanças no layout.|Je fais les changements dans la mise en page.
Cambiar elemento del layout|Edit layout item|Editar elemento do layout|Modifier un élément
Cambiar la leyenda|Edit the legend|Editar a legenda|Modifier la légende
Cambiar hoja o estilo del layout|Edit layout page or style|Editar folha ou estilo do layout|Modifier la feuille ou le style
Poner texto en el layout|Set layout text|Pôr texto no layout|Mettre un texte
Quitar la cuadrícula del layout|Remove the layout grid|Remover a grade do layout|Retirer le quadrillage
Colores pastel|Pastel colors|Cores pastel|Couleurs pastel
Pinté con colores pastel: suaves y fáciles de comparar en mapas estadísticos. En los datos numéricos el orden de los colores va del valor más bajo al más alto.|I used pastel colors: soft and easy to compare in statistical maps. For numeric data the colors go from the lowest to the highest value.|Usei cores pastel: suaves e fáceis de comparar em mapas estatísticos. Nos dados numéricos, as cores vão do valor mais baixo ao mais alto.|J’ai utilisé des couleurs pastel : douces et faciles à comparer sur des cartes statistiques. Pour les données numériques, elles vont de la valeur la plus basse à la plus haute.
Propiedades de la capa › Simbología › Graduado (números) o Categorizado (textos).|Layer Properties › Symbology › Graduated (numbers) or Categorized (texts).|Propriedades da camada › Simbologia › Graduado (números) ou Categorizado (textos).|Propriétés de la couche › Symbologie › Gradué (nombres) ou Catégorisé (textes).
En Rampa de color elige Crear nueva rampa › Degradado y pon tus colores.|In Color ramp choose Create New Color Ramp › Gradient and set your colors.|Em Rampa de cores escolha Criar nova rampa › Gradiente e defina suas cores.|Dans Palette de couleurs, choisissez Créer une nouvelle palette › Dégradé et mettez vos couleurs.
Cambié un elemento del layout. El tamaño, el color y el lugar le dicen a quien lee qué ver primero.|I changed a layout item. Size, color and place tell the reader what to look at first.|Mudei um elemento do layout. O tamanho, a cor e o lugar dizem ao leitor o que ver primeiro.|J’ai modifié un élément de la mise en page. La taille, la couleur et la place disent au lecteur quoi regarder d’abord.
En el diseñador haz clic en el elemento y abre Propiedades del elemento.|In the layout designer, click the item and open Item Properties.|No compositor, clique no elemento e abra Propriedades do item.|Dans la mise en page, cliquez sur l’élément et ouvrez Propriétés de l’élément.
Ahí están la letra, el color, Posición y tamaño, Rotación, Marco y Fondo.|There you’ll find font, color, Position and Size, Rotation, Frame and Background.|Lá estão a fonte, a cor, Posição e tamanho, Rotação, Moldura e Fundo.|Vous y trouverez la police, la couleur, Position et taille, Rotation, Cadre et Fond.
Verde: crece más que el promedio; morado: crece menos o pierde población.|Green: grows faster than the average; purple: grows slower or loses population.|Verde: cresce mais que a média; roxo: cresce menos ou perde população.|Vert : croît plus vite que la moyenne ; violet : croît moins ou perd de la population.
Verde: llegan más personas de las que se van (saldo positivo); morado: se van más de las que llegan.|Green: more people arrive than leave (positive balance); purple: more leave than arrive.|Verde: chegam mais pessoas do que saem (saldo positivo); roxo: saem mais do que chegam.|Vert : plus de personnes arrivent qu’il n’en part (solde positif) ; violet : il en part plus qu’il n’en arrive.
pastel|pastel|pastel|pastel
brillo|glow|brilho|lumineux
recorte de papel|paper cut|recorte de papel|papier découpé
suizo|Swiss|suíço|suisse
academico|academic|acadêmico|académique
tamaño|size|tamanho|taille
letra|font|fonte|police
columnas|columns|colunas|colonnes
unidades|units|unidades|unités
segmentos|segments|segmentos|segments
alineación|alignment|alinhamento|alignement
fondo|background|fundo|fond
marco|frame|moldura|cadre
transparencia|transparency|transparência|transparence
giro|rotation|rotação|rotation
lugar|position|lugar|position
oculto|hidden|oculto|masqué
bloqueado|locked|bloqueado|verrouillé
desbloqueado|unlocked|desbloqueado|déverrouillé
símbolo|symbol|símbolo|symbole""".split("\n")]
