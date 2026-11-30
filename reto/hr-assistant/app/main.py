"""API web sin estado del HR Assistant.

``create_app()`` recibe sus dependencias para que las pruebas inyecten las suyas;
``app`` es la instancia que arranca ``uvicorn app.main:app``.

Cada petición lleva un ``request_id`` que vuelve en el encabezado ``X-Request-ID``
y aparece en cada línea del log JSON.

``POST /ask`` y ``GET /metrics`` exigen ``X-API-Key`` y tienen un límite de
peticiones por cliente. El nombre del cliente va al log y a la traza; la clave,
nunca.

Desde el reto, ``POST /ask`` lo responde un supervisor con dos especialistas
(``MULTI_AGENT=true``) o el agente único de la sesión 4. Cada llamada al modelo
pasa por ``ResilientModel`` y la respuesta final, por el revisor determinista.
Con ``ANSWER_CACHE_TTL_SECONDS`` mayor que 0, una pregunta repetida sin historial
ni datos personales sale de la caché de respuestas sin llamar a ningún modelo.

Antes de cualquier modelo, la pregunta y el historial pasan por los guardrails
de entrada: se quitan los caracteres de control, se redactan (o rechazan) los
datos personales y se busca inyección de instrucciones. Cada ruta protegida
exige un scope (``ask`` o ``metrics``). Los eventos ``audit`` llevan ``action``
y ``client``, nunca una clave, el texto ni un dato personal.

Cada ``POST /ask`` que pasa los guardrails es un árbol de trazas con raíz
``ask`` (``supervisor`` y ``reviewer`` como hijos), y cada agente que participa
deja su ``agent_run`` y suma a ``by_agent`` en ``/metrics``.
"""

import functools
import os
import sys
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field, field_validator

from app.agent import AgentResult
from app.answer_cache import AnswerCache, is_eligible
from app.config import load_config
from app.costs import PriceTable, window
from app.directory import Directory
from app.llm import ROLES, ModelUnavailable, build_role_models
from app.observability import (
    ERROR_BY_STATUS,
    ERROR_GUARDRAIL_BLOCKED,
    JsonLogger,
    Metrics,
    SystemClock,
)
from app.pii import WHERE_OUTPUT, output_check
from app.request_hooks import RequestHooks
from app.resilience import NamedModel, ResilientModel
from app.reviewer import REVIEWER_NAME, review_answer
from app.router import route
from app.screening import (
    GUARDRAIL_BLOCKED_DETAIL,
    Auditor,
    audit_startup,
    screen_input,
)
from app.security import SCOPE_ASK, SCOPE_METRICS, ApiKeys, RateLimiter
from app.supervisor import SingleAgentTeam, Supervisor
from app.tracing import TracedModel, build_tracer

INDEX_PATH = Path(__file__).resolve().parent / "static" / "index.html"
REQUEST_ID_HEADER = "X-Request-ID"
API_KEY_HEADER = "X-API-Key"
RETRY_AFTER_HEADER = "Retry-After"
# Scope que exige cada ruta protegida.
REQUIRED_SCOPES = {"/ask": SCOPE_ASK, "/metrics": SCOPE_METRICS}
PROTECTED_PATHS = frozenset(REQUIRED_SCOPES)
UNAUTHORIZED_STATUS = 401
UNAUTHORIZED_DETAIL = "invalid or missing API key"
AUTH_MISSING = "missing"
AUTH_INVALID = "invalid"
FORBIDDEN_STATUS = 403
FORBIDDEN_DETAIL = "forbidden"
RATE_LIMITED_STATUS = 429
RATE_LIMITED_DETAIL = "rate limit exceeded"
MAX_REQUEST_ID_CHARS = 128
INTERNAL_ERROR_STATUS = 500
INTERNAL_ERROR_DETAIL = "internal error"
MODEL_UNAVAILABLE_STATUS = 502
MODEL_UNAVAILABLE_DETAIL = "model unavailable"
CACHE_ROUTE = "cache"
# Raíz del árbol de trazas y ``agent`` del resumen ``agent_run`` de la petición.
ASK_NODE = "ask"
# Campos de ``AskResponse`` que un acierto de la caché repite tal cual.
CACHED_FIELDS = ("answer", "tools_used", "model", "route", "agents_used", "review")


class Message(BaseModel):
    """Mensaje del historial enviado por el cliente.

    :param role: ``user`` o ``assistant``
    :type role: str
    :param content: Texto del mensaje
    :type content: str
    """

    role: Literal["user", "assistant"]
    content: str


