"""Configuración del HR Assistant leída de variables de entorno.

Todos los valores se validan al cargar: un valor inválido lanza ``ConfigError`` con
un mensaje que nombra la variable, y la aplicación no arranca. Con
``ENVIRONMENT=production`` se aplican además las reglas de ``app.compliance``.
"""

import math
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from app.compliance import enforce_compliance
from app.costs import PriceTable
from app.errors import ConfigError
from app.guardrails import INJECTION_MODE_AUDIT, INJECTION_MODES
from app.pii import PII_MODE_REDACT, PII_MODES
from app.security import parse_api_keys

SUPPORTED_PROVIDERS = ("fake", "gateway")
DEFAULT_MODEL_PROVIDER = "fake"
DEFAULT_AGENT_MAX_STEPS = "3"
DEFAULT_MAX_QUESTION_CHARS = "2000"
DEFAULT_MAX_HISTORY_MESSAGES = "100"
DEFAULT_MAX_MESSAGE_CHARS = "4000"
DEFAULT_EMPLOYEES_PATH = "data/employees.json"
DEFAULT_SERVICE_NAME = "hr-assistant"
DEFAULT_SLO_P95_MS = "2000"
DEFAULT_LANGSMITH_TRACING = "false"
DEFAULT_HIDE_TEXT = "true"
DEFAULT_CF_GATEWAY_ID = "default"
DEFAULT_MODEL_SMALL = "@cf/meta/llama-3.1-8b-instruct-fast"
DEFAULT_MODEL_LARGE = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
DEFAULT_ROUTING = "true"
DEFAULT_ROUTER_MAX_CHARS = "80"
DEFAULT_HISTORY_WINDOW = "6"
DEFAULT_MODEL_MAX_TOKENS = "300"
DEFAULT_MODEL_TEMPERATURE = "0"
DEFAULT_CACHE_TTL_SECONDS = "0"
DEFAULT_PRICES_PATH = "data/model_prices.json"
DEFAULT_ENVIRONMENT = "development"
SUPPORTED_ENVIRONMENTS = ("development", "production")
DEFAULT_RATE_LIMIT_PER_MINUTE = "30"
DEFAULT_MULTI_AGENT = "true"
DEFAULT_MODEL_RETRIES = "2"
MAX_MODEL_RETRIES = 5
DEFAULT_RETRY_BACKOFF_MS = "200"
DEFAULT_MAX_ANSWER_CHARS = "1500"
DEFAULT_FAKE_LATENCY_MS = "0"
DEFAULT_ANSWER_CACHE_TTL_SECONDS = "0"
DEFAULT_ANSWER_CACHE_SIZE = "256"
CLOUDFLARE_VARIABLES = ("CF_ACCOUNT_ID", "CF_GATEWAY_ID", "CF_API_TOKEN")
BOOLEAN_VALUES = {"true": True, "false": False}

# ``ConfigError`` se define en ``app.errors`` y se exporta desde aquí.
__all__ = ["Config", "ConfigError", "load_config"]


