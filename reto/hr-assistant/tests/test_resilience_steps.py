"""Pasos de los escenarios de ``features/resilience.feature`` con pytest-bdd.

La espera de los reintentos se inyecta en ``create_app(sleep=...)``: la prueba
guarda los segundos pedidos y nunca duerme.
"""

import pytest
from conftest import LARGE_MODEL, SMALL_MODEL, SpyModel, find_events
from pytest_bdd import given, parsers, scenarios, then, when

from app.llm import ModelUnavailable

scenarios("features/resilience.feature")


class FlakyModel(SpyModel):
    """Modelo simulado que lanza ``ModelUnavailable`` en sus primeras llamadas.

    :param failures: Llamadas que fallan antes de responder; ``None`` falla siempre
    :type failures: int or None
    """

    def __init__(self, failures):
        super().__init__()
        self._failures = failures
        self.attempts = 0

    def complete(self, messages):
        """Falla mientras queden fallos; después responde como el simulado."""
        self.attempts += 1
        if self._failures is None or self.attempts <= self._failures:
            raise ModelUnavailable("el modelo no respondió")
        return super().complete(messages)


@pytest.fixture
def waits():
    """Segundos que la aplicación pidió esperar, en orden."""
    return []


@given(
    parsers.parse("the HR assistant is running with a model that fails {count:d} time"),
    target_fixture="client",
)
def running_with_flaky_model(make_observed_client, waits, count):
    """El modelo falla ``count`` veces y después responde."""
    return make_observed_client(model=FlakyModel(count), sleep=waits.append)


@given(
    "the HR assistant is running with a model that always fails",
    target_fixture="client",
)
def running_with_dead_model(make_observed_client, waits):
    """Los dos modelos fallan siempre."""
    return make_observed_client(model=FlakyModel(None), sleep=waits.append)


@when(
    parsers.parse('I ask "{question}" with the request id "{request_id}"'),
    target_fixture="response",
)
def ask_with_request_id(client, question, request_id):
    """Envía una pregunta con el encabezado ``X-Request-ID``."""
    return client.post(
        "/ask", json={"question": question}, headers={"X-Request-ID": request_id}
    )


@then(parsers.parse("the response status is {status:d}"))
def response_status(response, status):
    """Comprueba el código HTTP."""
    assert response.status_code == status


@then(parsers.parse('the answer contains "{text}"'))
def answer_contains(response, text):
    """Comprueba que la respuesta incluye un texto."""
    assert text in response.json()["answer"]


@then(parsers.parse('the waits were "{seconds}" seconds'))
def waits_were(waits, seconds):
    """``RETRY_BACKOFF_MS * 2 ** (n - 1)``: 200 y 400 ms por modelo."""
    expected = [float(value) for value in seconds.split(",")]
    assert waits == pytest.approx(expected)


@then("the log has no fallback event")
def no_fallback(log_stream):
    """Si el reintento basta, no se cambia de modelo."""
    assert find_events(log_stream, "fallback") == []


@then(
    parsers.parse(
        'the log has a fallback event of "{agent}" from the small to the large model'
    )
)
def fallback_event(log_stream, agent):
    """El evento ``fallback`` dice el agente, los dos modelos y el tipo de error."""
    (event,) = find_events(log_stream, "fallback")
    assert event["agent"] == agent
    assert event["from_model"] == SMALL_MODEL
    assert event["to_model"] == LARGE_MODEL
    assert event["error_type"] == "ModelUnavailable"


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
    """El evento ``error`` lleva el tipo de la excepción, una sola vez."""
    errors = find_events(log_stream, "error", request_id=request_id)
    assert [event["error_type"] for event in errors] == [error_type]
