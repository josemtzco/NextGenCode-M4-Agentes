"""Enrutador por regla en código: elige el modelo barato o el capaz por pregunta."""

from typing import NamedTuple

from app.directory import normalize_text

ROUTE_KEYWORDS = ("compara", "resume", "explica", "por que", "analiza", "todos")
REASON_ROUTING_DISABLED = "routing_disabled"
REASON_LONG_QUESTION = "long_question"
REASON_KEYWORD_PREFIX = "keyword:"
REASON_SIMPLE = "simple"


class Route(NamedTuple):
    """Modelo elegido y motivo.

    :param model: Nombre del modelo elegido
    :type model: str
    :param reason: Motivo de la elección (``simple``, ``long_question``,
        ``routing_disabled`` o ``keyword:<palabra>``)
    :type reason: str
    """

    model: str
    reason: str


def route(question, config):
    """Elige el modelo para una pregunta.

    Las palabras clave se buscan como subcadena, sin mayúsculas ni acentos.

    :param question: Pregunta de la persona
    :type question: str
    :param config: Configuración con ``routing``, ``router_max_chars``,
        ``model_small`` y ``model_large``
    :type config: app.config.Config
    :return: Modelo elegido y motivo
    :rtype: Route
    """
    if not config.routing:
        return Route(config.model_large, REASON_ROUTING_DISABLED)
    if len(question) > config.router_max_chars:
        return Route(config.model_large, REASON_LONG_QUESTION)
    normalized = normalize_text(question)
    for keyword in ROUTE_KEYWORDS:
        if keyword in normalized:
            return Route(config.model_large, REASON_KEYWORD_PREFIX + keyword)
    return Route(config.model_small, REASON_SIMPLE)