class AskRequest(BaseModel):
    """Cuerpo de ``POST /ask``.

    :param question: Pregunta de la persona; no puede estar vacía
    :type question: str
    :param history: Historial de la conversación (opcional)
    :type history: list
    """

    question: str
    history: list[Message] = Field(default_factory=list)

    @field_validator("question")
    @classmethod
    def question_not_blank(cls, value):
        """Rechaza preguntas vacías o con solo espacios.

        :param value: Pregunta recibida
        :type value: str
        :return: La misma pregunta
        :rtype: str
        :raises ValueError: Si la pregunta está vacía
        """
        if not value.strip():
            raise ValueError("question must not be empty")
        return value


class ReviewBody(BaseModel):
    """Resultado del revisor en la respuesta de ``POST /ask``.

    :param passed: ``True`` solo si no hubo ningún issue
    :type passed: bool
    :param issues: Issues encontrados (``empty``, ``truncated``, ...)
    :type issues: list
    """

    passed: bool
    issues: list[str]


class AskResponse(BaseModel):
    """Cuerpo de la respuesta de ``POST /ask``.

    Los campos de la sesión 3 (``model``, ``route``, ``cached_calls`` y
    ``cost_usd``) y los del reto (``agents_used``, ``supervisor_route`` y
    ``review``) se agregan al final, sin cambiar los anteriores.
    """

    answer: str
    steps: int
    tools_used: list[str]
    input_tokens: int
    output_tokens: int
    request_id: str
    model: str
    route: str
    cached_calls: int
    cost_usd: float
    agents_used: list[str]
    supervisor_route: str
    review: ReviewBody


def resolve_request_id(header_value):
    """Elige el id de la petición.

    Usa el del cliente si tiene entre 1 y ``MAX_REQUEST_ID_CHARS`` caracteres
    imprimibles; si no, genera un UUID4.

    :param header_value: Valor del encabezado ``X-Request-ID`` o ``None``
    :type header_value: str or None
    :return: Id de la petición
    :rtype: str
    """
    if (
        header_value
        and len(header_value) <= MAX_REQUEST_ID_CHARS
        and header_value.isprintable()
    ):
        return header_value
    return str(uuid.uuid4())


def check_limits(payload, config):
    """Valida los largos de la pregunta y del historial contra la configuración.

    :param payload: Cuerpo de ``POST /ask`` ya validado por Pydantic
    :type payload: AskRequest
    :param config: Configuración con los topes
    :type config: app.config.Config
    :raises fastapi.HTTPException: Con ``422`` si la pregunta es muy larga, si
        ``history`` tiene demasiados mensajes o si algún mensaje es muy largo
    """
    if len(payload.question) > config.max_question_chars:
        raise HTTPException(
            status_code=422,
            detail=(
                f"question must have at most {config.max_question_chars} characters"
            ),
        )
    if len(payload.history) > config.max_history_messages:
        raise HTTPException(
            status_code=422,
            detail=(
                f"history must have at most {config.max_history_messages} messages"
            ),
        )
    if any(len(item.content) > config.max_message_chars for item in payload.history):
        raise HTTPException(
            status_code=422,
            detail=(
                "each history message must have at most "
                f"{config.max_message_chars} characters"
            ),
        )


def _screen_payload(config, payload, auditor):
    """Pasa la pregunta y el historial por los guardrails de entrada.

    :param config: Configuración con ``PII_MODE`` e ``INJECTION_MODE``
    :type config: app.config.Config
    :param payload: Cuerpo de ``POST /ask``
    :type payload: AskRequest
    :param auditor: Auditoría de la petición
    :type auditor: app.screening.Auditor
    :return: Copia del cuerpo limpia y redactada, y si la entrada tenía PII
    :rtype: tuple
    :raises fastapi.HTTPException: Con ``422`` si un guardrail la rechaza
    """
    screened = screen_input(
        config, payload.question, [item.content for item in payload.history], auditor
    )
    history = [
        Message(role=item.role, content=content)
        for item, content in zip(payload.history, screened.contents)
    ]
    clean = payload.model_copy(
        update={"question": screened.question, "history": history}
    )
    return clean, screened.had_pii


