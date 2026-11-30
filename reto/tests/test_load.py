"""Pruebas de la prueba de carga local, sin correr el producto."""

import asyncio
import json
from contextlib import contextmanager

import httpx

from verification import load


def summary(**changes):
    base = load.summarize([(200, 10.0), (200, 30.0)], 1.0)
    return {**base, **changes}


def test_percentile_uses_the_nearest_rank():
    values = [float(n) for n in range(1, 101)]
    assert load.percentile(values, 50) == 50
    assert load.percentile(values, 95) == 95
    assert load.percentile([], 95) == 0


def test_summarize_counts_statuses_errors_and_rate_limits():
    result = load.summarize([(200, 10.0), (429, 5.0), (503, 40.0), (None, 0.0)], 2.0)
    assert result["status_counts"] == {"200": 1, "429": 1, "503": 1}
    assert (result["ok"], result["rate_limited"], result["server_errors"]) == (1, 1, 1)
    assert result["transport_errors"] == 1
    assert result["latency_ms"]["max"] == 40.0
    assert result["rps"] == 2.0


def test_burst_sends_every_request_and_records_network_errors():
    seen = []

    def handler(request):
        seen.append(json.loads(request.content)["question"])
        if len(seen) == 3:
            raise httpx.ConnectError("caído", request=request)
        return httpx.Response(200, json={})

    async def run():
        transport = httpx.MockTransport(handler)
        client = httpx.AsyncClient(transport=transport, base_url="http://x")
        async with client:
            return await load.burst(client, 5, 2)

    results = asyncio.run(run())
    assert len(results) == 5 and len(seen) == 5
    assert [status for status, _ in results].count(None) == 1
    assert set(seen) <= set(load.QUESTIONS)


def test_a_healthy_run_has_no_problems():
    assert not load.problems(summary(), summary(rate_limited=3))


def test_server_errors_slow_p95_and_missing_429_are_problems():
    slow = summary(server_errors=1, rate_limited=2,
                   latency_ms={"p50": 1, "p95": load.SLO_P95_MS, "max": 1})
    found = load.problems(slow, summary())
    assert len(found) == 4


def test_scenario_starts_the_product_once_and_measures_it(monkeypatch):
    started = []

    @contextmanager
    def fake_product(port, **env):
        started.append((port, env))
        yield httpx.Client(base_url="http://127.0.0.1:1")

    async def fake_burst(_client, total, _concurrency):
        return [(200, 5.0)] * total

    monkeypatch.setattr(load, "running_product", fake_product)
    monkeypatch.setattr(load, "burst", fake_burst)
    result = load.scenario(9999, {"A": "1"}, 3, 2)
    assert started == [(9999, {"A": "1"})]
    assert result["ok"] == 3


def test_main_writes_the_report_and_fails_without_429(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(load, "scenario", lambda *_args: summary())
    monkeypatch.setattr(load, "REPORT", tmp_path / "load-report.json")
    assert load.main() == 1
    saved = json.loads((tmp_path / "load-report.json").read_text("utf-8"))
    assert saved["passed"] is False
    assert "abuse" in capsys.readouterr().out
