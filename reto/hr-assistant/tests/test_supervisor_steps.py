"""Pasos de los escenarios de ``features/supervisor.feature`` con pytest-bdd.

Usan el modelo simulado con sus papeles (supervisor y especialistas): la
aplicación se crea sin inyectar modelo.
"""

from conftest import find_events
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("features/supervisor.feature")


def _names(text):
    """Convierte ``"a, b"`` en ``["a", "b"]``."""
    return [name.strip() for name in text.split(",") if name.strip()]


@given("the HR assistant is running", target_fixture="client")
def running_assistant(make_client):
    """Aplicación con la configuración por omisión (``MULTI_AGENT=true``)."""
    return make_client()


@given("the HR assistant is running with a captured log", target_fixture="client")
def running_with_captured_log(make_observed_client):
    """Aplicación con reloj fijo y log en memoria."""
    return make_observed_client()


@given(
    parsers.parse('the HR assistant is running with {name} set to "{value}"'),
    target_fixture="client",
)
def running_with_setting(make_client, name, value):
    """Aplicación con una variable de entorno cambiada."""
    return make_client(**{name: value})


@when(parsers.parse('I ask "{question}"'), target_fixture="response")
def ask(client, question):
    """Envía una pregunta sin historial."""
    return client.post("/ask", json={"question": question})


@then(parsers.parse("the response status is {status:d}"))
def response_status(response, status):
    """Comprueba el código HTTP."""
    assert response.status_code == status


@then(parsers.parse('the agents used are "{agents}"'))
def agents_used_are(response, agents):
    """``agents_used`` dice qué especialistas respondieron, en orden."""
    assert response.json()["agents_used"] == _names(agents)


@then("no agents were used")
def no_agents_used(response):
    """El supervisor contestó solo, sin especialistas ni herramientas."""
    body = response.json()
    assert body["agents_used"] == []
    assert body["tools_used"] == []


@then(parsers.parse('the supervisor route is "{route}"'))
def supervisor_route_is(response, route):
    """``supervisor_route`` dice cómo decidió el supervisor."""
    assert response.json()["supervisor_route"] == route


@then(parsers.parse('the tools used are "{tools}"'))
def tools_used_are(response, tools):
    """Las herramientas de los especialistas, en el orden de la respuesta."""
    assert response.json()["tools_used"] == _names(tools)


@then(parsers.parse('the answer is "{text}"'))
def answer_is(response, text):
    """Comprueba la respuesta exacta."""
    assert response.json()["answer"] == text


@then("the review passed without issues")
def review_passed(response):
    """El revisor no encontró nada (los mensajes fijos no se revisan por ids)."""
    assert response.json()["review"] == {"passed": True, "issues": []}


@then(
    parsers.parse(
        'the first answer line mentions "{first}" and the second "{second}"'
    )
)
def answer_lines_in_order(response, first, second):
    """Primero la respuesta de empleados y después la de departamentos."""
    lines = response.json()["answer"].split("\n")
    assert len(lines) == 2
    assert first in lines[0]
    assert second in lines[1]


@then(parsers.parse("the steps are {steps:d}"))
def steps_are(response, steps):
    """Los pasos suman los de cada especialista; la regla no llama al modelo."""
    body = response.json()
    assert body["steps"] == steps
    assert body["input_tokens"] > 0
    assert body["cost_usd"] > 0


@then(
    parsers.parse(
        'the log has a delegation audit for "{first}" and "{second}"'
    )
)
def delegation_audits(log_stream, first, second):
    """Un ``audit`` de ``delegation`` por cada especialista al que delega."""
    delegations = find_events(log_stream, "audit", action="delegation")
    assert sorted(event["agent"] for event in delegations) == sorted(
        [first, second]
    )
    for event in delegations:
        assert event["client"] == "test-client"
