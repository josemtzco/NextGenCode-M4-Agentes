"""Pasos de los escenarios de ``features/scopes.feature`` con pytest-bdd.

Dos clientes: ``asker`` sin scopes (vale ``ask``) y ``monitor`` con ``metrics``.
El cliente HTTP no manda clave por omisión: cada paso dice quién pregunta.
"""

from conftest import API_KEY_HEADER, ManualClock, find_events
from pytest_bdd import given, parsers, scenarios, then, when

from app.security import RateLimiter

scenarios("features/scopes.feature")

CLIENT_KEYS = {
    "asker": "asker-key-0123456789",
    "monitor": "monitor-key-0123456789",
}
SCOPED_API_KEYS = (
    f"asker:{CLIENT_KEYS['asker']},monitor:{CLIENT_KEYS['monitor']}:metrics"
)


@given(
    "the HR assistant is running for an asking client and a monitor",
    target_fixture="client",
)
def running_with_scopes(make_observed_client):
    """Aplicación con un cliente que pregunta y otro que lee métricas."""
    return make_observed_client(api_key=None, API_KEYS=SCOPED_API_KEYS)


@given(
    parsers.parse(
        "the HR assistant is running for an asking client and a monitor "
        "with a limit of {limit:d} question per minute"
    ),
    target_fixture="client",
)
def running_with_scopes_and_limit(make_observed_client, limit):
    """Lo mismo, con un limitador de reloj manual."""
    return make_observed_client(
        api_key=None,
        rate_limiter=RateLimiter(limit, ManualClock()),
        API_KEYS=SCOPED_API_KEYS,
    )


@when(
    parsers.parse('someone asks "{question}" with the key "{key}"'),
    target_fixture="response",
)
def ask_with_key(client, question, key):
    """Pregunta con una clave cualquiera."""
    return client.post(
        "/ask", json={"question": question}, headers={API_KEY_HEADER: key}
    )


@when(parsers.parse('"{name}" asks "{question}"'), target_fixture="response")
def client_asks(client, name, question):
    """Un cliente conocido pregunta con su clave."""
    return client.post(
        "/ask",
        json={"question": question},
        headers={API_KEY_HEADER: CLIENT_KEYS[name]},
    )


@when(parsers.parse('"{name}" opens "{path}"'), target_fixture="response")
def client_opens(client, name, path):
    """Un cliente conocido hace un ``GET`` con su clave."""
    return client.get(path, headers={API_KEY_HEADER: CLIENT_KEYS[name]})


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
        'the log has a forbidden audit for "{name}" on "{path}" missing "{scope}"'
    )
)
def forbidden_audit(log_stream, name, path, scope):
    """El evento ``forbidden`` dice el cliente, la ruta y el scope que faltó."""
    (event,) = find_events(log_stream, "audit", action="forbidden")
    assert event["client"] == name
    assert event["path"] == path
    assert event["scope"] == scope
    assert CLIENT_KEYS[name] not in str(event)
