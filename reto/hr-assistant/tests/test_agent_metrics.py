"""Pruebas de ``agent_run`` por agente y de ``GET /metrics`` (spec/05-reto.md,
puntos 4.2 y 4.3)."""

import pytest
from conftest import (
    API_KEY_HEADER,
    EMPLOYEE_QUESTION,
    SAMPLE_EMAIL,
    SMALL_MODEL,
    TEST_CLIENT,
    find_events,
)

AGENT_RUN_FIELDS = {
    "agent",
    "steps",
    "tools",
    "input_tokens",
    "output_tokens",
    "cost_usd",
    "latency_ms",
    "stopped",
    "client",
    "model",
}
ERROR_TYPES = {
    "auth_failed",
    "forbidden",
    "rate_limited",
    "validation",
    "guardrail_blocked",
    "model_fallback",
    "model_unavailable",
    "internal",
}


def test_each_agent_emits_agent_run_with_model_null_when_it_did_not_call_it(
    make_observed_client, log_stream
):
    """Supervisor por regla y revisor no llaman al modelo; el resumen es ``ask``."""
    client = make_observed_client()

    client.post("/ask", json={"question": EMPLOYEE_QUESTION})

    runs = {event["agent"]: event for event in find_events(log_stream, "agent_run")}
    assert set(runs) == {"supervisor", "employee_agent", "reviewer", "ask"}
    for agent in ("supervisor", "employee_agent", "reviewer"):
        assert AGENT_RUN_FIELDS <= set(runs[agent]), agent
        assert runs[agent]["client"] == TEST_CLIENT
    assert runs["supervisor"]["model"] is None
    assert runs["reviewer"]["model"] is None
    assert runs["employee_agent"]["model"] == SMALL_MODEL
    assert runs["employee_agent"]["tools"] == ["get_employee"]
    assert runs["employee_agent"]["cost_usd"] > 0
    assert runs["ask"]["question_chars"] == len(EMPLOYEE_QUESTION)
    assert runs["ask"]["cost_usd"] == pytest.approx(
        runs["employee_agent"]["cost_usd"]
    )


def test_metrics_count_errors_by_type_cost_per_request_and_pii(make_observed_client):
    """Un 401, un 422 y dos respuestas 200, una con un correo."""
    client = make_observed_client()

    client.post("/ask", json={"question": "Hola"}, headers={API_KEY_HEADER: "nope"})
    client.post("/ask", json={"question": ""})
    client.post("/ask", json={"question": EMPLOYEE_QUESTION})
    client.post("/ask", json={"question": f"¿Quién es EMP-0001? {SAMPLE_EMAIL}"})
    metrics = client.get("/metrics").json()

    errors = metrics["errors_by_type"]
    assert set(errors) == ERROR_TYPES
    assert errors["auth_failed"] == 1
    assert errors["validation"] == 1
    assert sum(errors.values()) == 2
    assert metrics["cost_usd"] > 0
    assert metrics["cost_per_request_usd"] == pytest.approx(metrics["cost_usd"] / 2)
    assert metrics["pii_detections"] == {"email": 1}