# Un campo por variable de entorno: agruparlos solo ocultaría la tabla de la spec.
@dataclass(frozen=True)
class Config:  # pylint: disable=too-many-instance-attributes
    """Configuración inmutable de la aplicación.

    :param model_provider: Proveedor del modelo (``fake`` o ``gateway``)
    :type model_provider: str
    :param agent_max_steps: Tope de vueltas del bucle del agente
    :type agent_max_steps: int
    :param max_question_chars: Largo máximo de la pregunta
    :type max_question_chars: int
    :param employees_path: Ruta del archivo de empleados
    :type employees_path: pathlib.Path
    :param service_name: Valor del campo ``service`` del log
    :type service_name: str
    :param slo_p95_ms: Meta de latencia p95 en milisegundos
    :type slo_p95_ms: int
    :param langsmith_tracing: Si se encienden las trazas de LangSmith
    :type langsmith_tracing: bool
    :param hide_inputs: Si se ocultan a LangSmith las entradas
    :type hide_inputs: bool
    :param hide_outputs: Si se ocultan a LangSmith las salidas
    :type hide_outputs: bool
    :param langsmith_key_present: Si existe ``LANGSMITH_API_KEY`` (nunca su valor)
    :type langsmith_key_present: bool
    :param cf_account_id: Cuenta de Cloudflare
    :type cf_account_id: str
    :param cf_gateway_id: Id del AI Gateway
    :type cf_gateway_id: str
    :param cf_api_token: Token de Cloudflare; secreto, no aparece en ``repr``
    :type cf_api_token: str
    :param cf_aig_token: Token del gateway autenticado; opcional y secreto, no
        aparece en ``repr``
    :type cf_aig_token: str
    :param model_small: Nombre del modelo barato
    :type model_small: str
    :param model_large: Nombre del modelo capaz
    :type model_large: str
    :param routing: Si se enruta por pregunta
    :type routing: bool
    :param router_max_chars: Preguntas más largas van al modelo capaz
    :type router_max_chars: int
    :param history_window: Mensajes de historial que se mandan al modelo
    :type history_window: int
    :param model_max_tokens: Tope de tokens de salida por llamada
    :type model_max_tokens: int
    :param model_temperature: Temperatura del modelo
    :type model_temperature: float
    :param cache_ttl_seconds: TTL del caché del gateway (0: apagado)
    :type cache_ttl_seconds: int
    :param prices_path: Ruta del archivo de precios por modelo
    :type prices_path: pathlib.Path
    :param max_history_messages: Número máximo de mensajes en ``history``
    :type max_history_messages: int
    :param max_message_chars: Largo máximo de cada ``content`` de ``history``
    :type max_message_chars: int
    :param environment: ``development`` o ``production``; en producción se
        aplican las reglas de compliance
    :type environment: str
    :param api_keys: Clave de cada cliente, con el nombre como llave; secreto,
        no aparece en ``repr``
    :type api_keys: dict
    :param rate_limit_per_minute: Peticiones por cliente por minuto
    :type rate_limit_per_minute: int
    :param multi_agent: Supervisor y especialistas; con ``False``, el agente
        único de la sesión 4
    :type multi_agent: bool
    :param model_retries: Reintentos por modelo antes del respaldo (0 a 5)
    :type model_retries: int
    :param retry_backoff_ms: Espera base de los reintentos en milisegundos
    :type retry_backoff_ms: int
    :param max_answer_chars: Tope de largo de la respuesta (revisor)
    :type max_answer_chars: int
    :param fake_latency_ms: Latencia de cada llamada del modelo simulado
    :type fake_latency_ms: int
    :param answer_cache_ttl_seconds: TTL de la caché de respuestas (0: apagada)
    :type answer_cache_ttl_seconds: int
    :param answer_cache_size: Respuestas que guarda la caché
    :type answer_cache_size: int
    :param api_scopes: Scopes de cada cliente (``ask``, ``metrics``), con el
        nombre como llave; un cliente que no aparece vale ``ask``
    :type api_scopes: dict
    :param pii_mode: ``redact`` (reemplaza y sigue) o ``block`` (422)
    :type pii_mode: str
    :param injection_mode: ``audit`` (solo audita) o ``block`` (422)
    :type injection_mode: str
    """

    model_provider: str
    agent_max_steps: int
    max_question_chars: int
    employees_path: Path
    service_name: str = DEFAULT_SERVICE_NAME
    slo_p95_ms: int = int(DEFAULT_SLO_P95_MS)
    langsmith_tracing: bool = False
    hide_inputs: bool = True
    hide_outputs: bool = True
    langsmith_key_present: bool = False
    cf_account_id: str = ""
    cf_gateway_id: str = DEFAULT_CF_GATEWAY_ID
    cf_api_token: str = field(default="", repr=False)
    cf_aig_token: str = field(default="", repr=False)
    model_small: str = DEFAULT_MODEL_SMALL
    model_large: str = DEFAULT_MODEL_LARGE
    routing: bool = True
    router_max_chars: int = int(DEFAULT_ROUTER_MAX_CHARS)
    history_window: int = int(DEFAULT_HISTORY_WINDOW)
    model_max_tokens: int = int(DEFAULT_MODEL_MAX_TOKENS)
    model_temperature: float = float(DEFAULT_MODEL_TEMPERATURE)
    cache_ttl_seconds: int = int(DEFAULT_CACHE_TTL_SECONDS)
    prices_path: Path = Path(DEFAULT_PRICES_PATH)
    max_history_messages: int = int(DEFAULT_MAX_HISTORY_MESSAGES)
    max_message_chars: int = int(DEFAULT_MAX_MESSAGE_CHARS)
    environment: str = DEFAULT_ENVIRONMENT
    api_keys: dict = field(default_factory=dict, repr=False)
    rate_limit_per_minute: int = int(DEFAULT_RATE_LIMIT_PER_MINUTE)
    multi_agent: bool = True
    model_retries: int = int(DEFAULT_MODEL_RETRIES)
    retry_backoff_ms: int = int(DEFAULT_RETRY_BACKOFF_MS)
    max_answer_chars: int = int(DEFAULT_MAX_ANSWER_CHARS)
    fake_latency_ms: int = int(DEFAULT_FAKE_LATENCY_MS)
    answer_cache_ttl_seconds: int = int(DEFAULT_ANSWER_CACHE_TTL_SECONDS)
    answer_cache_size: int = int(DEFAULT_ANSWER_CACHE_SIZE)
    api_scopes: dict = field(default_factory=dict)
    pii_mode: str = PII_MODE_REDACT
    injection_mode: str = INJECTION_MODE_AUDIT