def _add_access_control(application, api_keys, rate_limiter, logger):
    """Registra el middleware de clave, scope y límite de peticiones por cliente.

    Solo protege ``PROTECTED_PATHS``. Revisa en este orden: 401 (sin clave o
    inválida), 403 (falta el scope de la ruta) y 429 (pasó su límite). Una
    petición rechazada con 401 o 403 no gasta cupo. Cada rechazo deja un
    ``audit`` (``auth_failed``, ``forbidden`` o ``rate_limited``).

    Se registra antes que el de observabilidad para quedar adentro: así los
    rechazos llegan al log y llevan ``X-Request-ID``. No lee el cuerpo ni
    escribe la clave en ningún lado.

    :param application: Aplicación a la que se agrega el middleware
    :type application: fastapi.FastAPI
    :param api_keys: Claves y scopes por cliente
    :type api_keys: app.security.ApiKeys
    :param rate_limiter: Límite de peticiones por cliente
    :type rate_limiter: app.security.RateLimiter
    :param logger: Logger JSON de la auditoría
    :type logger: app.observability.JsonLogger
    """

    @application.middleware("http")
    async def control_access(request: Request, call_next):
        """Responde 401, 403 o 429 según la clave, el scope y el límite."""
        request.state.client = None
        path = request.url.path
        if path not in PROTECTED_PATHS:
            return await call_next(request)
        request_id = getattr(request.state, "request_id", None)
        candidate = request.headers.get(API_KEY_HEADER)
        client = api_keys.client_for(candidate)
        if client is None:
            Auditor(logger, request_id, None).emit(
                "auth_failed",
                reason=AUTH_INVALID if candidate else AUTH_MISSING,
                path=path,
            )
            return JSONResponse(
                status_code=UNAUTHORIZED_STATUS,
                content={"detail": UNAUTHORIZED_DETAIL},
            )
        request.state.client = client
        auditor = Auditor(logger, request_id, client)
        scope = REQUIRED_SCOPES[path]
        if not api_keys.allows(client, scope):
            auditor.emit("forbidden", path=path, scope=scope)
            return JSONResponse(
                status_code=FORBIDDEN_STATUS, content={"detail": FORBIDDEN_DETAIL}
            )
        retry_after = rate_limiter.check(client)
        if retry_after is not None:
            auditor.emit("rate_limited", retry_after=retry_after)
            return JSONResponse(
                status_code=RATE_LIMITED_STATUS,
                content={"detail": RATE_LIMITED_DETAIL},
                headers={RETRY_AFTER_HEADER: str(retry_after)},
            )
        return await call_next(request)


def _add_observability(application, logger, metrics, clock):
    """Registra el middleware de ``request_id``, log, métricas y errores 500.

    El evento ``request`` lleva ``client``: el nombre del cliente autenticado, o
    ``null`` si no hay (rutas públicas y 401).

    Cada respuesta de error suma en ``errors_by_type`` según su código
    (``ERROR_BY_STATUS``), salvo que la ruta haya dejado otro tipo en
    ``request.state.error_type`` (por ejemplo, un 422 del guardrail de
    inyección cuenta como ``guardrail_blocked``, no como ``validation``).

    :param application: Aplicación a la que se agrega el middleware
    :type application: fastapi.FastAPI
    :param logger: Logger JSON
    :type logger: app.observability.JsonLogger
    :param metrics: Métricas del proceso
    :type metrics: app.observability.Metrics
    :param clock: Reloj para medir la latencia
    :type clock: app.observability.Clock
    """

    @application.middleware("http")
    async def observe(request: Request, call_next):
        """Asigna el id, mide la petición y convierte fallos en 500."""
        request_id = resolve_request_id(request.headers.get(REQUEST_ID_HEADER))
        request.state.request_id = request_id
        request.state.error_type = None
        start = clock.monotonic_ms()
        try:
            response = await call_next(request)
        except Exception as error:  # pylint: disable=broad-exception-caught
            logger.emit("error", request_id, error_type=type(error).__name__)
            response = JSONResponse(
                status_code=INTERNAL_ERROR_STATUS,
                content={"detail": INTERNAL_ERROR_DETAIL, "request_id": request_id},
            )
        latency_ms = round(clock.monotonic_ms() - start, 3)
        logger.emit(
            "request",
            request_id,
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            latency_ms=latency_ms,
            client=getattr(request.state, "client", None),
        )
        metrics.record_request(latency_ms, response.status_code)
        error_type = ERROR_BY_STATUS.get(response.status_code)
        if error_type is not None:
            metrics.record_error(
                getattr(request.state, "error_type", None) or error_type
            )
        response.headers[REQUEST_ID_HEADER] = request_id
        return response


