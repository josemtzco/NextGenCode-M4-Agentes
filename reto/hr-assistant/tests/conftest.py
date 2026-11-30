"""Fixtures compartidas por las pruebas del HR Assistant.

Las pruebas arman la aplicación con ``create_app()`` y una configuración construida
a partir de un diccionario de variables de entorno, nunca del entorno real.
"""

import io
import json
import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

PRODUCT_DIR = Path(__file__).resolve().parent.parent
if str(PRODUCT_DIR) not in sys.path:
    sys.path.insert(0, str(PRODUCT_DIR))

# El paquete app solo es importable después de agregar PRODUCT_DIR a sys.path.
# pylint: disable=wrong-import-position
from app.config import load_config  # noqa: E402
from app.main import create_app  # noqa: E402

# pylint: enable=wrong-import-position

EMPLOYEES_PATH = PRODUCT_DIR / "data" / "employees.json"
PRICES_PATH = PRODUCT_DIR / "data" / "model_prices.json"
INDEX_HTML = PRODUCT_DIR / "app" / "static" / "index.html"
FIXED_TS = "2026-11-29T12:00:00+00:00"
SMALL_MODEL = "@cf/meta/llama-3.1-8b-instruct-fast"
LARGE_MODEL = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
CF_TOKEN = "cf-secret-token-123"
# Token del gateway autenticado (``CF_AIG_TOKEN``): secreto y opcional.
AIG_TOKEN = "aig-secret-token-456"
AIG_HEADER = "cf-aig-authorization"
GATEWAY_ENV = {
    "MODEL_PROVIDER": "gateway",
    "CF_ACCOUNT_ID": "acct-123",
    "CF_GATEWAY_ID": "gw-test",
    "CF_API_TOKEN": CF_TOKEN,
}
GATEWAY_URL = (
    "https://gateway.ai.cloudflare.com/v1/acct-123/gw-test"
    "/workers-ai/v1/chat/completions"
)
# Cliente y clave de prueba (sesión 4): no son secretos, solo existen aquí.
# La clave tiene 16 o más caracteres para cumplir también la regla de producción.
API_KEY_HEADER = "X-API-Key"
TEST_CLIENT = "test-client"
TEST_API_KEY = "test-key-0123456789abcdef"
ALPHA_KEY = "alpha-key-0123456789"
BETA_KEY = "beta-key-0123456789"
# Historial de cuatro mensajes que comparten las pruebas de la ventana.
FOUR_MESSAGE_HISTORY = (
    {"role": "user", "content": "uno"},
    {"role": "assistant", "content": "dos"},
    {"role": "user", "content": "tres"},
    {"role": "assistant", "content": "cuatro"},
)


def gateway_reply(
    content, cache_status="MISS", prompt_tokens=12, completion_tokens=3
):
    """Arma una respuesta 200 del gateway con el formato compatible con OpenAI.

    :param content: Texto que devuelve el modelo
    :type content: str
    :param cache_status: Valor del encabezado ``cf-aig-cache-status``
    :type cache_status: str
    :param prompt_tokens: Tokens de entrada que informa ``usage``
    :type prompt_tokens: int
    :param completion_tokens: Tokens de salida que informa ``usage``
    :type completion_tokens: int
    :return: Respuesta HTTP simulada
    :rtype: httpx.Response
    """
    body = {
        "choices": [{"message": {"role": "assistant", "content": content}}],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
        },
    }
    headers = {"cf-aig-cache-status": cache_status}
    return httpx.Response(200, json=body, headers=headers)


def mock_http_client(handler):
    """Cliente ``httpx`` que nunca sale a la red: ``handler`` contesta cada petición.

    :param handler: Función que recibe ``httpx.Request`` y devuelve ``httpx.Response``
    :type handler: callable
    :return: Cliente con ``httpx.MockTransport``
    :rtype: httpx.Client
    """
    return httpx.Client(transport=httpx.MockTransport(handler))