def _integer(env, name, default, minimum):
    """Lee una variable como entero mayor o igual que ``minimum``.

    :param env: Variables de entorno
    :type env: Mapping
    :param name: Nombre de la variable
    :type name: str
    :param default: Valor por omisión como texto
    :type default: str
    :param minimum: Valor mínimo permitido
    :type minimum: int
    :return: El entero validado
    :rtype: int
    :raises ConfigError: Si el valor no es un entero o es menor que ``minimum``
    """
    raw = env.get(name, default)
    if minimum > 0:
        message = f"{name} debe ser un entero mayor que cero; se recibió {raw!r}"
    else:
        message = f"{name} debe ser un entero mayor o igual que {minimum}; "
        message += f"se recibió {raw!r}"
    try:
        value = int(str(raw).strip())
    except ValueError as error:
        raise ConfigError(message) from error
    if value < minimum:
        raise ConfigError(message)
    return value


def _positive_int(env, name, default):
    """Lee una variable como entero mayor que cero.

    :param env: Variables de entorno
    :type env: Mapping
    :param name: Nombre de la variable
    :type name: str
    :param default: Valor por omisión como texto
    :type default: str
    :return: El entero validado
    :rtype: int
    :raises ConfigError: Si el valor no es un entero mayor que cero
    """
    return _integer(env, name, default, 1)


def _non_negative_int(env, name, default):
    """Lee una variable como entero mayor o igual que cero.

    :param env: Variables de entorno
    :type env: Mapping
    :param name: Nombre de la variable
    :type name: str
    :param default: Valor por omisión como texto
    :type default: str
    :return: El entero validado
    :rtype: int
    :raises ConfigError: Si el valor no es un entero o es negativo
    """
    return _integer(env, name, default, 0)


def _non_negative_float(env, name, default):
    """Lee una variable como número real mayor o igual que cero.

    :param env: Variables de entorno
    :type env: Mapping
    :param name: Nombre de la variable
    :type name: str
    :param default: Valor por omisión como texto
    :type default: str
    :return: El número validado
    :rtype: float
    :raises ConfigError: Si el valor no es un número finito o es negativo
    """
    raw = env.get(name, default)
    message = f"{name} debe ser un número mayor o igual que 0; se recibió {raw!r}"
    try:
        value = float(str(raw).strip())
    except ValueError as error:
        raise ConfigError(message) from error
    if not math.isfinite(value) or value < 0:
        raise ConfigError(message)
    return value


