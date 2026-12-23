"""Traducciones de la 2.70.0: diagrama de pasos. Escribe owen/resources/i18n/<idioma>.v270_diagrama.json."""
import json
import os

T = [tuple(part.replace("\\n", "\n") for part in row.split("|")) for row in r"""No hay cajas que ejecutar.|There are no boxes to run.|Não há caixas para executar.|Aucune boîte à exécuter.
Son %d pasos y el máximo es %d. Ejecuta el diagrama por partes.|There are %d steps and the maximum is %d. Run the diagram in parts.|São %d passos e o máximo é %d. Execute o diagrama por partes.|Il y a %d étapes et le maximum est %d. Exécutez le diagramme par parties.
No guardé la imagen.|I did not save the image.|Não salvei a imagem.|L’image n’a pas été enregistrée.
Aquí se dibujan tus pasos|Your steps are drawn here|Seus passos são desenhados aqui|Vos étapes se dessinent ici
Pide algo a Owen y cada paso aparecerá como una caja. También puedes armarlo tú con «Agregar paso» o abrir uno guardado.|Ask Owen for something and each step will appear as a box. You can also build it yourself with “Add step” or open a saved one.|Peça algo ao Owen e cada passo aparecerá como uma caixa. Você também pode montar com “Adicionar passo” ou abrir um salvo.|Demandez quelque chose à Owen et chaque étape apparaîtra comme une boîte. Vous pouvez aussi le construire avec « Ajouter une étape » ou en ouvrir un enregistré.
Guárdalo con nombre para abrirlo en otro proyecto o con otras capas. En este proyecto se guarda solo, junto con él.|Save it with a name to open it in another project or with other layers. In this project it is saved automatically with the project.|Salve com um nome para abrir em outro projeto ou com outras camadas. Neste projeto ele é salvo junto com o projeto.|Enregistrez-le avec un nom pour l’ouvrir dans un autre projet ou avec d’autres couches. Dans ce projet, il est enregistré avec lui.
Guardé el diagrama «%s». Lo encuentras en Abrir, en cualquier proyecto.|I saved the diagram “%s”. Find it under Open, in any project.|Salvei o diagrama “%s”. Está em Abrir, em qualquer projeto.|Le diagramme « %s » est enregistré. Il est dans Ouvrir, dans tous les projets.
No guardé el diagrama.|I did not save the diagram.|Não salvei o diagrama.|Le diagramme n’a pas été enregistré.
Todavía no tienes diagramas guardados. Arma uno aquí y pulsa Guardar.|You have no saved diagrams yet. Build one here and press Save.|Você ainda não tem diagramas salvos. Monte um aqui e clique em Salvar.|Vous n’avez pas encore de diagrammes enregistrés. Créez-en un ici et cliquez sur Enregistrer.
Se guardan %d cajas. Nombre del diagrama:|%d boxes will be saved. Diagram name:|Serão salvas %d caixas. Nome do diagrama:|%d boîtes seront enregistrées. Nom du diagramme :
El diagrama está vacío.|The diagram is empty.|O diagrama está vazio.|Le diagramme est vide.
Hay cajas conectadas en círculo.|Some boxes are connected in a loop.|Há caixas conectadas em círculo.|Des boîtes sont reliées en boucle.
No se puede: ese resultado depende de esta misma caja.|Not possible: that result depends on this very box.|Não é possível: esse resultado depende desta mesma caixa.|Impossible : ce résultat dépend de cette même boîte.
«%s» lleva código, SQL o borra datos. Sólo se repite pidiéndolo en el chat.|“%s” contains code, SQL or deletes data. It can only be repeated by asking in the chat.|“%s” contém código, SQL ou apaga dados. Só se repete pedindo no chat.|« %s » contient du code, du SQL ou supprime des données. On ne le répète qu’en le demandant dans le chat.
A «%s» le falta un dato: se quitó la caja que lo daba.|“%s” is missing a value: the box that gave it was removed.|Falta um dado em “%s”: a caixa que o fornecia foi removida.|Il manque une donnée à « %s » : la boîte qui la fournissait a été retirée.
La capa «%s» ya no está en el proyecto. Elige otra en la caja que la usa.|The layer “%s” is no longer in the project. Pick another one in the box that uses it.|A camada “%s” não está mais no projeto. Escolha outra na caixa que a usa.|La couche « %s » n’est plus dans le projet. Choisissez-en une autre dans la boîte qui l’utilise.
Una de las cajas usa el resultado de otra que no elegiste. Elige las dos.|One of the boxes uses the result of another one you did not select. Select both.|Uma das caixas usa o resultado de outra que você não escolheu. Escolha as duas.|Une des boîtes utilise le résultat d’une autre non sélectionnée. Sélectionnez les deux.
Falta elegir una capa en una de las cajas.|One of the boxes still needs a layer.|Falta escolher uma camada em uma das caixas.|Il reste une couche à choisir dans une des boîtes.
Diagrama de Owen|Owen diagram|Diagrama do Owen|Diagramme d’Owen
Este paso y los que usan su resultado|This step and those that use its result|Este passo e os que usam seu resultado|Cette étape et celles qui utilisent son résultat
Buscar un paso: buffer, recortar, pendiente…|Find a step: buffer, clip, slope…|Buscar um passo: buffer, recortar, declividade…|Chercher une étape : tampon, découper, pente…
Qué ejecutar|What to run|O que executar|Que faut-il exécuter
Ejecutar todo|Run all|Executar tudo|Tout exécuter
Ejecutar desde la caja elegida|Run from the selected box|Executar a partir da caixa escolhida|Exécuter depuis la boîte choisie
Ejecutar sólo la caja elegida|Run only the selected box|Executar só a caixa escolhida|Exécuter seulement la boîte choisie
Sustituir los resultados anteriores|Replace previous results|Substituir os resultados anteriores|Remplacer les résultats précédents
Al terminar quita del proyecto las capas que esas cajas dieron antes. Se puede deshacer.|When finished, removes from the project the layers those boxes gave before. It can be undone.|Ao terminar, remove do projeto as camadas que essas caixas deram antes. Pode ser desfeito.|À la fin, retire du projet les couches que ces boîtes avaient données. Annulable.
Deshacer el último cambio del diagrama (Ctrl+Z)|Undo the last diagram change (Ctrl+Z)|Desfazer a última mudança do diagrama (Ctrl+Z)|Annuler la dernière modification du diagramme (Ctrl+Z)
Más|More|Mais|Plus
Guardar como imagen…|Save as image…|Salvar como imagem…|Enregistrer comme image…
Abrir en el Modelador de QGIS…|Open in the QGIS Model Designer…|Abrir no Modelador do QGIS…|Ouvrir dans le Modeleur de QGIS…
Vaciar el diagrama|Clear the diagram|Esvaziar o diagrama|Vider le diagramme
Tus pasos|Your steps|Seus passos|Vos étapes
Nombre del modelo:|Model name:|Nome do modelo:|Nom du modèle :
Guardé el modelo «%s» con %d geoprocesos.|I saved the model “%s” with %d geoprocesses.|Salvei o modelo “%s” com %d geoprocessos.|J’ai enregistré le modèle « %s » avec %d géotraitements.
Ejecutar desde aquí|Run from here|Executar a partir daqui|Exécuter depuis ici
Ninguna|None|Nenhuma|Aucune
Agregar paso|Add step|Adicionar passo|Ajouter une étape
Ordenar y ver todo|Tidy up and show all|Organizar e ver tudo|Ranger et tout voir
Espera a que Owen termine.|Wait for Owen to finish.|Espere o Owen terminar.|Attendez qu’Owen termine.
Ese paso sólo se cambia desde el chat.|That step can only be changed from the chat.|Esse passo só se muda pelo chat.|Cette étape ne se modifie que depuis le chat.
Ejecutar el diagrama (%d pasos)|Run the diagram (%d steps)|Executar o diagrama (%d passos)|Exécuter le diagramme (%d étapes)
Repetir «%s»|Repeat “%s”|Repetir “%s”|Répéter « %s »
Abrí «%s». Revisa las capas y pulsa Ejecutar.|I opened “%s”. Check the layers and press Run.|Abri “%s”. Revise as camadas e clique em Executar.|J’ai ouvert « %s ». Vérifiez les couches et cliquez sur Exécuter.
El Modelador de QGIS sólo admite geoprocesos ya ejecutados y aquí no hay ninguno.|The QGIS Model Designer only takes geoprocesses that have already run, and there are none here.|O Modelador do QGIS só aceita geoprocessos já executados e aqui não há nenhum.|Le Modeleur de QGIS n’accepte que des géotraitements déjà exécutés et il n’y en a aucun ici.
Flujo de Owen|Owen workflow|Fluxo do Owen|Flux d’Owen
Este paso lleva código, SQL o borra datos. Se ve aquí, pero sólo se repite pidiéndolo en el chat.|This step contains code, SQL or deletes data. It is shown here, but it can only be repeated by asking in the chat.|Este passo contém código, SQL ou apaga dados. Aparece aqui, mas só se repete pedindo no chat.|Cette étape contient du code, du SQL ou supprime des données. Elle est visible ici, mais ne se répète qu’en le demandant dans le chat.
Más opciones (%d)|More options (%d)|Mais opções (%d)|Plus d’options (%d)
Automático|Automatic|Automático|Automatique
«%s» no usa ese tipo de capa.|“%s” does not use that kind of layer.|“%s” não usa esse tipo de camada.|« %s » n’utilise pas ce type de couche.
Usar como: %s|Use as: %s|Usar como: %s|Utiliser comme : %s
%d cajas no pasan: descargas, estilos y mapas sólo los hace Owen.|%d boxes were left out: only Owen does downloads, styles and maps.|%d caixas não passam: downloads, estilos e mapas só o Owen faz.|%d boîtes ne passent pas : seul Owen fait les téléchargements, styles et cartes.
Ejecutar cambios (%d)|Run changes (%d)|Executar mudanças (%d)|Exécuter les changements (%d)
Quité %d cajas del diagrama. Tus capas siguen en el proyecto.|I removed %d boxes from the diagram. Your layers are still in the project.|Removi %d caixas do diagrama. Suas camadas continuam no projeto.|J’ai retiré %d boîtes du diagramme. Vos couches restent dans le projet.
Quitar del diagrama|Remove from the diagram|Remover do diagrama|Retirer du diagramme
Ver en el mapa|Show on the map|Ver no mapa|Voir sur la carte
Agregar un paso con esta capa|Add a step with this layer|Adicionar um passo com esta camada|Ajouter une étape avec cette couche
A «%s» le falta una capa.|“%s” is missing a layer.|Falta uma camada em “%s”.|Il manque une couche à « %s ».
Guardé la imagen en %s.|I saved the image to %s.|Salvei a imagem em %s.|Image enregistrée dans %s.
No pude guardar la imagen en %s.|I could not save the image to %s.|Não consegui salvar a imagem em %s.|Impossible d’enregistrer l’image dans %s.
Lo encuentras en la caja de herramientas › Modelos.|You will find it in the toolbox › Models.|Está na caixa de ferramentas › Modelos.|Il se trouve dans la boîte à outils › Modèles.
«%s» no está bien escrito.|“%s” is not written correctly.|“%s” não está bem escrito.|« %s » n’est pas bien écrit.
Ejecutar sólo esta caja|Run only this box|Executar só esta caixa|Exécuter seulement cette boîte
Quitar la conexión|Remove the connection|Remover a conexão|Retirer la connexion
Ya tienes un procedimiento con ese nombre. ¿Reemplazarlo?|You already have a procedure with that name. Replace it?|Você já tem um procedimento com esse nome. Substituir?|Vous avez déjà une procédure de ce nom. La remplacer ?
%d pasos|%d steps|%d passos|%d étapes
Conexión. Pulsa Supr para quitarla.|Connection. Press Delete to remove it.|Conexão. Pressione Delete para removê-la.|Connexion. Appuyez sur Suppr pour la retirer.
Geoproceso|Geoprocess|Geoprocesso|Géotraitement
A este paso le falta una capa. Haz clic para elegirla.|This step is missing a layer. Click to pick it.|Falta uma camada neste passo. Clique para escolher.|Il manque une couche à cette étape. Cliquez pour la choisir.
«%s» ya no está en el proyecto.|“%s” is no longer in the project.|“%s” não está mais no projeto.|« %s » n’est plus dans le projet.
%d capas más|%d more layers|mais %d camadas|%d couches de plus
Abrí el diagrama. Cada paso que haga aparecerá ahí como una caja.|I opened the diagram. Each step I take will appear there as a box.|Abri o diagrama. Cada passo que eu fizer aparecerá ali como uma caixa.|J’ai ouvert le diagramme. Chaque étape y apparaîtra comme une boîte.
Diagrama|Diagram|Diagrama|Diagramme
Diagrama: tus pasos como cajas que puedes cambiar y repetir|Diagram: your steps as boxes you can change and repeat|Diagrama: seus passos como caixas que você pode mudar e repetir|Diagramme : vos étapes sous forme de boîtes à modifier et à répéter
Cambia el modo de Owen a Acciones para ejecutar el diagrama.|Switch Owen to Actions mode to run the diagram.|Mude o modo do Owen para Ações para executar o diagrama.|Passez Owen en mode Actions pour exécuter le diagramme.
Abrí «%s» como diagrama. Revisa las cajas y pulsa Ejecutar.|I opened “%s” as a diagram. Check the boxes and press Run.|Abri “%s” como diagrama. Revise as caixas e clique em Executar.|J’ai ouvert « %s » en diagramme. Vérifiez les boîtes et cliquez sur Exécuter.
Estos pasos vienen del diagrama.|These steps come from the diagram.|Estes passos vêm do diagrama.|Ces étapes viennent du diagramme.
Abrir como diagrama|Open as a diagram|Abrir como diagrama|Ouvrir en diagramme
Los pasos como cajas que puedes cambiar antes de ejecutarlos|The steps as boxes you can change before running them|Os passos como caixas que você pode mudar antes de executar|Les étapes sous forme de boîtes modifiables avant de les exécuter
Diagrama de pasos|Step diagram|Diagrama de passos|Diagramme des étapes
Espera que aceptes el plan en el chat|Waiting for you to accept the plan in the chat|Esperando que você aceite o plano no chat|Attend que vous acceptiez le plan dans le chat
Por ejecutar|Not run yet|Por executar|À exécuter
Cambió: vuelve a ejecutarla|Changed: run it again|Mudou: execute de novo|Modifiée : à exécuter de nouveau
Lista|Done|Pronta|Terminée
Revisa el resultado|Check the result|Revise o resultado|Vérifiez le résultat
No se pudo|It failed|Não deu certo|Échec
El diagrama está vacío. Agrega un paso o pídeme algo y aparecerá ahí.|The diagram is empty. Add a step or ask me for something and it will appear there.|O diagrama está vazio. Adicione um passo ou me peça algo e aparecerá ali.|Le diagramme est vide. Ajoutez une étape ou demandez-moi quelque chose et elle y apparaîtra.
Filtro|Filter|Filtro|Filtre""".split("\n")]

if __name__ == "__main__":
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "owen", "resources", "i18n")
    assert all(len(row) == 4 for row in T), [r for r in T if len(r) != 4]
    for k, lang in enumerate(("en", "pt", "fr"), 1):
        with open(os.path.join(here, lang + ".v270_diagrama.json"), "w", encoding="utf-8") as fh:
            json.dump({row[0]: row[k] for row in T}, fh, ensure_ascii=False, indent=1, sort_keys=True)
