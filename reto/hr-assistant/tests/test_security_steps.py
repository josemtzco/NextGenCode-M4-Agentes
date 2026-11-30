"""Pasos de los escenarios de ``features/security.feature`` con pytest-bdd.

La aplicación corre con dos clientes, ``alpha`` y ``beta``. El cliente HTTP no
manda clave por omisión: cada paso dice con qué clave pregunta. El limitador usa
un reloj manual, así la ventana de un minuto se recorre sin esperar.
"""

import json

import pytest
from conftest import (
    ALPHA_KEY,
    API_KEY_HEADER,
    BETA_KEY,
    ManualClock,
    read_log,
)
from pytest_bdd import given, parsers, scenarios, then, when

from app.security import RateLimiter

scenarios("features/security.feature")

CLIENT_KEYS = {"alpha": ALPHA_KEY, "beta": BETA_KEY}
API_KEYS_ENV = ",".join(f"{name}:{key}" for name, key in CLIENT_KEYS.items())


def _log_text(log_stream):
    """Cada línea del log como texto, sin escapar acentos."""
    return [json.dumps(event, ensure_ascii=False) for event in read_log(log_stream)]


@pytest.fixture
def limiter_clock():
    """Reloj del limitador; solo avanza cuando el escenario lo pide."""
    return ManualClock()


@given(
    'the HR assistant is running for the clients "alpha" and "beta"',
    target_fixture="client",
)
def running_for_two_clients(make_observed_client):
    """Aplicación con dos clientes y el límite por omisión."""
    return make_observed_client(api_key=None, API_KEYS=API_KEYS_ENV)


@given(
    parsers.parse(
        "the HR assistant is running with a limit of {limit:d} questions per minute"
    ),
    target_fixture="client",
)
def running_with_rate_limit(make_observed_client, limiter_clock, limit):
    """Aplicación con dos clientes y un limitador con reloj manual."""
    limiter = RateLimiter(limit, limiter_clock)
    return make_observed_client(
        api_key=None, rate_limiter=limiter, API_KEYS=API_KEYS_ENV
    )


@when(
    parsers.parse(
        'someone asks "{question}" without a key and the request id "{request_id}"'
    ),
    target_fixture="response",
)
def ask_without_key(client, question, request_id):
    """Pregunta sin el encabezado ``X-API-Key``."""
    return client.post(
        "/ask", json={"question": question}, headers={"X-Request-ID": request_id}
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


@when(
    parsers.parse('"{name}" asks "{question}" with the request id "{request_id}"'),
    target_fixture="response",
)
def client_asks_with_request_id(client, name, question, request_id):
    """Un cliente conocido pregunta con su clave."""
    headers = {API_KEY_HEADER: CLIENT_KEYS[name], "X-Request-ID": request_id}
    return client.post("/ask", json={"question": question}, headers=headers)


@when(
    parsers.parse('"{name}" asks "{question}" {count:d} times'),
    target_fixture="response",
)
def client_asks_many_times(client, name, question, count):
    """Un cliente pregunta varias veces seguidas; queda la última respuesta."""
    headers = {API_KEY_HEADER: CLIENT_KEYS[name]}
    responses = [
        client.post("/ask", json={"question": question}, headers=headers)
        for _ in range(count)
    ]
    return responses[-1]


@when(
    parsers.re(r'"(?P<name>[^"]+)" asks "(?P<question>[^"]+)" once(?: more)?'),
    target_fixture="response",
)
def client_asks_once(client, name, question):
    """Un cliente pregunta una vez."""
    headers = {API_KEY_HEADER: CLIENT_KEYS[name]}
    return client.post("/ask", json={"question": question}, headers=headers)


@when(parsers.parse('someone opens "{path}" without a key'), target_fixture="response")
def open_without_key(client, path):
    """Hace un ``GET`` sin clave."""
    return client.get(path)


@when(parsers.parse("the clock moves forward {seconds:d} seconds"))
def clock_moves_forward(limiter_clock, seconds):
    """Adelanta el reloj del limitador."""
    limiter_clock.advance(seconds)


@then(parsers.parse("the response status is {status:d}"))
def response_status(response, status):
    """Comprueba el código HTTP."""
    assert response.status_code == status


@then(parsers.parse('the body is exactly the detail "{detail}"'))
def body_is_detail(response, detail):
    """El cuerpo es un texto fijo, sin datos de la petición."""
    assert response.json() == {"detail": detail}


@then(parsers.parse('the X-Request-ID header is "{request_id}"'))
def header_is(response, request_id):
    """El rechazo también devuelve el id de la petición."""
    assert response.headers["X-Request-ID"] == request_id


@then("the response has an X-Request-ID header")
def has_request_id_header(response):
    """El rechazo pasa por el middleware de observabilidad."""
    assert response.headers.get("X-Request-ID")


@then("the Retry-After header is between 1 and 60 seconds")
def retry_after_is_valid(response):
    """``Retry-After`` dice cuántos segundos faltan, en entero."""
    assert 1 <= int(response.headers["Retry-After"]) <= 60


@then(parsers.parse('the request event for "{request_id}" has no client'))
def request_event_has_no_client(log_stream, request_id):
    """Un 401 queda en el log con ``client`` en ``null``."""
    (event,) = [
        e
        for e in read_log(log_stream)
        if e["event"] == "request" and e["request_id"] == request_id
    ]
    assert event["status"] == 401
    assert event["client"] is None


@then(
    parsers.parse(
        'the events request, agent_run and audit for "{request_id}" '
        'name the client "{name}"'
    )
)
def events_name_the_client(log_stream, request_id, name):
    """El nombre del cliente queda en cada evento de la petición."""
    events = {
        e["event"]: e for e in read_log(log_stream) if e["request_id"] == request_id
    }
    for event_name in ("request", "agent_run", "audit"):
        assert events[event_name]["client"] == name


@then(parsers.parse('no log line contains the key of "{name}"'))
def no_line_contains_client_key(log_stream, name):
    """La clave de un cliente nunca se escribe en el log."""
    lines = _log_text(log_stream)
    assert lines
    for line in lines:
        assert CLIENT_KEYS[name] not in line


@then(parsers.parse('no log line contains "{text}"'))
def no_line_contains(log_stream, text):
    """Ningún evento del log incluye el texto indicado."""
    for line in _log_text(log_stream):
        assert text not in line
