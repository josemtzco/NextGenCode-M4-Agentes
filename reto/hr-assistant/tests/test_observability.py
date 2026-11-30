"""Pruebas de ``app.observability``: logger JSON, reloj y métricas del proceso."""

import io
import json
from datetime import datetime, timedelta

import pytest
from conftest import FIXED_TS, FixedClock

from app.observability import JsonLogger, Metrics, SystemClock


def test_json_logger_writes_one_line_per_event_with_the_common_fields():
    """Cada evento es una línea JSON con ``ts``, ``service``, ``event`` e id."""
    stream = io.StringIO()
    logger = JsonLogger(stream, FixedClock(), "hr-test")

    logger.emit("request", "abc-1", method="GET", path="/health", status=200)
    logger.emit("error", "abc-2", error_type="KeyError")

    lines = stream.getvalue().splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0]) == {
        "ts": FIXED_TS,
        "service": "hr-test",
        "event": "request",
        "request_id": "abc-1",
        "method": "GET",
        "path": "/health",
        "status": 200,
    }
    assert json.loads(lines[1])["error_type"] == "KeyError"


def test_system_clock_reports_utc_iso_time_and_a_monotonic_counter():
    """El reloj real da la hora en ISO 8601 UTC y milisegundos que no retroceden."""
    clock = SystemClock()

    moment = datetime.fromisoformat(clock.now_iso().replace("Z", "+00:00"))
    first = clock.monotonic_ms()
    second = clock.monotonic_ms()

    assert moment.utcoffset() == timedelta(0)
    assert second >= first


def test_metrics_percentiles_use_the_nearest_rank():
    """Con latencias de 1 a 100 ms, el p50 es 50 y el p95 es 95."""
    metrics = Metrics()
    for latency in range(100, 0, -1):
        metrics.record_request(latency, 200)
    metrics.add_tokens(30, 7)

    snapshot = metrics.snapshot(4321, 2000)

    assert snapshot == {
        "pid": 4321,
        "requests": 100,
        "error_rate": 0.0,
        "latency_ms": {"p50": 50, "p95": 95},
        "tokens": {"input": 30, "output": 7},
        "cost_usd": 0.0,
        "slo": {"p95_ms_target": 2000, "met": True},
    }


def test_metrics_accumulate_the_cost_of_every_answer():
    """``add_cost`` suma el costo de cada corrida y ``snapshot`` lo reporta."""
    metrics = Metrics()

    metrics.add_cost(0.000125)
    metrics.add_cost(0.000375)
    metrics.add_cost(0.0)

    assert metrics.snapshot(1, 2000)["cost_usd"] == pytest.approx(0.0005)


def test_metrics_keep_only_the_last_1000_latencies():
    """Las latencias viejas salen de la ventana, pero el conteo sigue."""
    metrics = Metrics()
    for _ in range(1000):
        metrics.record_request(5000, 200)
    for _ in range(1000):
        metrics.record_request(10, 200)

    snapshot = metrics.snapshot(1, 2000)

    assert snapshot["requests"] == 2000
    assert snapshot["latency_ms"] == {"p50": 10, "p95": 10}


def test_metrics_without_requests_report_zeros_instead_of_failing():
    """Sin peticiones no hay división entre cero."""
    snapshot = Metrics().snapshot(1, 2000)

    assert snapshot["requests"] == 0
    assert snapshot["error_rate"] == 0.0
    assert snapshot["latency_ms"] == {"p50": 0, "p95": 0}


def test_error_rate_counts_only_server_errors():
    """Un 422 es culpa del cliente; solo los 5xx cuentan como error."""
    metrics = Metrics()
    for status in (200, 200, 422, 500):
        metrics.record_request(10, status)

    assert metrics.snapshot(1, 2000)["error_rate"] == 0.25


def test_slo_is_not_met_when_p95_equals_the_target():
    """``met`` exige que el p95 quede por debajo de la meta, no igual."""
    metrics = Metrics()
    metrics.record_request(2000, 200)

    assert metrics.snapshot(1, 2000)["slo"]["met"] is False
    assert metrics.snapshot(1, 2001)["slo"]["met"] is True
