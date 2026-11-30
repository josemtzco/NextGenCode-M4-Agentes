"""Pruebas de la regla de costo y calidad, sin correr el producto."""

import json as jsonlib
from contextlib import contextmanager

from verification import evaluate


class FakeClient:
    """Cliente que responde siempre lo mismo, para medir sin servidor."""

    def __init__(self, answer, cost, route="rule:employees"):
        self.answer, self.cost, self.route = answer, cost, route
        self.sent = []

    def post(self, _path, json):
        self.sent.append(json)
        return self

    def json(self):
        return {"answer": self.answer, "cost_usd": self.cost, "input_tokens": 10,
                "supervisor_route": self.route}


def test_must_include_needs_every_text():
    case = {"must_include": ["Ana", "Jorge"]}
    assert evaluate.is_correct("Ana y Jorge", case)
    assert not evaluate.is_correct("Ana", case)


def test_any_of_needs_one_text_ignoring_case():
    assert evaluate.is_correct("Ya NO EXISTE", {"any_of": ["no existe"]})


def test_each_case_is_asked_with_history_and_then_alone():
    client = FakeClient("Ana", 0.5)
    evaluate.measure(client, [{"question": "q", "must_include": ["Ana"]}])
    histories = [bool(body["history"]) for body in client.sent]
    assert histories == [True] + [False] * evaluate.REPEATS


def test_measure_adds_quality_cost_tokens_and_requests():
    cases = [{"question": "q", "must_include": ["Ana"]}] * 2
    result = evaluate.measure(FakeClient("Ana", 0.5), cases)
    requests = 2 * (1 + evaluate.REPEATS)
    assert result == {
        "quality": 1.0, "cost_usd": 0.5 * requests, "input_tokens": 10 * requests,
        "requests": requests, "cache_hits": 0, "cost_per_request_usd": 0.5,
    }


def test_cached_answers_are_counted():
    result = evaluate.measure(FakeClient("Ana", 0.0, route="cache"),
                              [{"question": "q", "must_include": ["Ana"]}])
    assert result["cache_hits"] == result["requests"]


def test_levers_must_be_cheaper_without_losing_quality():
    baseline = {"quality": 0.9, "cost_usd": 1.0}
    assert evaluate.verdict(baseline, {"quality": 0.9, "cost_usd": 0.4})
    assert not evaluate.verdict(baseline, {"quality": 0.8, "cost_usd": 0.1})
    assert not evaluate.verdict(baseline, {"quality": 1.0, "cost_usd": 1.0})


def measurement(cost, quality=1.0):
    return {"quality": quality, "cost_usd": cost, "input_tokens": 10, "requests": 2,
            "cache_hits": 1, "cost_per_request_usd": cost / 2}


def test_report_has_savings_configuration_and_verdict():
    result = evaluate.report(measurement(1.0), measurement(0.25))
    assert result["savings_pct"] == 75.0
    assert result["passed"] is True
    assert result["baseline"]["env"]["MULTI_AGENT"] == "false"
    assert evaluate.report(measurement(0.0), measurement(0.0))["savings_pct"] == 0


def test_markdown_table_has_one_row_per_configuration():
    table = evaluate.markdown_table(evaluate.report(measurement(1.0), measurement(0.5)))
    assert "| baseline | 100% | 1.000000 |" in table
    assert "| optimized | 100% | 0.500000 |" in table
    assert "Ahorro: 50.0 %" in table


def test_main_writes_the_cost_report(tmp_path, monkeypatch, capsys):
    @contextmanager
    def fake_product(_port, **env):
        yield FakeClient("Ana", 0.1 if env.get("MULTI_AGENT") else 0.05)

    monkeypatch.setattr(evaluate, "running_product", fake_product)
    monkeypatch.setattr(evaluate, "REPORT", tmp_path / "out" / "cost-report.json")
    assert evaluate.main() == 0
    saved = jsonlib.loads((tmp_path / "out" / "cost-report.json").read_text("utf-8"))
    assert saved["passed"] is True
    assert "| optimized |" in capsys.readouterr().out