def _add_status_routes(application, index_html, metrics, slo_p95_ms):
    """Registra la página, ``/health`` y ``/metrics``.

    ``/metrics`` lee las estadísticas de ``application.state.answer_cache``.

    :param application: Aplicación a la que se agregan las rutas
    :type application: fastapi.FastAPI
    :param index_html: Contenido de la página web
    :type index_html: str
    :param metrics: Métricas del proceso
    :type metrics: app.observability.Metrics
    :param slo_p95_ms: Meta de latencia p95 en milisegundos
    :type slo_p95_ms: int
    """

    @application.get("/", response_class=HTMLResponse)
    def home():
        """Devuelve la página web del asistente."""
        return HTMLResponse(index_html)

    @application.get("/health")
    def health():
        """Informa que el proceso está vivo y cuál es su ``pid``."""
        return {"status": "ok", "pid": os.getpid()}

    @application.get("/metrics")
    def metrics_view():
        """Devuelve las métricas de este proceso, por agente y el estado del SLO."""
        return metrics.report(
            os.getpid(), slo_p95_ms, application.state.answer_cache.stats()
        )


class _ModelPool:
    """Modelos de cada papel y la política de reintentos y respaldo.

    :param role_models: ``{papel: {MODEL_SMALL: modelo, MODEL_LARGE: modelo}}``
    :type role_models: dict
    :param config: Configuración con ``MODEL_RETRIES`` y ``RETRY_BACKOFF_MS``
    :type config: app.config.Config
    :param sleep: Espera de los reintentos, en segundos (inyectada)
    :type sleep: collections.abc.Callable
    :param tracer: Trazador que envuelve cada llamada al modelo
    :type tracer: app.tracing.NullTracer or app.tracing.LangSmithTracer
    """

    def __init__(self, role_models, config, sleep, tracer):
        self._role_models = role_models
        self._config = config
        self._sleep = sleep
        self._tracer = tracer

    def build(self, role, model_name, on_fallback):
        """Arma el modelo de un papel con reintentos y el otro modelo de respaldo.

        :param role: Papel del agente que lo usa
        :type role: str
        :param model_name: Modelo principal (``MODEL_SMALL`` o ``MODEL_LARGE``)
        :type model_name: str
        :param on_fallback: Recibe ``from_model``, ``to_model`` y ``error_type``
        :type on_fallback: collections.abc.Callable
        :return: Modelo trazado con ``complete(messages)``; su nodo ``llm``
            lleva el papel en ``agent``
        :rtype: app.tracing.TracedModel
        """
        models = self._role_models[role]
        small, large = self._config.model_small, self._config.model_large
        other = small if model_name == large else large
        fallback = None
        if other != model_name:
            fallback = NamedModel(models[other], other)
        resilient = ResilientModel(
            NamedModel(models[model_name], model_name),
            fallback,
            retries=self._config.model_retries,
            backoff_ms=self._config.retry_backoff_ms,
            sleep=self._sleep,
            on_fallback=on_fallback,
        )
        return TracedModel(resilient, self._tracer, agent=role)


# Una dependencia por campo: agruparlas solo escondería de dónde sale cada una.
@dataclass(frozen=True)
class _AskContext:  # pylint: disable=too-many-instance-attributes
    """Dependencias que usa el manejador de ``POST /ask``.

    :param config: Configuración con topes, modelos y ventana del historial
    :type config: app.config.Config
    :param team: Supervisor con especialistas o agente único
    :type team: app.supervisor.Supervisor or app.supervisor.SingleAgentTeam
    :param models: Modelos de cada papel con reintentos y respaldo
    :type models: _ModelPool
    :param prices: Tabla de precios por modelo
    :type prices: app.costs.PriceTable
    :param tracer: Trazador de la corrida
    :type tracer: app.tracing.NullTracer or app.tracing.LangSmithTracer
    :param logger: Logger JSON
    :type logger: app.observability.JsonLogger
    :param metrics: Métricas del proceso
    :type metrics: app.observability.Metrics
    :param answer_cache: Caché de respuestas (apagada con TTL 0)
    :type answer_cache: app.answer_cache.AnswerCache
    :param clock: Reloj inyectado con el que se mide la latencia de cada agente
    :type clock: app.observability.Clock
    """

    config: object
    team: object
    models: _ModelPool
    prices: PriceTable
    tracer: object
    logger: JsonLogger
    metrics: Metrics
    answer_cache: AnswerCache
    clock: object


