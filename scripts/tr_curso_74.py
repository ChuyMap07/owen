"""Traducciones de la 2.71.6: un solo Owen con los layouts en pestañas. Escribe owen/resources/i18n/{en,pt,fr}.v2716_un_owen.json."""
import json
import os

T = [tuple(p.strip() for p in row.split("|")) for row in """\
Trabaja en: Layout «%s»|Working on: Layout “%s”|Trabalha em: Layout “%s”|Travaille sur : mise en page « %s »
Trabaja en: Mapa «%s»|Working on: Map “%s”|Trabalha em: Mapa “%s”|Travaille sur : carte « %s »
Owen trabaja en la pestaña que estás viendo. Cambia de pestaña para pedir algo en otro mapa o layout.|Owen works on the tab you are viewing. Switch tabs to ask for something in another map or layout.|O Owen trabalha na aba que você está vendo. Mude de aba para pedir algo em outro mapa ou layout.|Owen travaille sur l'onglet affiché. Changez d'onglet pour demander quelque chose dans une autre carte ou mise en page.
Volver a la ventana principal|Return to the main window|Voltar à janela principal|Revenir à la fenêtre principale""".split("\n")]
T = [tuple(p.replace("\\n", "\n") for p in row) for row in T]

if __name__ == "__main__":
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "owen", "resources", "i18n")
    assert all(len(row) == 4 for row in T), [r for r in T if len(r) != 4]
    for k, lang in enumerate(("en", "pt", "fr"), 1):
        with open(os.path.join(here, lang + ".v2716_un_owen.json"), "w", encoding="utf-8") as fh:
            json.dump({row[0]: row[k] for row in T}, fh, ensure_ascii=False, indent=1, sort_keys=True)