def _boolean(env, name, default):
    """Lee una variable como booleano escrito ``true`` o ``false``.

    :param env: Variables de entorno
    :type env: Mapping
    :param name: Nombre de la variable
    :type name: str
    :param default: Valor por omisión como texto
    :type default: str
    :return: El booleano validado
    :rtype: bool
    :raises ConfigError: Si el valor no es ``true`` ni ``false``
    """
    raw = env.get(name, default)
    value = str(raw).strip().lower()
    if value not in BOOLEAN_VALUES:
        raise ConfigError(f"{name} debe ser true o false; se recibió {raw!r}")
    return BOOLEAN_VALUES[value]


def _text(env, name, default):
    """Lee una variable de texto sin espacios a los lados.

    :param env: Variables de entorno
    :type env: Mapping
    :param name: Nombre de la variable
    :type name: str
    :param default: Valor por omisión
    :type default: str
    :return: El texto sin espacios a los lados
    :rtype: str
    """
    return str(env.get(name, default)).strip()


def _observability_settings(env):
    """Lee y valida las variables de observabilidad.

    La clave de LangSmith no se guarda: solo se registra si existe.

    :param env: Variables de entorno
    :type env: Mapping
    :return: Argumentos de ``Config`` para la observabilidad
    :rtype: dict
    :raises ConfigError: Si algún valor es inválido
    """
    service_name = _text(env, "SERVICE_NAME", DEFAULT_SERVICE_NAME)
    return {
        "service_name": service_name or DEFAULT_SERVICE_NAME,
        "slo_p95_ms": _positive_int(env, "SLO_P95_MS", DEFAULT_SLO_P95_MS),
        "langsmith_tracing": _boolean(
            env, "LANGSMITH_TRACING", DEFAULT_LANGSMITH_TRACING
        ),
        "hide_inputs": _boolean(env, "HIDE_INPUTS", DEFAULT_HIDE_TEXT),
        "hide_outputs": _boolean(env, "HIDE_OUTPUTS", DEFAULT_HIDE_TEXT),
        "langsmith_key_present": bool(_text(env, "LANGSMITH_API_KEY", "")),
    }


def _cloudflare_settings(env, provider):
    """Lee las variables de Cloudflare; con ``gateway`` son obligatorias.

    ``CF_AIG_TOKEN`` es opcional incluso con ``gateway``. El mensaje de error nombra
    la variable que falta, nunca el valor de un token.

    :param env: Variables de entorno
    :type env: Mapping
    :param provider: Proveedor del modelo ya validado
    :type provider: str
    :return: Argumentos de ``Config`` para Cloudflare
    :rtype: dict
    :raises ConfigError: Si el proveedor es ``gateway`` y falta alguna variable
    """
    values = {
        "CF_ACCOUNT_ID": _text(env, "CF_ACCOUNT_ID", ""),
        "CF_GATEWAY_ID": _text(env, "CF_GATEWAY_ID", DEFAULT_CF_GATEWAY_ID),
        "CF_API_TOKEN": _text(env, "CF_API_TOKEN", ""),
    }
    if provider == "gateway":
        for name in CLOUDFLARE_VARIABLES:
            if not values[name]:
                raise ConfigError(f"{name} es obligatoria con MODEL_PROVIDER=gateway")
    return {
        "cf_account_id": values["CF_ACCOUNT_ID"],
        "cf_gateway_id": values["CF_GATEWAY_ID"],
        "cf_api_token": values["CF_API_TOKEN"],
        "cf_aig_token": _text(env, "CF_AIG_TOKEN", ""),
    }


def _check_prices(prices_path, models):
    """Comprueba que el archivo de precios exista y tenga precio para los modelos.

    :param prices_path: Ruta del archivo de precios
    :type prices_path: pathlib.Path
    :param models: Pares ``(variable, modelo)`` que deben tener precio
    :type models: list
    :raises ConfigError: Si el archivo no sirve o algún modelo no tiene precio
    """
    try:
        prices = PriceTable(prices_path)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ConfigError(
            f"PRICES_PATH no es un archivo de precios válido: {str(prices_path)!r}"
        ) from error
    for name, model in models:
        if not prices.has_price(model):
            raise ConfigError(
                f"{name}={model!r} no tiene precio en PRICES_PATH "
                f"{str(prices_path)!r}"
            )


