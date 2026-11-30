"""Guardrails de entrada de ``POST /ask`` y auditoría unificada.

``screen_input`` corre antes de la caché y de cualquier modelo, en este orden:

1. Quita los caracteres ``Cc`` y ``Cf`` (salvo ``\\n`` y ``\\t``) de la pregunta
   y del historial. Si la pregunta queda vacía: ``422``.
2. Detecta y redacta datos personales. Con ``PII_MODE=block``: ``422``.
3. Busca inyección de instrucciones. Con ``INJECTION_MODE=block``: ``422``.

``Auditor`` escribe los eventos ``audit``: todos llevan ``action`` y ``client``
(``null`` si no se conoce) y nunca una clave, el texto ni un dato personal.
"""

from typing import NamedTuple

from fastapi import HTTPException

from app.guardrails import (
    INJECTION_GUARDRAIL,
    INJECTION_MODE_BLOCK,
    INJECTION_REASON,
    looks_like_injection,
    strip_control_chars,
)
from app.pii import PII_MODE_BLOCK, WHERE_INPUT, merge_results, redact_pii

AUDIT_EVENT = "audit"
VALIDATION_STATUS = 422
EMPTY_QUESTION_DETAIL = "question must not be empty"
PII_BLOCKED_DETAIL = "personal data not allowed"
GUARDRAIL_BLOCKED_DETAIL = "request blocked by guardrail"


class Auditor:
    """Escribe los eventos ``audit`` de una petición, siempre con ``client``.

    :param logger: Logger JSON
    :type logger: app.observability.JsonLogger
    :param request_id: Id de la petición (``None`` fuera de una petición)
    :type request_id: str or None
    :param client: Nombre del cliente autenticado (nunca su clave)
    :type client: str or None
    :param metrics: Métricas del proceso; si se da, cada detección de PII suma
        sus conteos por tipo a ``pii_detections``
    :type metrics: app.observability.Metrics or None
    """

    def __init__(self, logger, request_id, client, metrics=None):
        self._logger = logger
        self._request_id = request_id
        self._client = client
        self._metrics = metrics

    def emit(self, action, **fields):
        """Escribe un ``audit`` con su acción y sus campos propios.

        :param action: Acción de la tabla del punto 2.5 de la spec
        :type action: str
        :param fields: Campos propios; nunca texto, claves ni datos personales
        :type fields: object
        """
        self._logger.emit(
            AUDIT_EVENT,
            self._request_id,
            action=action,
            client=self._client,
            **fields,
        )

    def pii_detected(self, where, result):
        """Audita una detección de PII: dónde, qué tipos y cuántos.

        :param where: ``input`` u ``output``
        :type where: str
        :param result: Resultado de la redacción (solo se usan tipos y total)
        :type result: app.pii.PiiResult
        """
        self.emit(
            "pii_detected",
            where=where,
            types=list(result.types),
            count=result.count,
        )
        if self._metrics is not None:
            self._metrics.add_pii(result.counts)


class ScreenedInput(NamedTuple):
    """Entrada ya limpia y redactada.

    :param question: Pregunta sin caracteres de control y redactada
    :type question: str
    :param contents: Texto de cada mensaje del historial, en orden, igual tratado
    :type contents: list
    :param had_pii: ``True`` si la pregunta o el historial tenían PII
    :type had_pii: bool
    """

    question: str
    contents: list
    had_pii: bool


def _reject(detail):
    """Arma el ``422`` de un guardrail, con un texto fijo.

    :param detail: Texto fijo de ``detail``
    :type detail: str
    :return: Excepción lista para lanzar
    :rtype: fastapi.HTTPException
    """
    return HTTPException(status_code=VALIDATION_STATUS, detail=detail)


def screen_input(config, question, contents, auditor):
    """Aplica los guardrails de entrada a la pregunta y al historial.

    :param config: Configuración con ``PII_MODE`` e ``INJECTION_MODE``
    :type config: app.config.Config
    :param question: Pregunta recibida
    :type question: str
    :param contents: Texto de cada mensaje del historial
    :type contents: list
    :param auditor: Auditoría de la petición
    :type auditor: Auditor
    :return: Pregunta e historial limpios y redactados, y si hubo PII
    :rtype: ScreenedInput
    :raises fastapi.HTTPException: Con ``422`` si la pregunta queda vacía, si
        hay PII con ``PII_MODE=block`` o inyección con ``INJECTION_MODE=block``
    """
    question = strip_control_chars(question)
    if not question.strip():
        raise _reject(EMPTY_QUESTION_DETAIL)
    contents = [strip_control_chars(text) for text in contents]
    results = [redact_pii(text) for text in (question, *contents)]
    found = merge_results(results)
    if found.count:
        auditor.pii_detected(WHERE_INPUT, found)
        if config.pii_mode == PII_MODE_BLOCK:
            raise _reject(PII_BLOCKED_DETAIL)
    if any(looks_like_injection(text) for text in (question, *contents)):
        enforced = config.injection_mode == INJECTION_MODE_BLOCK
        auditor.emit(
            "guardrail_blocked",
            guardrail=INJECTION_GUARDRAIL,
            enforced=enforced,
            reason=INJECTION_REASON,
        )
        if enforced:
            raise _reject(GUARDRAIL_BLOCKED_DETAIL)
    return ScreenedInput(
        results[0].text, [result.text for result in results[1:]], found.count > 0
    )


def audit_startup(logger, config):
    """Escribe el ``audit`` de arranque, que no pertenece a ninguna petición.

    Lleva cuántos clientes hay, nunca sus nombres ni sus claves.

    :param logger: Logger JSON
    :type logger: app.observability.JsonLogger
    :param config: Configuración ya validada
    :type config: app.config.Config
    """
    Auditor(logger, None, None).emit(
        "startup",
        environment=config.environment,
        model_provider=config.model_provider,
        multi_agent=config.multi_agent,
        pii_mode=config.pii_mode,
        injection_mode=config.injection_mode,
        clients=len(config.api_keys),
    )
