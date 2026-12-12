"""Detección simple del idioma de un mensaje (español, inglés, portugués o francés) con palabras frecuentes.

Sin dependencias. Devuelve None si el texto es muy corto o ambiguo (p. ej. «sí», «ok», nombres de capas).
"""

import re
import unicodedata

_WORDS = {
    "es": "el la los las de del que y en un una por para con no se su al lo como pero sus le ya o este esta "
          "hay muy cuando donde quiero puedes haz dame pon capa capas mapa cuantos cuantas cual como "
          "pinta agrega quita crea calcula muestra selecciona abre guarda exporta cambia necesito favor "
          "tambien despues ahora todos todas cada sobre entre hasta desde estos estas eso esto ese esa "
          "mas menos tiene tengo hacer hace son esta estan es exporta calcula pinta agrega crea borra "
          "escuelas municipios estados carreteras rios poblacion campo campos tabla leyenda colores "
          "rojo verde azul amarillo cuantas escuelas hay podrias podria pintar poner hazme ayudame dime "
          "quitar agregar crear mostrar cambiar usar mi mis".split(),
    "en": "the of and to in a is that for it with as on be at by this are or from an which have has not "
          "but what all can if will my your please make show add remove create calculate select open save "
          "export change paint color layer layers map how many much where when each between into than "
          "do does i want need using use these those there their them then also only schools states roads "
          "rivers population field fields table legend red green blue yellow delete merge clip "
          "draw count find buffer label labels style".split(),
    "pt": "o a os as de do da dos das que e em um uma por para com nao se seu sua ao como mas ja ou este esta "
          "isso isto voce quero pode faca mostre adicione remova crie calcule selecione abra salve exporte "
          "mude pinte camada camadas mapa quantos quantas qual onde quando cada entre ate desde tambem "
          "depois agora todos todas mais menos tem tenho fazer sao estao no na nos nas pelo pela escolas "
          "estradas rios populacao tabela legenda vermelho verde azul amarelo calcule exporte".split(),
    "fr": "le la les de des du que et en un une par pour avec ne pas se sur au aux comme mais ou ce cette "
          "ces il elle est sont je veux peux fais montre ajoute supprime cree calcule selectionne ouvre "
          "enregistre exporte change couche couches carte combien quel quelle ou quand chaque entre "
          "jusqu depuis aussi apres maintenant tous toutes plus moins avoir faire dans qui vous ecoles "
          "communes routes rivieres population champ champs tableau legende rouge vert bleu jaune colorie "
          "peins rends couleur mexique etats pourrais peux tu en".split(),
}
_SETS = {k: set(v) for k, v in _WORDS.items()}
# Rasgos casi exclusivos de cada idioma (pesan más).
_MARKS = {
    "es": re.compile(r"\b(?:el|los|del|hay|pero|muy|quiero|puedes|haz|pon|dame|esta|estan|tambien|despues)\b|ñ|¿|¡"),
    "en": re.compile(r"\b(?:the|and|of|is|are|with|please|what|which|how|show|make|layer|i|you|want)\b"),
    "pt": re.compile(r"\b(?:nao|não|voce|você|camada|tambem|depois|isso|faca|mostre|adicione|ao|pelo|pela|sao|estao)\b|ã|õ|ç"),
    "fr": re.compile(r"\b(?:les|des|du|est|sont|avec|une|je|vous|couche|carte|combien|ajoute|supprime|dans|qui)\b|"
                     r"è|ê|à|ù|ç|œ"),
}


def _plain(text):
    t = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def detect(text, default=None, prefer=None):
    """Idioma del texto. Con `prefer` (el de la interfaz o el de la conversación), sólo cambia a otro idioma
    si este gana con claridad: «podrías pintar a México de azul» sigue en español aunque se parezca al
    portugués."""
    if not text:
        return default
    raw = text.lower()
    # Quita nombres entre comillas, rutas, ids y código: no dicen el idioma.
    raw = re.sub(r"['\"«“].*?['\"»”]|\[[^\]]*\]|`[^`]*`|[a-zA-Z]:[\\/]\S*|/\S+", " ", raw)
    raw = re.sub(r"\b\w*\d\w*\b", " ", raw)     # claves y códigos (H13A11, EPSG:6372, 2x3): tampoco
    words = re.findall(r"[a-záéíóúüñãõâêôçàèùœ]+", raw)
    if len(words) < 2:
        return default
    plain = [_plain(w) for w in words]
    score = {}
    joined = " ".join(plain)
    for code, vocab in _SETS.items():
        s = sum(1 for w in plain if w in vocab)
        s += 2 * len(_MARKS[code].findall(raw if code in ("es", "pt", "fr") else joined))
        score[code] = s
    best = max(score, key=score.get)
    ranked = sorted(score.values(), reverse=True)
    if prefer in score and best != prefer and score[prefer] >= score[best] - 1:
        return prefer
    if ranked[0] < 1 or ranked[0] == ranked[1] or (ranked[0] < 2 and len(words) > 4):
        return default
    return best
