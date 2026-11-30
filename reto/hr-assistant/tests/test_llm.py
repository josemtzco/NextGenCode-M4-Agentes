"""Pruebas de ``app.llm``: modelo simulado con nombre y modelo real por AI Gateway.

``GatewayModel`` se prueba con ``httpx.MockTransport``: ninguna prueba sale a la red.
"""

import json

import httpx
import pytest
from conftest import (
    AIG_HEADER,
    AIG_TOKEN,
    CF_TOKEN,
    GATEWAY_ENV,
    GATEWAY_URL,
    LARGE_MODEL,
    SMALL_MODEL,
    gateway_reply,
    make_env,
    mock_http_client,
)

from app.config import load_config
from app.llm import FakeModel, GatewayModel, ModelUnavailable, build_models

DEPARTMENTS = ["Tecnología", "Ventas", "Finanzas"]
QUESTION = [{"role": "user", "content": "¿Quién es EMP-0004?"}]


def make_gateway(handler, **overrides):
    """Arma un ``GatewayModel`` del modelo chico con un HTTP simulado."""
    config = load_config(make_env(**GATEWAY_ENV, **overrides))
    return GatewayModel(SMALL_MODEL, config, mock_http_client(handler))


def test_tool_result_is_answered_before_looking_for_an_id():
    """La regla 1 gana a la 2 aunque el resultado contenga un id ``EMP-``."""
    model = FakeModel(name=SMALL_MODEL, departments=DEPARTMENTS)
    messages = [
        {"role": "user", "content": "¿Quién es EMP-0004?"},
        {"role": "user", "content": "Resultado de la herramienta: EMP-0004 Jorge"},
    ]

    completion = model.complete(messages)

    assert json.loads(completion.text) == {
        "answer": "Según el directorio: EMP-0004 Jorge"
    }


def test_tokens_are_counted_as_words():
    """Entrada: palabras de todos los mensajes; salida: palabras de su respuesta."""
    model = FakeModel(name=SMALL_MODEL, departments=DEPARTMENTS)
    messages = [
        {"role": "user", "content": "hola a todos"},
        {"role": "assistant", "content": "buenas"},
        {"role": "user", "content": "una pregunta cualquiera"},
    ]

    completion = model.complete(messages)

    assert completion.input_tokens == 7
    assert completion.output_tokens == len(completion.text.split())


def test_fake_provider_builds_one_named_model_per_size_that_is_never_cached():
    """Con ``fake`` hay dos modelos llamados como ``MODEL_SMALL`` y ``MODEL_LARGE``."""
    config = load_config(make_env())

    models = build_models(config, DEPARTMENTS)

    assert set(models) == {SMALL_MODEL, LARGE_MODEL}
    for name, model in models.items():
        assert model.name == name
        assert model.complete(QUESTION).cached is False


def test_gateway_sends_the_chat_request_to_the_cloudflare_url():
    """URL, ``Bearer``, cuerpo con tope y temperatura, y sin caché por omisión."""
    seen = []

    def handler(request):
        seen.append(request)
        return gateway_reply('{"answer": "hola"}')

    make_gateway(handler).complete(QUESTION)

    assert len(seen) == 1
    request = seen[0]
    body = json.loads(request.content)
    assert str(request.url) == GATEWAY_URL
    assert request.method == "POST"
    assert request.headers["Authorization"] == f"Bearer {CF_TOKEN}"
    assert "cf-aig-cache-ttl" not in request.headers
    assert body["model"] == SMALL_MODEL
    assert body["max_tokens"] == 300
    assert body["temperature"] == 0
    assert body["messages"][0]["role"] == "system"
    assert body["messages"][1:] == QUESTION


def test_cache_ttl_header_is_sent_when_the_ttl_is_positive():
    """Con ``CACHE_TTL_SECONDS`` mayor que 0 se pide el caché del gateway."""
    seen = []

    def handler(request):
        seen.append(request)
        return gateway_reply('{"answer": "hola"}')

    make_gateway(handler, CACHE_TTL_SECONDS="3600").complete(QUESTION)

    assert seen[0].headers["cf-aig-cache-ttl"] == "3600"


