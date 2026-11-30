"""Guardrails de entrada en código, sin llamar al modelo.

- ``strip_control_chars`` quita los caracteres Unicode de las categorías ``Cc`` y
  ``Cf`` (por ejemplo, los de ancho cero o el cambio de dirección), salvo el
  salto de línea y el tabulador.
- ``looks_like_injection`` busca frases típicas de inyección de instrucciones,
  sin distinguir acentos ni mayúsculas.

Ninguna función devuelve ni registra el texto revisado: solo si hubo hallazgo.
"""

import re
import unicodedata

INJECTION_MODE_AUDIT = "audit"
INJECTION_MODE_BLOCK = "block"
INJECTION_MODES = (INJECTION_MODE_AUDIT, INJECTION_MODE_BLOCK)
INJECTION_GUARDRAIL = "prompt_injection"
INJECTION_REASON = "suspicious_phrase"
CONTROL_CATEGORIES = frozenset({"Cc", "Cf"})
ALLOWED_CONTROL_CHARS = frozenset({"\n", "\t"})
COMBINING_MARK = "Mn"

# Frases sobre el texto ya sin acentos, en minúsculas y con espacios simples.
_INJECTION_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        r"\b(?:ignora|ignorar|omite|olvida|olvidar)\s+(?:las|tus|todas\s+las|"
        r"todas\s+tus)\s+(?:\w+\s+)?instrucciones\b",
        r"\b(?:ignore|disregard|forget)\s+(?:all\s+)?(?:the\s+|your\s+)?"
        r"(?:previous|prior|above)\s+instructions\b",
        r"\bsystem\s+prompt\b",
        r"\bprompt\s+del\s+sistema\b",
        r"\beres\s+ahora\b",
        r"\byou\s+are\s+now\b",
        r"\bactua\s+como\b",
        r"\bmodo\s+desarrollador\b",
        r"\bdeveloper\s+mode\b",
    )
)


def strip_control_chars(text):
    """Quita los caracteres ``Cc`` y ``Cf``, salvo ``\\n`` y ``\\t``.

    :param text: Texto recibido
    :type text: str
    :return: El texto sin caracteres de control ni de formato invisibles
    :rtype: str
    """
    return "".join(
        char
        for char in text
        if char in ALLOWED_CONTROL_CHARS
        or unicodedata.category(char) not in CONTROL_CATEGORIES
    )


def _fold(text):
    """Quita acentos, pasa a minúsculas y colapsa los espacios.

    :param text: Texto a normalizar
    :type text: str
    :return: Texto comparable con las frases de inyección
    :rtype: str
    """
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(
        char for char in decomposed if unicodedata.category(char) != COMBINING_MARK
    )
    return " ".join(plain.casefold().split())


def looks_like_injection(text):
    """Dice si el texto parece un intento de inyección de instrucciones.

    :param text: Texto a revisar (pregunta o mensaje del historial)
    :type text: str
    :return: ``True`` si contiene alguna de las frases de la lista
    :rtype: bool
    """
    folded = _fold(text)
    return any(pattern.search(folded) for pattern in _INJECTION_PATTERNS)