def _cost_settings(env):
    """Lee y valida las variables de modelos y palancas de costo.

    :param env: Variables de entorno
    :type env: Mapping
    :return: Argumentos de ``Config`` para los costos
    :rtype: dict
    :raises ConfigError: Si algún valor es inválido o un modelo no tiene precio
    """
    model_small = _text(env, "MODEL_SMALL", DEFAULT_MODEL_SMALL)
    model_large = _text(env, "MODEL_LARGE", DEFAULT_MODEL_LARGE)
    prices_path = Path(env.get("PRICES_PATH", DEFAULT_PRICES_PATH))
    _check_prices(
        prices_path, [("MODEL_SMALL", model_small), ("MODEL_LARGE", model_large)]
    )
    return {
        "model_small": model_small,
        "model_large": model_large,
        "routing": _boolean(env, "ROUTING", DEFAULT_ROUTING),
        "router_max_chars": _positive_int(
            env, "ROUTER_MAX_CHARS", DEFAULT_ROUTER_MAX_CHARS
        ),
        "history_window": _non_negative_int(
            env, "HISTORY_WINDOW", DEFAULT_HISTORY_WINDOW
        ),
        "model_max_tokens": _positive_int(
            env, "MODEL_MAX_TOKENS", DEFAULT_MODEL_MAX_TOKENS
        ),
        "model_temperature": _non_negative_float(
            env, "MODEL_TEMPERATURE", DEFAULT_MODEL_TEMPERATURE
        ),
        "cache_ttl_seconds": _non_negative_int(
            env, "CACHE_TTL_SECONDS", DEFAULT_CACHE_TTL_SECONDS
        ),
        "prices_path": prices_path,
        "max_history_messages": _non_negative_int(
            env, "MAX_HISTORY_MESSAGES", DEFAULT_MAX_HISTORY_MESSAGES
        ),
        "max_message_chars": _positive_int(
            env, "MAX_MESSAGE_CHARS", DEFAULT_MAX_MESSAGE_CHARS
        ),
    }


def _access_settings(env):
    """Lee el entorno, las claves por cliente y el límite de peticiones.

    Un ``ENVIRONMENT`` mal escrito impide arrancar, en vez de saltarse las
    reglas de producción. Los errores de ``API_KEYS`` nunca incluyen una clave.

    :param env: Variables de entorno
    :type env: Mapping
    :return: Argumentos de ``Config`` para el acceso
    :rtype: dict
    :raises ConfigError: Si algún valor es inválido
    """
    environment = _text(env, "ENVIRONMENT", DEFAULT_ENVIRONMENT).lower()
    if environment not in SUPPORTED_ENVIRONMENTS:
        raise ConfigError(
            f"ENVIRONMENT no soportado: {environment!r}; "
            f"valores permitidos: {', '.join(SUPPORTED_ENVIRONMENTS)}"
        )
    api_keys = parse_api_keys(str(env.get("API_KEYS", "")))
    return {
        "environment": environment,
        "api_keys": api_keys.keys_by_client,
        "api_scopes": api_keys.scopes_by_client,
        "rate_limit_per_minute": _positive_int(
            env, "RATE_LIMIT_PER_MINUTE", DEFAULT_RATE_LIMIT_PER_MINUTE
        ),
    }


def _choice(env, name, choices):
    """Lee una variable que solo admite unos valores; el primero es el de omisión.

    :param env: Variables de entorno
    :type env: Mapping
    :param name: Nombre de la variable
    :type name: str
    :param choices: Valores permitidos; el primero es el de omisión
    :type choices: tuple
    :return: El valor validado, en minúsculas
    :rtype: str
    :raises ConfigError: Si el valor no es uno de los permitidos
    """
    raw = env.get(name, choices[0])
    value = str(raw).strip().lower()
    if value not in choices:
        raise ConfigError(
            f"{name} debe ser {' o '.join(choices)}; se recibió {raw!r}"
        )
    return value


def _guardrail_settings(env):
    """Lee los modos de los guardrails de datos personales e inyección.

    :param env: Variables de entorno
    :type env: Mapping
    :return: Argumentos de ``Config`` para los guardrails
    :rtype: dict
    :raises ConfigError: Si ``PII_MODE`` o ``INJECTION_MODE`` no son válidos
    """
    return {
        "pii_mode": _choice(env, "PII_MODE", PII_MODES),
        "injection_mode": _choice(env, "INJECTION_MODE", INJECTION_MODES),
    }