def _run_team(context, payload, hooks, model_name):
    """Corre el equipo de agentes (nodo ``supervisor`` o ``agent`` de la traza).

    :param context: Dependencias de ``POST /ask``
    :type context: _AskContext
    :param payload: Cuerpo de ``POST /ask``
    :type payload: AskRequest
    :param hooks: Ganchos de la petición
    :type hooks: app.request_hooks.RequestHooks
    :param model_name: Modelo elegido por el enrutador
    :type model_name: str
    :return: Resultado del equipo
    :rtype: app.supervisor.TeamOutcome
    :raises app.llm.ModelUnavailable: Si los dos modelos fallan
    """
    history = [message.model_dump() for message in payload.history]
    return context.team.run(
        payload.question,
        window(history, context.config.history_window),
        model_name,
        hooks,
    )


def _reviewer_run(review):
    """Resultado del revisor para su ``agent_run``: no llama al modelo.

    :param review: Resultado del revisor
    :type review: app.reviewer.Review
    :return: Corrida sin pasos, tokens ni costo, con ``model`` en ``None``
    :rtype: app.agent.AgentResult
    """
    return AgentResult(answer=review.answer)


def _review(context, payload, outcome, auditor, hooks):
    """Pasa la respuesta final por el revisor y audita si la bloqueó.

    Después del revisor, la respuesta siempre se redacta: si tenía PII se
    agrega el issue ``pii_redacted`` y se audita ``pii_detected`` en ``output``.

    El revisor es el nodo ``reviewer`` de la traza, hijo de ``ask``, y deja su
    ``agent_run``. Si cambia la respuesta por el mensaje seguro, suma un
    ``guardrail_blocked`` en ``errors_by_type``.

    :param context: Dependencias de ``POST /ask``
    :type context: _AskContext
    :param payload: Cuerpo de ``POST /ask``
    :type payload: AskRequest
    :param outcome: Resultado del equipo
    :type outcome: app.supervisor.TeamOutcome
    :param auditor: Auditoría de la petición
    :type auditor: app.screening.Auditor
    :param hooks: Ganchos de la petición
    :type hooks: app.request_hooks.RequestHooks
    :return: Respuesta revisada e issues
    :rtype: app.reviewer.Review
    """

    def check(answer):
        """Revisión determinista y redacción de PII de la respuesta."""
        return review_answer(
            answer,
            payload.question,
            outcome.result.tool_outputs,
            context.config.max_answer_chars,
            output_checks=(
                output_check(
                    lambda result: auditor.pii_detected(WHERE_OUTPUT, result)
                ),
            ),
        )

    def reviewer_node(answer):
        """Nodo ``reviewer``: la revisión, medida y con su ``agent_run``."""
        return hooks.observe(
            REVIEWER_NAME, functools.partial(check, answer), result_of=_reviewer_run
        )

    traced = context.tracer.wrap(
        reviewer_node, REVIEWER_NAME, "chain", metadata={"agent": REVIEWER_NAME}
    )
    review = traced(outcome.result.answer)
    if review.blocked_reason is not None:
        auditor.emit(
            "guardrail_blocked",
            guardrail=REVIEWER_NAME,
            enforced=True,
            reason=review.blocked_reason,
        )
        context.metrics.record_error(ERROR_GUARDRAIL_BLOCKED)
    return review


def _record_run(context, request, payload, chosen, result):
    """Calcula el costo de la corrida, la escribe en el log y suma métricas.

    El costo suma cada llamada con el precio del modelo que respondió. Es el
    resumen ``agent_run`` de la petición (``agent: "ask"``); cuenta la respuesta
    para ``cost_per_request_usd`` y anota el costo en el nodo raíz ``ask``.

    :param context: Dependencias de ``POST /ask``
    :type context: _AskContext
    :param request: Petición con ``request_id`` y ``client`` en su estado
    :type request: fastapi.Request
    :param payload: Cuerpo de ``POST /ask``
    :type payload: AskRequest
    :param chosen: Decisión del enrutador (modelo y motivo)
    :type chosen: app.router.Route
    :param result: Totales de la petición
    :type result: app.agent.AgentResult
    :return: Costo de la corrida en dólares
    :rtype: float
    """
    cost_usd = result.cost_usd(context.prices, chosen.model)
    context.logger.emit(
        "agent_run",
        request.state.request_id,
        agent=ASK_NODE,
        question_chars=len(payload.question),
        history_messages=len(payload.history),
        steps=result.steps,
        tools=list(result.tools_used),
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        stopped=result.stopped,
        model=chosen.model,
        route=chosen.reason,
        cached_calls=result.cached_calls,
        cost_usd=cost_usd,
        client=request.state.client,
    )
    context.metrics.add_tokens(result.input_tokens, result.output_tokens)
    context.metrics.add_cost(cost_usd)
    context.metrics.count_answer()
    context.tracer.annotate(agent=ASK_NODE, cost_usd=cost_usd)
    return cost_usd


