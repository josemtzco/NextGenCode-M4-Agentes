"""Pasos de los escenarios de ``features/observability.feature`` con pytest-bdd."""

import json
import uuid

from pytest_bdd import given, parsers, scenarios, then, when

from conftest import read_log

scenarios("features/observability.feature")


class FailingModel:
    """Modelo que siempre truena con un mensaje que no debe llegar al log."""

    def complete(self, messages):
        """Lanza ``RuntimeError`` en cada llamada."""
        raise RuntimeError(f"secret failure detail after {len(messages)} messages")


def _as_text(event):
    """Serializa un evento sin escapar acentos, para buscar texto en él."""
    return json.dumps(event, ensure_ascii=False)


def _events_for(log_stream, request_id):
    """Eventos del log que pertenecen a una petición."""
    return [e for e in read_log(log_stream) if e["request_id"] == request_id]


@given("the HR assistant is running with a captured log", target_fixture="client")
def running_with_captured_log(make_observed_client):
    """Aplicación con reloj fijo y log en memoria."""
    return make_observed_client()


@given(
    "the HR assistant is running with a model that fails", target_fixture="client"
)
def running_with_failing_model(make_observed_client):
    """Aplicación cuyo modelo lanza una excepción."""
    return make_observed_client(model=FailingModel())


@when(
    parsers.parse('I ask "{question}" with the request id "{request_id}"'),
    target_fixture="response",
)
def ask_with_request_id(client, question, request_id):
    """Envía una pregunta con el encabezado ``X-Request-ID``."""
    return client.post(
        "/ask", json={"question": question}, headers={"X-Request-ID": request_id}
    )


@when(parsers.parse('I open "{path}"'), target_fixture="response")
def open_path(client, path):
    """Hace un ``GET`` a la ruta indicada."""
    return client.get(path)


@then(parsers.parse("the response status is {status:d}"))
def response_status(response, status):
    """Comprueba el código HTTP."""
    assert response.status_code == status


@then("the X-Request-ID header is a UUID")
def header_is_uuid(response):
    """El id generado tiene forma de UUID."""
    uuid.UUID(response.headers["X-Request-ID"])


@then(parsers.parse('the X-Request-ID header is "{request_id}"'))
def header_is(response, request_id):
    """El encabezado devuelve el id esperado."""
    assert response.headers["X-Request-ID"] == request_id


@then(parsers.parse('the body request_id is "{request_id}"'))
def body_request_id_is(response, request_id):
    """El cuerpo de ``/ask`` también trae el id."""
    assert response.json()["request_id"] == request_id


@then(parsers.parse('the answer contains "{text}"'))
def answer_contains(response, text):
    """Comprueba que la respuesta incluye un texto."""
    assert text in response.json()["answer"]


@then(
    parsers.parse(
        'the log has the events "{first}", "{second}" and "{third}" for "{request_id}"'
    )
)
def log_has_events(log_stream, first, second, third, request_id):
    """Los tres tipos de evento de la petición quedan en el log, con el mismo id.

    Desde el reto hay varios ``audit`` (delegación y herramienta) y un
    ``agent_run`` por agente, así que se comparan los tipos y que ``request``
    cierre la petición.
    """
    names = [event["event"] for event in _events_for(log_stream, request_id)]
    assert set(names) == {first, second, third}
    assert names[-1] == third


@then(
    parsers.parse(
        'the audit event records the tool "{tool}" with employee_id "{employee_id}"'
    )
)
def audit_records_tool(log_stream, tool, employee_id):
    """El evento ``audit`` dice qué herramienta se llamó y con qué argumentos.

    Desde el reto hay otros ``audit`` (``startup``, ``delegation``); aquí solo se
    miran los de ``tool_call``.
    """
    audits = [
        e
        for e in read_log(log_stream)
        if e["event"] == "audit" and e["action"] == "tool_call"
    ]
    assert len(audits) == 1
    assert audits[0]["tool"] == tool
    assert audits[0]["args"] == {"employee_id": employee_id}


@then(
    parsers.parse(
        "the agent_run event counts {steps:d} steps for a question of "
        "{chars:d} characters"
    )
)
def agent_run_counts(log_stream, steps, chars):
    """El resumen ``agent_run`` de la petición lleva solo conteos de la corrida.

    Desde el reto hay un ``agent_run`` por agente; el resumen de la sesión 3 es
    el de ``agent: "ask"``.
    """
    (run,) = [
        e
        for e in read_log(log_stream)
        if e["event"] == "agent_run" and e.get("agent", "ask") == "ask"
    ]
    assert run["question_chars"] == chars
    assert run["history_messages"] == 0
    assert run["steps"] == steps
    assert run["tools"] == ["get_employee"]
    assert run["input_tokens"] > 0
    assert run["output_tokens"] > 0
    assert run["stopped"] is False


@then('every log line has ts, service "hr-assistant", event and request_id')
def every_line_has_common_fields(log_stream):
    """Cada línea trae los campos comunes; la hora sale del reloj inyectado.

    El ``audit`` de ``startup`` (reto) no pertenece a ninguna petición: su
    ``request_id`` es ``null``.
    """
    events = read_log(log_stream)
    assert events
    for event in events:
        assert event["ts"] == "2026-11-29T12:00:00+00:00"
        assert event["service"] == "hr-assistant"
        assert event["event"]
        if event.get("action") != "startup":
            assert event["request_id"]


@then(parsers.parse('no log line contains "{text}"'))
def no_line_contains(log_stream, text):
    """Ningún evento del log incluye el texto indicado."""
    for event in read_log(log_stream):
        assert text not in _as_text(event)


@then(parsers.parse('the body is an internal error for "{request_id}"'))
def body_is_internal_error(response, request_id):
    """El 500 no expone detalles y sí el id para soporte."""
    assert response.json() == {"detail": "internal error", "request_id": request_id}


ERROR_EVENT_STEP = (
    'the log has an error event of type "{error_type}" for "{request_id}"'
)


@then(parsers.parse(ERROR_EVENT_STEP))
def log_has_error_event(log_stream, error_type, request_id):
    """El evento ``error`` lleva el tipo de la excepción, no su mensaje."""
    errors = [
        e for e in _events_for(log_stream, request_id) if e["event"] == "error"
    ]
    assert len(errors) == 1
    assert errors[0]["error_type"] == error_type


@then("the metrics count at least 1 request with input tokens")
def metrics_count_requests(response):
    """Las métricas del proceso suman la pregunta anterior."""
    body = response.json()
    assert isinstance(body["pid"], int)
    assert body["requests"] >= 1
    assert body["tokens"]["input"] > 0
    assert body["tokens"]["output"] > 0
    assert body["error_rate"] == 0


@then("the metrics report p50, p95 and whether the SLO is met")
def metrics_report_latency_and_slo(response):
    """Las métricas traen percentiles y el estado del SLO."""
    body = response.json()
    assert body["latency_ms"]["p50"] >= 0
    assert body["latency_ms"]["p95"] >= body["latency_ms"]["p50"]
    assert body["slo"]["p95_ms_target"] == 2000
    assert isinstance(body["slo"]["met"], bool)


@then(parsers.parse('the page mentions "{text}"'))
def page_mentions(response, text):
    """La página web incluye el texto indicado."""
    assert response.headers["content-type"].startswith("text/html")
    assert text in response.text
