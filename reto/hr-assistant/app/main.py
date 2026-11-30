"""API web sin estado del HR Assistant.

``create_app()`` recibe sus dependencias para que las pruebas inyecten las suyas;
``app`` es la instancia que arranca ``uvicorn app.main:app``.

Cada petición lleva un ``request_id`` que vuelve en el encabezado ``X-Request-ID``
y aparece en cada línea del log JSON.

``POST /ask`` y ``GET /metrics`` exigen ``X-API-Key`` y tienen un límite de
peticiones por cliente. El nombre del cliente va al log y a la traza; la clave,
nunca.
"""

import os
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field, field_validator

from app.agent import Agent
from app.config import load_config
from app.costs import PriceTable, window
from app.directory import Directory
from app.llm import ModelUnavailable, build_models
from app.observability import JsonLogger, Metrics, SystemClock
from app.router import route
from app.security import ApiKeys, RateLimiter
from app.tracing import TracedModel, build_tracer

INDEX_PATH = Path(__file__).resolve().parent / "static" / "index.html"
REQUEST_ID_HEADER = "X-Request-ID"
API_KEY_HEADER = "X-API-Key"
RETRY_AFTER_HEADER = "Retry-After"
PROTECTED_PATHS = frozenset({"/ask", "/metrics"})
UNAUTHORIZED_STATUS = 401
UNAUTHORIZED_DETAIL = "invalid or missing API key"
RATE_LIMITED_STATUS = 429
RATE_LIMITED_DETAIL = "rate limit exceeded"
MAX_REQUEST_ID_CHARS = 128
INTERNAL_ERROR_STATUS = 500
INTERNAL_ERROR_DETAIL = "internal error"
MODEL_UNAVAILABLE_STATUS = 502
MODEL_UNAVAILABLE_DETAIL = "model unavailable"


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


class AskResponse(BaseModel):
    """Cuerpo de la respuesta de ``POST /ask``.

    Los campos de la sesión 3 (``model``, ``route``, ``cached_calls`` y
    ``cost_usd``) se agregan al final, sin cambiar los anteriores.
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


def _add_access_control(application, api_keys, rate_limiter):
    """Registra el middleware de clave por cliente y límite de peticiones.

    Solo protege ``PROTECTED_PATHS``. Se registra antes que el de observabilidad
    para quedar adentro: así 401 y 429 llegan al log y llevan ``X-Request-ID``.
    No lee el cuerpo ni escribe la clave en ningún lado.

    :param application: Aplicación a la que se agrega el middleware
    :type application: fastapi.FastAPI
    :param api_keys: Claves por cliente
    :type api_keys: app.security.ApiKeys
    :param rate_limiter: Límite de peticiones por cliente
    :type rate_limiter: app.security.RateLimiter
    """

    @application.middleware("http")
    async def control_access(request: Request, call_next):
        """Responde 401 sin clave válida y 429 si el cliente pasa su límite."""
        request.state.client = None
        if request.url.path not in PROTECTED_PATHS:
            return await call_next(request)
        client = api_keys.client_for(request.headers.get(API_KEY_HEADER))
        if client is None:
            return JSONResponse(
                status_code=UNAUTHORIZED_STATUS,
                content={"detail": UNAUTHORIZED_DETAIL},
            )
        request.state.client = client
        retry_after = rate_limiter.check(client)
        if retry_after is not None:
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
        response.headers[REQUEST_ID_HEADER] = request_id
        return response


def _add_status_routes(application, index_html, metrics, slo_p95_ms):
    """Registra la página, ``/health`` y ``/metrics``.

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
        """Devuelve las métricas de este proceso y el estado del SLO."""
        return metrics.snapshot(os.getpid(), slo_p95_ms)


def _build_runners(models, directory, max_steps, tracer):
    """Crea un agente trazado por modelo.

    :param models: Modelos con su nombre como clave
    :type models: dict
    :param directory: Directorio de empleados
    :type directory: app.directory.Directory
    :param max_steps: Tope de vueltas del bucle del agente
    :type max_steps: int
    :param tracer: Trazador que envuelve el modelo, las herramientas y la corrida
    :type tracer: app.tracing.NullTracer or app.tracing.LangSmithTracer
    :return: Función ``run`` del agente de cada modelo, con su nombre como clave
    :rtype: dict
    """
    runners = {}
    for name, model in models.items():
        agent = Agent(
            model=TracedModel(model, tracer),
            directory=directory,
            max_steps=max_steps,
            tracer=tracer,
        )
        runners[name] = tracer.wrap(agent.run, "agent_run", "chain")
    return runners


@dataclass(frozen=True)
class _AskContext:
    """Dependencias que usa el manejador de ``POST /ask``.

    :param config: Configuración con topes, modelos y ventana del historial
    :type config: app.config.Config
    :param runners: Función ``run`` del agente de cada modelo
    :type runners: dict
    :param prices: Tabla de precios por modelo
    :type prices: app.costs.PriceTable
    :param tracer: Trazador de la corrida
    :type tracer: app.tracing.NullTracer or app.tracing.LangSmithTracer
    :param logger: Logger JSON
    :type logger: app.observability.JsonLogger
    :param metrics: Métricas del proceso
    :type metrics: app.observability.Metrics
    """

    config: object
    runners: dict
    prices: PriceTable
    tracer: object
    logger: JsonLogger
    metrics: Metrics


def _audit_callback(logger, request_id, client):
    """Crea la función que registra cada herramienta que ejecuta el agente.

    :param logger: Logger JSON
    :type logger: app.observability.JsonLogger
    :param request_id: Id de la petición
    :type request_id: str
    :param client: Nombre del cliente autenticado
    :type client: str
    :return: Función ``audit(tool, args)``
    :rtype: collections.abc.Callable
    """

    def audit(tool, args):
        """Escribe el evento ``audit`` de una llamada a herramienta."""
        logger.emit(
            "audit",
            request_id,
            action="tool_call",
            tool=tool,
            args=args,
            client=client,
        )

    return audit