@pytest.mark.parametrize(
    ("cache_status", "cached"), [("HIT", True), ("MISS", False)]
)
def test_gateway_reads_usage_tokens_and_the_cache_status(cache_status, cached):
    """Los tokens salen de ``usage`` y ``HIT`` marca la llamada como cacheada."""
    model = make_gateway(
        lambda request: gateway_reply(
            '{"answer": "hola"}',
            cache_status=cache_status,
            prompt_tokens=42,
            completion_tokens=7,
        )
    )

    completion = model.complete(QUESTION)

    assert json.loads(completion.text) == {"answer": "hola"}
    assert completion.input_tokens == 42
    assert completion.output_tokens == 7
    assert completion.cached is cached


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ('Claro: {"answer": "Jorge"} listo', {"answer": "Jorge"}),
        ("Jorge Díaz trabaja en Ventas", {"answer": "Jorge Díaz trabaja en Ventas"}),
    ],
    ids=["embedded_object", "plain_text"],
)
def test_gateway_reply_outside_the_protocol_is_turned_into_json(content, expected):
    """Sin JSON puro, se extrae el primer objeto o el texto se toma como ``answer``."""
    model = make_gateway(lambda request: gateway_reply(content))

    completion = model.complete(QUESTION)

    assert json.loads(completion.text) == expected


def _raise_connect_error(request):
    raise httpx.ConnectError("connection refused", request=request)


def _raise_timeout(request):
    raise httpx.ReadTimeout("timed out", request=request)


@pytest.mark.parametrize(
    "handler",
    [
        _raise_connect_error,
        _raise_timeout,
        lambda request: httpx.Response(500, json={"error": "boom"}),
        lambda request: httpx.Response(200, json={"usage": {}}),
        lambda request: httpx.Response(
            200, json={"choices": [{"message": {"content": "hola"}}]}
        ),
    ],
    ids=["network", "timeout", "status_500", "no_choices", "no_usage"],
)
def test_every_gateway_failure_becomes_model_unavailable(handler):
    """Red, tiempo agotado, estado no 2xx o cuerpo incompleto dan el mismo error."""
    model = make_gateway(handler)

    with pytest.raises(ModelUnavailable) as error:
        model.complete(QUESTION)

    assert CF_TOKEN not in str(error.value)


def test_authenticated_gateway_sends_its_token_besides_the_api_token():
    """Con ``CF_AIG_TOKEN`` cada llamada lleva ``cf-aig-authorization``."""
    seen = []

    def handler(request):
        seen.append(request)
        return gateway_reply('{"answer": "hola"}')

    make_gateway(handler, CF_AIG_TOKEN=AIG_TOKEN).complete(QUESTION)

    assert seen[0].headers[AIG_HEADER] == f"Bearer {AIG_TOKEN}"
    assert seen[0].headers["Authorization"] == f"Bearer {CF_TOKEN}"


def test_gateway_token_header_is_not_sent_when_the_token_is_empty():
    """Con ``CF_AIG_TOKEN`` vacía no se manda el encabezado del gateway."""
    seen = []

    def handler(request):
        seen.append(request)
        return gateway_reply('{"answer": "hola"}')

    make_gateway(handler, CF_AIG_TOKEN="").complete(QUESTION)

    assert AIG_HEADER not in seen[0].headers


def test_rejected_gateway_token_never_appears_in_the_error():
    """Si el gateway rechaza la llamada, ``ModelUnavailable`` no muestra el token.

    El gateway simulado devuelve 401 y repite el encabezado recibido en su cuerpo,
    como haría un proveedor descuidado.
    """
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(401, text=request.headers.get(AIG_HEADER, ""))

    model = make_gateway(handler, CF_AIG_TOKEN=AIG_TOKEN)

    with pytest.raises(ModelUnavailable) as error:
        model.complete(QUESTION)

    assert seen[0].headers[AIG_HEADER] == f"Bearer {AIG_TOKEN}"
    assert AIG_TOKEN not in str(error.value)
    assert AIG_TOKEN not in repr(error.value)
