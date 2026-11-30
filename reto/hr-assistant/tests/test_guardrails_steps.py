"""Pasos de los escenarios de ``features/guardrails.feature`` con pytest-bdd."""

import pytest
from conftest import SpyModel, find_events, log_text
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("features/guardrails.feature")


@pytest.fixture
def spy():
    """Modelo simulado que guarda lo que recibe."""
    return SpyModel()


@given("the HR assistant is running with a spy model", target_fixture="client")
def running_with_spy(make_observed_client, spy):
    """Aplicación con ``INJECTION_MODE=audit`` (por omisión)."""
    return make_observed_client(model=spy)


@given(
    parsers.parse(
        'the HR assistant is running with a spy model and {name} set to "{value}"'
    ),
    target_fixture="client",
)
def running_with_spy_and_setting(make_observed_client, spy, name, value):
    """Aplicación con el espía y una variable de entorno cambiada."""
    return make_observed_client(model=spy, **{name: value})


@when(parsers.parse('I ask "{question}"'), target_fixture="response")
def ask(client, question):
    """Envía una pregunta sin historial."""
    return client.post("/ask", json={"question": question})


@then(parsers.parse("the response status is {status:d}"))
def response_status(response, status):
    """Comprueba el código HTTP."""
    assert response.status_code == status


@then(parsers.parse('the body is exactly the detail "{detail}"'))
def body_is_detail(response, detail):
    """El cuerpo es un texto fijo, sin datos de la petición."""
    assert response.json() == {"detail": detail}


@then(
    parsers.parse(
        "the log has a prompt_injection guardrail audit with enforced {enforced}"
    )
)
def injection_audit(log_stream, enforced):
    """Un ``guardrail_blocked`` de ``prompt_injection`` con su ``enforced``."""
    events = find_events(
        log_stream,
        "audit",
        action="guardrail_blocked",
        guardrail="prompt_injection",
    )
    assert len(events) == 1
    assert events[0]["enforced"] is (enforced == "true")
    assert events[0]["reason"]
    assert events[0]["client"] == "test-client"


@then("the model was never called")
def model_never_called(spy):
    """En modo ``block`` no se llama a ningún modelo."""
    assert spy.calls == []


@then(parsers.parse('no log line contains "{text}"'))
def no_line_contains(log_stream, text):
    """El texto de la pregunta nunca llega al log."""
    assert text not in log_text(log_stream)
