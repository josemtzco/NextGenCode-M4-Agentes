"""Detección y redacción de datos personales (PII), sin llamar al modelo.

Detecta siete tipos y reemplaza cada valor por su etiqueta. Se buscan en este
orden, para que un número no se cuente dos veces: ``clabe``, ``card``, ``curp``,
``rfc``, ``nss``, ``phone`` y ``email``.

- Los números no cuentan si forman parte de un número más largo.
- ``card`` debe pasar Luhn y ``clabe`` su dígito de control.
- ``curp`` y ``rfc`` deben tener una fecha ``AAMMDD`` posible.
- Un id ``EMP-0004`` nunca es PII: tiene solo cuatro dígitos.

El resultado nunca guarda los valores encontrados: solo el texto ya redactado,
los tipos y los conteos. Así el log, la traza y la auditoría pueden usarlo sin
riesgo de escribir un dato personal.
"""

import re
from typing import NamedTuple

PII_MODE_REDACT = "redact"
PII_MODE_BLOCK = "block"
PII_MODES = (PII_MODE_REDACT, PII_MODE_BLOCK)
ISSUE_PII_REDACTED = "pii_redacted"
WHERE_INPUT = "input"
WHERE_OUTPUT = "output"

LABELS = {
    "clabe": "[CLABE]",
    "card": "[TARJETA]",
    "curp": "[CURP]",
    "rfc": "[RFC]",
    "nss": "[NSS]",
    "phone": "[TELEFONO]",
    "email": "[EMAIL]",
}
CARD_MIN_DIGITS = 13
CARD_MAX_DIGITS = 19
PHONE_DIGITS = 10
CLABE_WEIGHTS = (3, 7, 1)
DECIMAL_BASE = 10
MAX_MONTH = 12
MAX_DAY = 31

# Sin ``\d`` para no aceptar dígitos de otros alfabetos.
_DIGIT = "[0-9]"
_NO_DIGIT_BEFORE = r"(?<![0-9])"
_NO_DIGIT_AFTER = r"(?![0-9])"
_NO_ALNUM_BEFORE = r"(?<![A-Za-z0-9&Ññ])"
_NO_ALNUM_AFTER = r"(?![A-Za-z0-9Ññ])"

_PATTERNS = {
    "clabe": re.compile(rf"{_NO_DIGIT_BEFORE}{_DIGIT}{{18}}{_NO_DIGIT_AFTER}"),
    "card": re.compile(
        rf"{_NO_DIGIT_BEFORE}{_DIGIT}(?:[ -]?{_DIGIT}){{12,18}}{_NO_DIGIT_AFTER}"
    ),
    # 4 letras, fecha, sexo, estado, 3 consonantes, homoclave y verificador.
    "curp": re.compile(
        rf"{_NO_ALNUM_BEFORE}[A-Z]{{4}}(?P<date>{_DIGIT}{{6}})[HMX][A-Z]{{2}}"
        rf"[B-DF-HJ-NP-TV-Z]{{3}}[A-Z0-9]{_DIGIT}{_NO_ALNUM_AFTER}",
        re.IGNORECASE,
    ),
    # Persona física: 4 letras; persona moral: 3. Después fecha y homoclave.
    "rfc": re.compile(
        rf"{_NO_ALNUM_BEFORE}[A-Z&Ñ]{{3,4}}(?P<date>{_DIGIT}{{6}})"
        rf"[A-Z0-9]{{3}}{_NO_ALNUM_AFTER}",
        re.IGNORECASE,
    ),
    "nss": re.compile(rf"{_NO_DIGIT_BEFORE}{_DIGIT}{{11}}{_NO_DIGIT_AFTER}"),
    # México: 10 dígitos con +52 opcional, espacios, guiones o paréntesis.
    "phone": re.compile(
        r"(?<![\w+])(?:\+52[\s-]*)?"
        rf"(?P<local>(?:\({_DIGIT}{{2,3}}\)|{_DIGIT}{{2,3}})[\s-]*"
        rf"{_DIGIT}{{3,4}}[\s-]*{_DIGIT}{{4}}){_NO_DIGIT_AFTER}"
    ),
    "email": re.compile(
        r"(?<![\w.+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*"
        r"\.[A-Za-z]{2,}"
    ),
}
DETECTION_ORDER = tuple(_PATTERNS)


class PiiResult(NamedTuple):
    """Resultado de redactar un texto.

    :param text: Texto con cada valor reemplazado por su etiqueta
    :type text: str
    :param types: Tipos encontrados, ordenados y sin repetir
    :type types: list
    :param count: Cuántos valores se reemplazaron
    :type count: int
    :param counts: Cuántos valores de cada tipo, con el tipo como llave
    :type counts: dict
    """

    text: str
    types: list
    count: int
    counts: dict