def _build_response(outcome, review, chosen, request_id, cost_usd):
    """Arma el cuerpo de la respuesta de ``POST /ask``.

    :param outcome: Resultado del equipo de agentes
    :type outcome: app.supervisor.TeamOutcome
    :param review: Resultado del revisor (con la respuesta final)
    :type review: app.reviewer.Review
    :param chosen: Decisión del enrutador (modelo y motivo)
    :type chosen: app.router.Route
    :param request_id: Id de la petición
    :type request_id: str
    :param cost_usd: Costo de la corrida en dólares
    :type cost_usd: float
    :return: Respuesta para el cliente
    :rtype: AskResponse
    """
    result = outcome.result
    return AskResponse(
        answer=review.answer,
        steps=result.steps,
        tools_used=result.tools_used,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        request_id=request_id,
        model=chosen.model,
        route=chosen.reason,
        cached_calls=result.cached_calls,
        cost_usd=cost_usd,
        agents_used=outcome.agents_used,
        supervisor_route=outcome.supervisor_route,
        review=ReviewBody(**review.as_dict()),
    )


def _answer_from_cache(context, payload, request, input_had_pii=False):
    """Busca la respuesta en la caché y, si está, arma la del acierto.

    Un acierto no llama a ningún modelo: repite ``CACHED_FIELDS`` de la
    respuesta original, deja en 0 pasos, tokens, ``cached_calls`` y costo, usa
    el ``request_id`` nuevo y marca ``supervisor_route`` como ``cache``. Deja el
    resumen ``agent_run`` de la petición, también en ceros.

    :param context: Dependencias de ``POST /ask``
    :type context: _AskContext
    :param payload: Cuerpo de ``POST /ask`` (ya limpio y, si aplica, redactado)
    :type payload: AskRequest
    :param request: Petición con ``request_id`` y ``client`` en su estado
    :type request: fastapi.Request
    :param input_had_pii: ``True`` si hubo PII en la entrada (gancho de
        ``security``); entonces no se consulta la caché
    :type input_had_pii: bool
    :return: Respuesta del acierto o ``None`` si no hay
    :rtype: AskResponse or None
    """
    if not is_eligible(payload.question, payload.history, input_had_pii):
        return None
    cached = context.answer_cache.get(payload.question)
    if cached is None:
        return None
    request_id = request.state.request_id
    context.metrics.count_answer()
    context.tracer.annotate(agent=ASK_NODE, cost_usd=0.0)
    context.logger.emit(
        "agent_run",
        request_id,
        agent=ASK_NODE,
        question_chars=len(payload.question),
        history_messages=0,
        steps=0,
        tools=list(cached["tools_used"]),
        input_tokens=0,
        output_tokens=0,
        stopped=False,
        model=cached["model"],
        route=cached["route"],
        cached_calls=0,
        cost_usd=0.0,
        client=request.state.client,
    )
    return AskResponse(
        answer=cached["answer"],
        steps=0,
        tools_used=list(cached["tools_used"]),
        input_tokens=0,
        output_tokens=0,
        request_id=request_id,
        model=cached["model"],
        route=cached["route"],
        cached_calls=0,
        cost_usd=0.0,
        agents_used=list(cached["agents_used"]),
        supervisor_route=CACHE_ROUTE,
        review=ReviewBody(**cached["review"]),
    )


def _remember_answer(context, payload, response, input_had_pii=False):
    """Guarda la respuesta en la caché si cumple las condiciones.

    Solo entran preguntas sin historial, sin PII de entrada y con
    ``review.passed`` en ``true``. Las peticiones rechazadas (422, 403, 429 o
    502) nunca llegan aquí.

    :param context: Dependencias de ``POST /ask``
    :type context: _AskContext
    :param payload: Cuerpo de ``POST /ask`` (ya limpio y, si aplica, redactado)
    :type payload: AskRequest
    :param response: Respuesta que se devuelve al cliente
    :type response: AskResponse
    :param input_had_pii: ``True`` si hubo PII en la entrada (gancho de
        ``security``)
    :type input_had_pii: bool
    """
    if not response.review.passed:
        return
    if not is_eligible(payload.question, payload.history, input_had_pii):
        return
    body = response.model_dump()
    context.answer_cache.put(
        payload.question, {name: body[name] for name in CACHED_FIELDS}
    )


