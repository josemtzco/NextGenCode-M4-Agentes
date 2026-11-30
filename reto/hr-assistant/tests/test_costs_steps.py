"""Pasos de los escenarios de ``features/costs.feature`` con pytest-bdd.

Los escenarios con gateway usan ``GatewayModel`` sobre ``httpx.MockTransport``:
nunca salen a la red ni gastan cuota.
"""

import json

import httpx
import pytest
from conftest import (
    AIG_HEADER,
    AIG_TOKEN,
    GATEWAY_ENV,
    SMALL_MODEL,
    gateway_reply,
    make_env,
    mock_http_client,
    read_log,
)
from pytest_bdd import given, parsers, scenarios, then, when

from app.config import load_config
from app.llm import GatewayModel

scenarios("features/costs.feature")


def _gateway_client(make_observed_client, handler, **overrides):
    """Aplicación con proveedor ``gateway`` cuyo HTTP contesta ``handler``.

    Estos escenarios son de la sesión 3: usan el agente único
    (``MULTI_AGENT=false``) y ``MODEL_RETRIES=0``, para que un gateway caído no
    espere entre reintentos.
    """
    env = {
        **GATEWAY_ENV,
        "MULTI_AGENT": "false",
        "MODEL_RETRIES": "0",
        **overrides,
    }
    config = load_config(make_env(**env))
    model = GatewayModel(SMALL_MODEL, config, mock_http_client(handler))
    return make_observed_client(model=model, **env)


@pytest.fixture
def gateway_requests():
    """Peticiones que recibió el gateway simulado."""
    return []


@given("the HR assistant is running with a captured log", target_fixture="client")
def running_with_captured_log(make_observed_client):
    """Aplicación con el modelo simulado, reloj fijo y log en memoria."""
    return make_observed_client()


@given(
    parsers.parse('the HR assistant is running with {name} set to "{value}"'),
    target_fixture="client",
)
def running_with_setting(make_observed_client, name, value):
    """Aplicación con una variable de entorno cambiada."""
    return make_observed_client(**{name: value})


@given(
    "the HR assistant is running with a gateway that answers 503",
    target_fixture="client",
)
def running_with_failing_gateway(make_observed_client):
    """El gateway responde 503 en cada llamada."""
    return _gateway_client(
        make_observed_client, lambda request: httpx.Response(503, text="down")
    )


@given(
    "the HR assistant is running with an authenticated gateway that answers 401",
    target_fixture="client",
)
def running_with_rejecting_authenticated_gateway(
    make_observed_client, gateway_requests
):
    """Gateway con ``CF_AIG_TOKEN`` que rechaza la llamada y repite el encabezado."""

    def handler(request):
        gateway_requests.append(request)
        return httpx.Response(401, text=request.headers.get(AIG_HEADER, ""))

    return _gateway_client(make_observed_client, handler, CF_AIG_TOKEN=AIG_TOKEN)


@given(
    "the HR assistant is running with a gateway that answers from its cache",
    target_fixture="client",
)
def running_with_cached_gateway(make_observed_client):
    """El gateway contesta una respuesta final marcada como ``HIT``."""
    content = json.dumps({"answer": "Hola desde el caché"})
    return _gateway_client(
        make_observed_client,
        lambda request: gateway_reply(
            content, cache_status="HIT", prompt_tokens=50, completion_tokens=10
        ),
    )


@when(
    parsers.parse('I ask "{question}" with the request id "{request_id}"'),
    target_fixture="response",
)
def ask_with_request_id(client, question, request_id):
    """Envía una pregunta con el encabezado ``X-Request-ID``."""
    return client.post(
        "/ask", json={"question": question}, headers={"X-Request-ID": request_id}
    )


@when(
    parsers.parse('I ask "{first}" and then "{second}"'),
    target_fixture="answers",
)
def ask_two_questions(client, first, second):
    """Envía dos preguntas y guarda sus cuerpos."""
    return [client.post("/ask", json={"question": q}).json() for q in (first, second)]


@when(parsers.parse('I open "{path}"'), target_fixture="response")
def open_path(client, path):
    """Hace un ``GET`` a la ruta indicada."""
    return client.get(path)


@then(parsers.parse("the response status is {status:d}"))
def response_status(response, status):
    """Comprueba el código HTTP."""
    assert response.status_code == status


@then(parsers.parse('the model is "{model}"'))
def model_is(response, model):
    """La respuesta dice qué modelo eligió el enrutador."""
    assert response.json()["model"] == model


@then(parsers.parse('the route is "{route}"'))
def route_is(response, route):
    """La respuesta dice por qué se eligió ese modelo."""
    assert response.json()["route"] == route


@then("the cost is greater than 0")
def cost_is_positive(response):
    """El modelo simulado cuesta según el precio de su nombre."""
    assert response.json()["cost_usd"] > 0


@then("the cost is 0")
def cost_is_zero(response):
    """Una llamada cacheada no cuesta."""
    assert response.json()["cost_usd"] == 0


@then(parsers.parse("the cached calls are {count:d}"))
def cached_calls_are(response, count):
    """``cached_calls`` cuenta las llamadas que salieron del caché."""
    assert response.json()["cached_calls"] == count


@then("the agent_run event reports the model, the route and the cost")
def agent_run_reports_cost(response, log_stream):
    """El resumen ``agent_run`` lleva los mismos datos de costo que la respuesta.

    Desde el reto hay un ``agent_run`` por agente; el resumen es el de
    ``agent: "ask"``.
    """
    body = response.json()
    (run,) = [
        e
        for e in read_log(log_stream)
        if e["event"] == "agent_run" and e.get("agent", "ask") == "ask"
    ]
    assert run["model"] == body["model"]
    assert run["route"] == body["route"]
    assert run["cached_calls"] == body["cached_calls"]
    assert run["cost_usd"] == pytest.approx(body["cost_usd"])


@then("the metrics cost_usd is the sum of both answers")
def metrics_add_up_cost(response, answers):
    """``/metrics`` acumula el costo de las respuestas de este proceso."""
    expected = sum(answer["cost_usd"] for answer in answers)
    assert expected > 0
    assert response.json()["cost_usd"] == pytest.approx(expected)


@then(parsers.parse('the body is "{detail}" for "{request_id}"'))
def body_is_error(response, detail, request_id):
    """El 502 no expone detalles del proveedor y sí el id para soporte."""
    assert response.json() == {"detail": detail, "request_id": request_id}


@then(
    parsers.parse(
        'the log has an error event of type "{error_type}" for "{request_id}"'
    )
)
def log_has_error_event(log_stream, error_type, request_id):
    """El evento ``error`` lleva el tipo de la excepción."""
    errors = [
        e
        for e in read_log(log_stream)
        if e["event"] == "error" and e["request_id"] == request_id
    ]
    assert [e["error_type"] for e in errors] == [error_type]


@then("the gateway received its token")
def gateway_received_its_token(gateway_requests):
    """Cada llamada al gateway autenticado lleva ``cf-aig-authorization``."""
    assert gateway_requests
    for request in gateway_requests:
        assert request.headers[AIG_HEADER] == f"Bearer {AIG_TOKEN}"


@then(parsers.parse('no log line contains "{text}"'))
def no_line_contains(log_stream, text):
    """Ningún evento del log incluye el texto indicado."""
    for event in read_log(log_stream):
        assert text not in json.dumps(event, ensure_ascii=False)
