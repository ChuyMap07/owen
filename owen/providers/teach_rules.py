"""Reglas del modo clase (A3): «activa el modo clase», «desactiva el modo clase», «¿cómo lo hago a mano?»,
«explícame lo que hiciste». Entiende es/en/pt/fr directamente (texto ya sin acentos)."""

import re

_MODE = r"(?:\bmod[oe]\s+(?:de\s+)?(?:clase|class|classroom|aula|classe|profesor|profe|docente|ensenanza|teacher|teaching|" \
        r"enseignement|professeur|ensino)\b|\b(?:class|classroom|teacher|teaching|lesson)\s+mode\b)"
_OFF = re.compile(r"\b(?:desactiva\w*|apaga\w*|quita\w*|salte|sal|sali\w*|deja\w*|termina\w*|turn off|switch off|"
                  r"disable\w*|deactivate\w*|stop|exit|leave|desativ\w*|deslig\w*|sai\w*|desactive\w*|desactiver|"
                  r"eteins|quitte\w*|arrete\w*|sans)\b.{0,25}" + _MODE)
_ON = re.compile(r"\b(?:activa\w*|enciende|prende|pon|ponte|usa|entra|cambia|turn on|switch on|switch to|enable\w*|"
                 r"activate\w*|use|start|go|ativ\w*|lig\w*|entre|active\w*|activer|allume\w*|passe\w*|mets|utilise\w*)"
                 r"\b.{0,25}" + _MODE + r"|^(?:el\s+|the\s+|o\s+|le\s+)?(?:" + _MODE + r")\s*(?:on|si|sim|oui)?\W*$")
_EXPLAIN = re.compile(
    r"\bcomo (?:lo |la |eso |esto )?(?:hago|hare|haria|hacer|haces|hiciste|puedo hacer)(?: eso| esto| yo)? "
    r"(?:a mano|manualmente|yo mism[oa]|por mi cuenta|sin owen|sin ti|en qgis)\b|"
    r"\bpasos para hacerlo (?:a mano|yo|manualmente|en qgis)\b|"
    r"\bexplica\w* (?:lo que hiciste|que hiciste|como lo hiciste|los pasos(?: que (?:hiciste|seguiste))?|"
    r"paso a paso(?: lo que hiciste)?|cada paso)\b|"
    r"^\W*(?:y )?(?:que|como lo) hiciste\W*$|\bpor que hiciste (?:eso|esos pasos|esto)\b|"
    r"\bhow (?:do|can|would|could) i do (?:it|this|that)(?: myself)? (?:by hand|manually|myself|in qgis|without you)\b|"
    r"\bexplain (?:what you did|the steps|how you did it|each step|step by step)\b|^\W*what did you do\W*$|"
    r"\bcomo (?:eu )?(?:faco|faria|fazer) (?:isso|isto)? ?(?:a mao|manualmente|sozinh[oa]|no qgis)\b|"
    r"\bexpliqu\w* (?:o que (?:voce )?fez|os passos|como (?:voce )?fez|passo a passo)\b|^\W*o que (?:voce )?fez\W*$|"
    r"\bcomment (?:je )?(?:le |la )?(?:fais|ferais|faire)(?:-je)? ?(?:ca|cela)? (?:a la main|manuellement|moi-meme|"
    r"moi meme|dans qgis)\b|\bexpliqu\w*(?:-moi| moi)? (?:ce que tu as fait|les etapes|comment tu as fait|"
    r"etape par etape)\b|^\W*qu'?(?:est-ce que|est ce que) tu as fait\W*$")


def teach_intent(text, n, context=None):
    n = n.replace("’", "'")
    if _OFF.search(n):
        return "plan", {"message": "Desactivo el modo clase.",
                        "steps": [{"tool": "set_class_mode", "args": {"enabled": False}}]}
    if _ON.search(n):
        return "plan", {"message": "Activo el modo clase.",
                        "steps": [{"tool": "set_class_mode", "args": {"enabled": True}}]}
    if _EXPLAIN.search(n):
        return "plan", {"message": "Te explico lo que hice y cómo hacerlo a mano en QGIS.",
                        "steps": [{"tool": "explain_last_steps", "args": {}}]}
    return None


def to_spanish_phrase(text, context=None):
    from ..core.text import normalize
    found = teach_intent(text, normalize(text), context)
    if not found:
        return None
    step = found[1]["steps"][0]
    if step["tool"] == "explain_last_steps":
        return "como lo hago a mano"
    return "activa el modo clase" if step["args"].get("enabled") else "desactiva el modo clase"