def _answer(context, request, payload, auditor, input_had_pii):
    """Responde una pregunta ya revisada: caché, equipo, revisor y resumen.

    Corre dentro del nodo raíz ``ask`` de la traza, así que ``supervisor`` (o
    ``agent``) y ``reviewer`` quedan como sus hijos.

    :param context: Dependencias de ``POST /ask``
    :type context: _AskContext
    :param request: Petición con ``request_id`` y ``client`` en su estado
    :type request: fastapi.Request
    :param payload: Cuerpo de ``POST /ask`` ya limpio y, si aplica, redactado
    :type payload: AskRequest
    :param auditor: Auditoría de la petición
    :type auditor: app.screening.Auditor
    :param input_had_pii: ``True`` si hubo PII en la entrada
    :type input_had_pii: bool
    :return: Respuesta para el cliente
    :rtype: AskResponse
    :raises app.llm.ModelUnavailable: Si los dos modelos fallan
    """
    hit = _answer_from_cache(context, payload, request, input_had_pii)
    if hit is not None:
        return hit
    request_id = request.state.request_id
    chosen = route(payload.question, context.config)
    hooks = RequestHooks(context, request_id, request.state.client)
    outcome = _run_team(context, payload, hooks, chosen.model)
    review = _review(context, payload, outcome, auditor, hooks)
    cost_usd = _record_run(context, request, payload, chosen, outcome.result)
    response = _build_response(outcome, review, chosen, request_id, cost_usd)
    _remember_answer(context, payload, response, input_had_pii)
    return response


def _screen_or_reject(context, payload, auditor, request):
    """Corre los guardrails de entrada y marca el tipo de error si rechazan.

    Un ``422`` del guardrail de inyección cuenta como ``guardrail_blocked`` en
    ``errors_by_type``; los demás ``422`` cuentan como ``validation``.

    :param context: Dependencias de ``POST /ask``
    :type context: _AskContext
    :param payload: Cuerpo de ``POST /ask``
    :type payload: AskRequest
    :param auditor: Auditoría de la petición
    :type auditor: app.screening.Auditor
    :param request: Petición, donde se deja ``state.error_type``
    :type request: fastapi.Request
    :return: Copia del cuerpo limpia y redactada, y si la entrada tenía PII
    :rtype: tuple
    :raises fastapi.HTTPException: Con ``422`` si un guardrail la rechaza
    """
    try:
        return _screen_payload(context.config, payload, auditor)
    except HTTPException as error:
        if error.detail == GUARDRAIL_BLOCKED_DETAIL:
            request.state.error_type = ERROR_GUARDRAIL_BLOCKED
        raise


def _add_ask_route(application, context):
    """Registra ``POST /ask``.

    :param application: Aplicación a la que se agrega la ruta
    :type application: fastapi.FastAPI
    :param context: Dependencias de ``POST /ask``
    :type context: _AskContext
    """

    @application.post("/ask", response_model=AskResponse)
    def ask(payload: AskRequest, request: Request):
        """Responde una pregunta con el equipo de agentes, sin guardar estado."""
        check_limits(payload, context.config)
        request_id = request.state.request_id
        client = request.state.client
        auditor = Auditor(context.logger, request_id, client, context.metrics)
        # Guardrails de entrada antes de la caché y de cualquier modelo:
        # limpieza, PII e inyección. Una pregunta con PII de entrada nunca se
        # lee ni se guarda en la caché.
        payload, input_had_pii = _screen_or_reject(context, payload, auditor, request)

        def ask_node(screened):
            """Nodo raíz ``ask``: recibe solo la pregunta ya redactada."""
            return _answer(context, request, screened, auditor, input_had_pii)

        root = context.tracer.wrap(
            ask_node, ASK_NODE, "chain", metadata={"agent": ASK_NODE}
        )
        try:
            with context.tracer.context(request_id, client):
                return root(payload)
        except ModelUnavailable as error:
            context.logger.emit(
                "error", request_id, error_type=type(error).__name__
            )
            return JSONResponse(
                status_code=MODEL_UNAVAILABLE_STATUS,
                content={"detail": MODEL_UNAVAILABLE_DETAIL, "request_id": request_id},
            )


def _build_team(config, directory, tracer):
    """Crea el supervisor con especialistas o, con ``MULTI_AGENT=false``, el
    agente único.

    :param config: Configuración de la aplicación
    :type config: app.config.Config
    :param directory: Directorio de empleados
    :type directory: app.directory.Directory
    :param tracer: Trazador de los nodos del árbol
    :type tracer: app.tracing.NullTracer or app.tracing.LangSmithTracer
    :return: Equipo con ``run(question, history, model_name, hooks)``
    :rtype: app.supervisor.Supervisor or app.supervisor.SingleAgentTeam
    """
    if config.multi_agent:
        return Supervisor(directory, config.agent_max_steps, config.model_small, tracer)
    return SingleAgentTeam(directory, config.agent_max_steps, tracer)


