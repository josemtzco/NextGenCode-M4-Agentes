"""Pasos de los escenarios de ``features/ask.feature`` con pytest-bdd."""

from pytest_bdd import given, parsers, scenarios, then, when

scenarios("features/ask.feature")


@given("the HR assistant is running", target_fixture="client")
def running_assistant(make_client):
    """Aplicación con la configuración por omisión y los datos del producto."""
    return make_client()


@given(
    parsers.parse("the HR assistant is running with {name} set to {value}"),
    target_fixture="client",
)
def running_assistant_with(make_client, name, value):
    """Aplicación con una variable de entorno cambiada."""
    return make_client(**{name: value})


@when(parsers.parse('I ask "{question}"'), target_fixture="response")
def ask(client, question):
    """Envía una pregunta sin historial."""
    return client.post("/ask", json={"question": question})


@when("I ask an empty question", target_fixture="response")
def ask_empty(client):
    """Envía una pregunta vacía."""
    return client.post("/ask", json={"question": ""})


@when(
    parsers.parse("I ask a question of {length:d} characters"),
    target_fixture="response",
)
def ask_long(client, length):
    """Envía una pregunta del largo indicado."""
    return client.post("/ask", json={"question": "x" * length})


@when(parsers.parse('I open "{path}"'), target_fixture="response")
def open_path(client, path):
    """Hace un ``GET`` a la ruta indicada."""
    return client.get(path)


@then(parsers.parse("the response status is {status:d}"))
def response_status(response, status):
    """Comprueba el código HTTP."""
    assert response.status_code == status


@then(parsers.parse('the answer starts with "{prefix}"'))
def answer_starts_with(response, prefix):
    """Comprueba el inicio de la respuesta."""
    assert response.json()["answer"].startswith(prefix)


@then(parsers.parse('the answer contains "{text}"'))
def answer_contains(response, text):
    """Comprueba que la respuesta incluye un texto."""
    assert text in response.json()["answer"]


@then(parsers.parse('the answer is "{text}"'))
def answer_is(response, text):
    """Comprueba la respuesta exacta."""
    assert response.json()["answer"] == text


@then(parsers.parse('the tools used are "{tool}"'))
def tools_used_are(response, tool):
    """Comprueba que se usó una sola herramienta."""
    assert response.json()["tools_used"] == [tool]


@then("no tools were used")
def no_tools_used(response):
    """Comprueba que no se usó ninguna herramienta."""
    assert response.json()["tools_used"] == []


@then(
    parsers.re(r"the agent took (?P<steps>\d+) steps?"),
    converters={"steps": int},
)
def agent_took_steps(response, steps):
    """Comprueba las vueltas del bucle y que los tokens se informan."""
    body = response.json()
    assert body["steps"] == steps
    assert body["input_tokens"] > 0
    assert body["output_tokens"] > 0


@then(parsers.parse('the health status is "{status}" with an integer pid'))
def health_status(response, status):
    """Comprueba el cuerpo de ``GET /health``."""
    body = response.json()
    assert body["status"] == status
    assert isinstance(body["pid"], int)


@then(parsers.parse('the page has the test ids "{first}", "{second}" and "{third}"'))
def page_has_test_ids(response, first, second, third):
    """Comprueba que la página trae los controles de la conversación."""
    assert response.headers["content-type"].startswith("text/html")
    for test_id in (first, second, third):
        assert f'data-testid="{test_id}"' in response.text
