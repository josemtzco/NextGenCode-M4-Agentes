"""Pasos de los escenarios de ``features/pii.feature`` con pytest-bdd."""

import pytest
from conftest import AnswerModel, SpyModel, find_events, log_text
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("features/pii.feature")


@pytest.fixture
def spy():
    """Modelo simulado que guarda lo que recibe."""
    return SpyModel()


@given("the HR assistant is running with a spy model", target_fixture="client")
def running_with_spy(make_observed_client, spy):
    """Aplicación con ``PII_MODE=redact`` (por omisión)."""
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


@given(
    parsers.parse('the HR assistant is running with a model that answers "{answer}"'),
    target_fixture="client",
)
def running_with_fixed_answer(make_observed_client, answer):
    """El modelo contesta siempre el mismo texto."""
    return make_observed_client(model=AnswerModel(answer))


@when(parsers.parse('I ask "{question}"'), target_fixture="response")
def ask(client, question):
    """Envía una pregunta sin historial."""
    return client.post("/ask", json={"question": question})


@then(parsers.parse("the response status is {status:d}"))
def response_status(response, status):
    """Comprueba el código HTTP."""
    assert response.status_code == status


@then(parsers.parse('the answer contains "{text}"'))
def answer_contains(response, text):
    """Comprueba que la respuesta incluye un texto."""
    assert text in response.json()["answer"]


@then(parsers.parse('the answer is "{text}"'))
def answer_is(response, text):
    """Comprueba la respuesta exacta."""
    assert response.json()["answer"] == text


@then(parsers.parse('the model never saw "{text}"'))
def model_never_saw(spy, text):
    """La entrada se redacta antes de llegar a cualquier modelo."""
    assert spy.calls
    assert text not in spy.seen_text()
    assert "[EMAIL]" in spy.seen_text()


@then("the model was never called")
def model_never_called(spy):
    """En modo ``block`` no se llama a ningún modelo."""
    assert spy.calls == []


@then(parsers.parse('the body is exactly the detail "{detail}"'))
def body_is_detail(response, detail):
    """El cuerpo es un texto fijo, sin datos de la petición."""
    assert response.json() == {"detail": detail}


@then(parsers.parse('the review issues are "{issues}"'))
def review_issues_are(response, issues):
    """La redacción de salida queda en ``review`` y ya no pasa."""
    assert response.json()["review"] == {
        "passed": False,
        "issues": issues.split(", "),
    }


@then(
    parsers.parse(
        'the log has a pii_detected audit on "{where}" with types "{types}" '
        "and count {count:d}"
    )
)
def pii_audit(log_stream, where, types, count):
    """El evento dice dónde, qué tipos y cuántos; nunca el valor."""
    (event,) = find_events(log_stream, "audit", action="pii_detected", where=where)
    assert event["types"] == types.split(", ")
    assert event["count"] == count
    assert event["client"] == "test-client"


@then(parsers.parse('no log line contains "{text}"'))
def no_line_contains(log_stream, text):
    """Ningún evento del log incluye el texto indicado."""
    assert text not in log_text(log_stream)