class FixedClock:
    """Reloj de prueba: hora fija y un contador que avanza 5 ms por lectura."""

    def __init__(self):
        self._ms = 0.0

    def now_iso(self):
        """Devuelve siempre la misma hora ISO 8601 en UTC."""
        return FIXED_TS

    def monotonic_ms(self):
        """Avanza 5 ms en cada lectura."""
        self._ms += 5.0
        return self._ms


class ManualClock:
    """Reloj de prueba que solo avanza cuando la prueba lo pide.

    Lo usa el limitador de peticiones: la ventana de 60 s se recorre sin esperar.
    """

    def __init__(self):
        self._ms = 0.0

    def now_iso(self):
        """Devuelve siempre la misma hora ISO 8601 en UTC."""
        return FIXED_TS

    def monotonic_ms(self):
        """Devuelve el contador actual, sin avanzarlo."""
        return self._ms

    def advance(self, seconds):
        """Adelanta el reloj.

        :param seconds: Segundos que avanza el contador
        :type seconds: float
        """
        self._ms += seconds * 1000.0


def read_log(stream):
    """Convierte el log capturado en una lista de eventos.

    :param stream: Flujo en memoria donde escribió el logger
    :type stream: io.StringIO
    :return: Un diccionario por línea
    :rtype: list
    """
    return [json.loads(line) for line in stream.getvalue().splitlines() if line]


def make_env(**overrides):
    """Devuelve variables de entorno de prueba con la ruta absoluta de los datos.

    Desde la sesión 4 incluye ``API_KEYS`` con el cliente de prueba, para que
    ``/ask`` y ``/metrics`` respondan en las pruebas de las sesiones anteriores.

    :param overrides: Variables que reemplazan a las de omisión
    :type overrides: str
    :return: Diccionario de variables de entorno
    :rtype: dict
    """
    env = {
        "EMPLOYEES_PATH": str(EMPLOYEES_PATH),
        "PRICES_PATH": str(PRICES_PATH),
        "API_KEYS": f"{TEST_CLIENT}:{TEST_API_KEY}",
    }
    env.update(overrides)
    return env


def key_headers(api_key):
    """Encabezados por omisión del cliente de prueba.

    :param api_key: Clave que se manda en ``X-API-Key``; ``None`` no manda ninguna
    :type api_key: str or None
    :return: Encabezados del ``TestClient``
    :rtype: dict
    """
    return {} if api_key is None else {API_KEY_HEADER: api_key}


@pytest.fixture
def make_client():
    """Fábrica de clientes HTTP sobre una aplicación recién creada.

    El cliente manda la clave de prueba en ``X-API-Key`` en cada petición.

    :return: Función que recibe variables de entorno y devuelve un ``TestClient``
    :rtype: callable
    """

    def _make(**overrides):
        config = load_config(make_env(**overrides))
        return TestClient(create_app(config=config), headers=key_headers(TEST_API_KEY))

    return _make


@pytest.fixture
def log_stream():
    """Flujo en memoria donde la aplicación escribe su log JSON."""
    return io.StringIO()


@pytest.fixture
def make_observed_client(log_stream):
    """Fábrica de clientes con reloj fijo y log capturado en ``log_stream``.

    El cliente no relanza las excepciones del servidor, para poder ver el 500.
    Por omisión manda la clave de prueba; con ``api_key=None`` no manda ninguna.

    :return: Función que recibe un modelo, una clave y un limitador opcionales, y
        variables de entorno
    :rtype: callable
    """

    def _make(model=None, api_key=TEST_API_KEY, rate_limiter=None, **overrides):
        config = load_config(make_env(**overrides))
        dependencies = {
            "model": model,
            "clock": FixedClock(),
            "log_stream": log_stream,
        }
        if rate_limiter is not None:
            dependencies["rate_limiter"] = rate_limiter
        application = create_app(config=config, **dependencies)
        return TestClient(
            application,
            raise_server_exceptions=False,
            headers=key_headers(api_key),
        )

    return _make