def _role_models(config, directory, model, sleep):
    """Modelos de cada papel: el inyectado para todos, o los de la configuración.

    :param config: Configuración de la aplicación
    :type config: app.config.Config
    :param directory: Directorio de empleados
    :type directory: app.directory.Directory
    :param model: Modelo inyectado o ``None``
    :type model: app.llm.LanguageModel or None
    :param sleep: Espera de la latencia simulada
    :type sleep: collections.abc.Callable
    :return: ``{papel: {MODEL_SMALL: modelo, MODEL_LARGE: modelo}}``
    :rtype: dict
    """
    if model is None:
        return build_role_models(config, directory.departments, sleep=sleep)
    names = (config.model_small, config.model_large)
    return {role: {name: model for name in names} for role in ROLES}


def create_app(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    config=None,
    model=None,
    directory=None,
    clock=None,
    log_stream=None,
    metrics=None,
    tracer=None,
    rate_limiter=None,
    sleep=None,
):
    """Crea la aplicación FastAPI con sus dependencias.

    :param config: Configuración; si es ``None`` se lee del entorno
    :type config: app.config.Config or None
    :param model: Modelo con ``complete(messages)`` que atiende a todos los
        papeles y tanto a ``MODEL_SMALL`` como a ``MODEL_LARGE``; si es ``None``
        se construyen los de cada papel con ``build_role_models``
    :type model: app.llm.LanguageModel or None
    :param directory: Directorio de empleados; si es ``None`` se carga de disco
    :type directory: app.directory.Directory or None
    :param clock: Reloj para la hora del log y la latencia; por omisión el real
    :type clock: app.observability.Clock or None
    :param log_stream: Flujo del log JSON; por omisión la salida estándar
    :type log_stream: typing.TextIO or None
    :param metrics: Métricas del proceso; por omisión unas nuevas
    :type metrics: app.observability.Metrics or None
    :param tracer: Trazador; por omisión el que indique la configuración
    :type tracer: app.tracing.NullTracer or app.tracing.LangSmithTracer or None
    :param rate_limiter: Límite de peticiones por cliente; por omisión uno de
        ``RATE_LIMIT_PER_MINUTE`` con el mismo ``clock``
    :type rate_limiter: app.security.RateLimiter or None
    :param sleep: Espera de los reintentos y de la latencia simulada, en
        segundos; por omisión ``time.sleep``. Las pruebas inyectan una que no
        duerme
    :type sleep: collections.abc.Callable or None
    :return: Aplicación lista para servir
    :rtype: fastapi.FastAPI
    :raises app.config.ConfigError: Si la configuración del entorno es inválida
    """
    config = config if config is not None else load_config()
    directory = directory if directory is not None else Directory(
        config.employees_path
    )
    sleep = sleep if sleep is not None else time.sleep
    role_models = _role_models(config, directory, model, sleep)
    clock = clock if clock is not None else SystemClock()
    metrics = metrics if metrics is not None else Metrics()
    tracer = tracer if tracer is not None else build_tracer(config)
    logger = JsonLogger(
        log_stream if log_stream is not None else sys.stdout,
        clock,
        config.service_name,
    )
    prices = PriceTable(config.prices_path)
    if rate_limiter is None:
        rate_limiter = RateLimiter(config.rate_limit_per_minute, clock)

    answer_cache = AnswerCache(
        config.answer_cache_ttl_seconds, config.answer_cache_size, clock
    )

    application = FastAPI(title="HR Assistant")
    # La caché queda a la vista para que ``/metrics`` lea ``answer_cache.stats()``.
    application.state.answer_cache = answer_cache
    audit_startup(logger, config)
    # El último middleware registrado queda afuera: primero el de acceso.
    _add_access_control(
        application,
        ApiKeys(config.api_keys, config.api_scopes),
        rate_limiter,
        logger,
    )
    _add_observability(application, logger, metrics, clock)
    _add_status_routes(
        application,
        INDEX_PATH.read_text(encoding="utf-8"),
        metrics,
        config.slo_p95_ms,
    )
    _add_ask_route(
        application,
        _AskContext(
            config=config,
            team=_build_team(config, directory, tracer),
            models=_ModelPool(role_models, config, sleep, tracer),
            prices=prices,
            tracer=tracer,
            logger=logger,
            metrics=metrics,
            answer_cache=answer_cache,
            clock=clock,
        ),
    )
    return application


app = create_app()