def _digits(text):
    """Deja solo los dígitos de un texto.

    :param text: Texto con dígitos y separadores
    :type text: str
    :return: Los dígitos, en orden
    :rtype: str
    """
    return "".join(char for char in text if char.isascii() and char.isdigit())


def passes_luhn(digits):
    """Dice si un número pasa el algoritmo de Luhn.

    :param digits: Solo dígitos
    :type digits: str
    :return: ``True`` si la suma de Luhn es múltiplo de 10
    :rtype: bool
    """
    total = 0
    for position, char in enumerate(reversed(digits)):
        value = int(char)
        if position % 2 == 1:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % DECIMAL_BASE == 0


def valid_clabe(digits):
    """Dice si 18 dígitos forman una CLABE con dígito de control válido.

    Pesos 3, 7, 1 sobre los primeros 17 dígitos, cada producto módulo 10; el
    control es ``(10 - suma % 10) % 10``.

    :param digits: Solo dígitos
    :type digits: str
    :return: ``True`` si el último dígito es el control correcto
    :rtype: bool
    """
    total = sum(
        int(char) * CLABE_WEIGHTS[index % len(CLABE_WEIGHTS)] % DECIMAL_BASE
        for index, char in enumerate(digits[:-1])
    )
    control = (DECIMAL_BASE - total % DECIMAL_BASE) % DECIMAL_BASE
    return int(digits[-1]) == control


def _plausible_date(yymmdd):
    """Dice si seis dígitos pueden ser una fecha ``AAMMDD``.

    :param yymmdd: Seis dígitos
    :type yymmdd: str
    :return: ``True`` si el mes va de 1 a 12 y el día de 1 a 31
    :rtype: bool
    """
    month, day = int(yymmdd[2:4]), int(yymmdd[4:6])
    return 1 <= month <= MAX_MONTH and 1 <= day <= MAX_DAY


def _is_valid(kind, match):
    """Aplica la comprobación propia de cada tipo a un candidato.

    :param kind: Tipo de dato
    :type kind: str
    :param match: Coincidencia de la expresión del tipo
    :type match: re.Match
    :return: ``True`` si el candidato sí es de ese tipo
    :rtype: bool
    """
    if kind == "clabe":
        return valid_clabe(match.group(0))
    if kind == "card":
        digits = _digits(match.group(0))
        return CARD_MIN_DIGITS <= len(digits) <= CARD_MAX_DIGITS and passes_luhn(
            digits
        )
    if kind in ("curp", "rfc"):
        return _plausible_date(match.group("date"))
    if kind == "phone":
        return len(_digits(match.group("local"))) == PHONE_DIGITS
    return True


def redact_pii(text):
    """Reemplaza los datos personales del texto por su etiqueta.

    :param text: Texto a revisar
    :type text: str
    :return: Texto redactado, tipos ordenados y únicos, total y conteo por tipo
    :rtype: PiiResult
    """
    counts = {}
    for kind in DETECTION_ORDER:

        def replace(match, kind=kind):
            """Cambia el candidato por la etiqueta si pasa su comprobación."""
            if not _is_valid(kind, match):
                return match.group(0)
            counts[kind] = counts.get(kind, 0) + 1
            return LABELS[kind]

        text = _PATTERNS[kind].sub(replace, text)
    return PiiResult(text, sorted(counts), sum(counts.values()), counts)


def merge_results(results):
    """Junta los conteos de varios textos (la pregunta y cada mensaje).

    :param results: Resultado de cada texto
    :type results: collections.abc.Iterable
    :return: Tipos ordenados y únicos, total y conteo por tipo; ``text`` vacío
    :rtype: PiiResult
    """
    counts = {}
    for result in results:
        for kind, amount in result.counts.items():
            counts[kind] = counts.get(kind, 0) + amount
    return PiiResult("", sorted(counts), sum(counts.values()), counts)


def output_check(on_detected):
    """Arma la revisión de PII de la respuesta para el revisor.

    :param on_detected: Recibe el ``PiiResult`` cuando la respuesta tenía PII
        (por ejemplo, para emitir la auditoría); nunca recibe el valor
    :type on_detected: collections.abc.Callable
    :return: Función ``check(answer)`` que devuelve ``(respuesta, issue)``; el
        issue es ``pii_redacted`` o ``None``
    :rtype: collections.abc.Callable
    """

    def check(answer):
        """Redacta la respuesta y dice si tuvo que hacerlo."""
        result = redact_pii(answer)
        if not result.count:
            return answer, None
        on_detected(result)
        return result.text, ISSUE_PII_REDACTED

    return check