def _agent_settings(env):
    """Lee y valida las variables del sistema multi-agente y su resiliencia.

    :param env: Variables de entorno
    :type env: Mapping
    :return: Argumentos de ``Config`` para los agentes
    :rtype: dict
    :raises ConfigError: Si algún valor es inválido
    """
    retries = _non_negative_int(env, "MODEL_RETRIES", DEFAULT_MODEL_RETRIES)
    if retries > MAX_MODEL_RETRIES:
        raise ConfigError(
            f"MODEL_RETRIES debe ser un entero de 0 a {MAX_MODEL_RETRIES}; "
            f"se recibió {env.get('MODEL_RETRIES')!r}"
        )
    return {
        "multi_agent": _boolean(env, "MULTI_AGENT", DEFAULT_MULTI_AGENT),
        "model_retries": retries,
        "retry_backoff_ms": _non_negative_int(
            env, "RETRY_BACKOFF_MS", DEFAULT_RETRY_BACKOFF_MS
        ),
        "max_answer_chars": _positive_int(
            env, "MAX_ANSWER_CHARS", DEFAULT_MAX_ANSWER_CHARS
        ),
        "fake_latency_ms": _non_negative_int(
            env, "FAKE_LATENCY_MS", DEFAULT_FAKE_LATENCY_MS
        ),
    }


def _answer_cache_settings(env):
    """Lee y valida las variables de la caché de respuestas.

    :param env: Variables de entorno
    :type env: Mapping
    :return: Argumentos de ``Config`` para la caché de respuestas
    :rtype: dict
    :raises ConfigError: Si el TTL es negativo o el tamaño no es mayor que cero
    """
    return {
        "answer_cache_ttl_seconds": _non_negative_int(
            env, "ANSWER_CACHE_TTL_SECONDS", DEFAULT_ANSWER_CACHE_TTL_SECONDS
        ),
        "answer_cache_size": _positive_int(
            env, "ANSWER_CACHE_SIZE", DEFAULT_ANSWER_CACHE_SIZE
        ),
    }


def load_config(env=None):
    """Construye y valida la configuración a partir de variables de entorno.

    Al final aplica ``enforce_compliance``: con ``ENVIRONMENT=production`` una
    configuración insegura tampoco arranca.

    :param env: Variables de entorno; si es ``None`` se usa ``os.environ``
    :type env: Mapping or None
    :return: Configuración validada
    :rtype: Config
    :raises ConfigError: Si algún valor es inválido o, en producción, si alguna
        regla de compliance no se cumple
    """
    source: Mapping = os.environ if env is None else env

    provider = _text(source, "MODEL_PROVIDER", DEFAULT_MODEL_PROVIDER)
    if provider not in SUPPORTED_PROVIDERS:
        raise ConfigError(
            f"MODEL_PROVIDER no soportado: {provider!r}; "
            f"valores permitidos: {', '.join(SUPPORTED_PROVIDERS)}"
        )

    max_steps = _positive_int(source, "AGENT_MAX_STEPS", DEFAULT_AGENT_MAX_STEPS)
    max_chars = _positive_int(
        source, "MAX_QUESTION_CHARS", DEFAULT_MAX_QUESTION_CHARS
    )

    employees_path = Path(source.get("EMPLOYEES_PATH", DEFAULT_EMPLOYEES_PATH))
    if not employees_path.is_file():
        raise ConfigError(
            f"EMPLOYEES_PATH no apunta a un archivo existente: {str(employees_path)!r}"
        )

    config = Config(
        model_provider=provider,
        agent_max_steps=max_steps,
        max_question_chars=max_chars,
        employees_path=employees_path,
        **_observability_settings(source),
        **_cloudflare_settings(source, provider),
        **_cost_settings(source),
        **_access_settings(source),
        **_agent_settings(source),
        **_answer_cache_settings(source),
        **_guardrail_settings(source),
    )
    enforce_compliance(config)
    return config