def _run_agent(context, payload, request_id, client, model_name):
    """Corre el agente del modelo elegido dentro del contexto de la traza.

    :param context: Dependencias de ``POST /ask``
    :type context: _AskContext
    :param payload: Cuerpo de ``POST /ask``
    :type payload: AskRequest
    :param request_id: Id de la petición
    :type request_id: str
    :param client: Nombre del cliente autenticado
    :type client: str
    :param model_name: Modelo elegido por el enrutador
    :type model_name: str
    :return: Resultado de la corrida del agente
    :rtype: app.agent.AgentResult
    :raises app.llm.ModelUnavailable: Si el modelo no responde
    """
    history = [message.model_dump() for message in payload.history]
    with context.tracer.context(request_id, client):
        return context.runners[model_name](
            payload.question,
            window(history, context.config.history_window),
            on_tool_call=_audit_callback(context.logger, request_id, client),
        )


def _record_run(context, request, payload, chosen, result):
    """Calcula el costo de la corrida, la escribe en el log y suma métricas.

    :param context: Dependencias de ``POST /ask``
    :type context: _AskContext
    :param request: Petición con ``request_id`` y ``client`` en su estado
    :type request: fastapi.Request
    :param payload: Cuerpo de ``POST /ask``
    :type payload: AskRequest
    :param chosen: Decisión del enrutador (modelo y motivo)
    :type chosen: app.router.Route
    :param result: Resultado de la corrida del agente
    :type result: app.agent.AgentResult
    :return: Costo de la corrida en dólares
    :rtype: float
    """
    cost_usd = context.prices.cost_usd(
        chosen.model, result.billable_input_tokens, result.billable_output_tokens
    )
    context.logger.emit(
        "agent_run",
        request.state.request_id,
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
    return cost_usd


def _build_response(result, chosen, request_id, cost_usd):
    """Arma el cuerpo de la respuesta de ``POST /ask``.

    :param result: Resultado de la corrida del agente
    :type result: app.agent.AgentResult
    :param chosen: Decisión del enrutador (modelo y motivo)
    :type chosen: app.router.Route
    :param request_id: Id de la petición
    :type request_id: str
    :param cost_usd: Costo de la corrida en dólares
    :type cost_usd: float
    :return: Respuesta para el cliente
    :rtype: AskResponse
    """
    return AskResponse(
        answer=result.answer,
        steps=result.steps,
        tools_used=result.tools_used,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        request_id=request_id,
        model=chosen.model,
        route=chosen.reason,
        cached_calls=result.cached_calls,
        cost_usd=cost_usd,
    )


def _add_ask_route(application, context):
    """Registra ``POST /ask``.

    :param application: Aplicación a la que se agrega la ruta
    :type application: fastapi.FastAPI
    :param context: Dependencias de ``POST /ask``
    :type context: _AskContext
    """

    @application.post("/ask", response_model=AskResponse)
    def ask(payload: AskRequest, request: Request):
        """Responde una pregunta con el agente, sin guardar estado."""
        check_limits(payload, context.config)
        request_id = request.state.request_id
        chosen = route(payload.question, context.config)
        try:
            result = _run_agent(
                context, payload, request_id, request.state.client, chosen.model
            )
        except ModelUnavailable as error:
            context.logger.emit(
                "error", request_id, error_type=type(error).__name__
            )
            return JSONResponse(
                status_code=MODEL_UNAVAILABLE_STATUS,
                content={"detail": MODEL_UNAVAILABLE_DETAIL, "request_id": request_id},
            )
        cost_usd = _record_run(context, request, payload, chosen, result)
        return _build_response(result, chosen, request_id, cost_usd)


def create_app(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    config=None,
    model=None,
    directory=None,
    clock=None,
    log_stream=None,
    metrics=None,
    tracer=None,
    rate_limiter=None,
):
    """Crea la aplicación FastAPI con sus dependencias.

    :param config: Configuración; si es ``None`` se lee del entorno
    :type config: app.config.Config or None
    :param model: Modelo con ``complete(messages)`` que atiende tanto a
        ``MODEL_SMALL`` como a ``MODEL_LARGE``; si es ``None`` se construyen los
        dos con ``build_models``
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
    :return: Aplicación lista para servir
    :rtype: fastapi.FastAPI
    :raises app.config.ConfigError: Si la configuración del entorno es inválida
    """
    config = config if config is not None else load_config()
    directory = directory if directory is not None else Directory(
        config.employees_path
    )
    if model is not None:
        models = {config.model_small: model, config.model_large: model}
    else:
        models = build_models(config, directory.departments)
    clock = clock if clock is not None else SystemClock()
    metrics = metrics if metrics is not None else Metrics()
    tracer = tracer if tracer is not None else build_tracer(config)
    logger = JsonLogger(
        log_stream if log_stream is not None else sys.stdout,
        clock,
        config.service_name,
    )
    runners = _build_runners(models, directory, config.agent_max_steps, tracer)
    prices = PriceTable(config.prices_path)
    if rate_limiter is None:
        rate_limiter = RateLimiter(config.rate_limit_per_minute, clock)

    application = FastAPI(title="HR Assistant")
    # El último middleware registrado queda afuera: primero el de acceso.
    _add_access_control(application, ApiKeys(config.api_keys), rate_limiter)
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
            runners=runners,
            prices=prices,
            tracer=tracer,
            logger=logger,
            metrics=metrics,
        ),
    )
    return application


app = create_app()
