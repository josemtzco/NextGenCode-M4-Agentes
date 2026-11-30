"""Contrato del reto M4: varios agentes, datos personales protegidos y scopes."""

import time
from concurrent.futures import ThreadPoolExecutor

from verification.server import METRICS_KEY, PRODUCT, get_metrics

EMPLOYEE = "¿Quién es EMP-0004?"
DEPARTMENT = "¿Quiénes trabajan en Finanzas?"
BOTH = "¿EMP-0004 trabaja en Tecnología?"
EMAIL = "ana.lopez@empresa-ejemplo.com"
WRONG_KEY = "wrong-key-that-must-never-leak-42"
FILES = [
    "doc/architecture.md",
    "doc/security.md",
    "doc/observability.md",
    "doc/cost-report.md",
    "doc/compliance-checklist.md",
    "doc/adr/0013-supervisor-and-specialists.md",
    "doc/adr/0014-deterministic-reviewer.md",
    "doc/adr/0015-retries-and-model-fallback.md",
    "doc/adr/0016-pii-guardrails-and-scopes.md",
    "doc/adr/0017-answer-cache.md",
    "docker-compose.yml",
    "scripts/load_test.py",
]


def ask(client, question, **extra):
    return client.post("/ask", json={"question": question, **extra})


def test_health_still_answers_ok(api):
    assert api.get("/health").json()["status"] == "ok"


def test_the_reto_documents_and_deploy_files_exist():
    missing = [name for name in FILES if not (PRODUCT / name).is_file()]
    assert not missing
    ci = (PRODUCT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "gitleaks" in ci and "pip-audit" in ci


def test_an_employee_question_goes_only_to_the_employee_agent(api):
    body = ask(api, EMPLOYEE).json()
    assert body["agents_used"] == ["employee_agent"]
    assert body["supervisor_route"] == "rule:employees"
    assert body["tools_used"] == ["get_employee"]
    assert body["review"] == {"passed": True, "issues": []}


def test_a_department_question_goes_only_to_the_department_agent(api):
    body = ask(api, DEPARTMENT).json()
    assert body["agents_used"] == ["department_agent"]
    assert body["supervisor_route"] == "rule:departments"
    assert body["tools_used"] == ["search_by_department"]


def test_a_mixed_question_uses_both_specialists(api):
    body = ask(api, BOTH).json()
    assert body["agents_used"] == ["employee_agent", "department_agent"]
    assert body["supervisor_route"] == "rule:both"
    assert body["tools_used"] == ["get_employee", "search_by_department"]
    assert "Jorge Díaz" in body["answer"] and "Ana López" in body["answer"]


def test_both_specialists_run_in_parallel(api_slow):
    # Cada especialista hace 2 llamadas de 300 ms: 0.6 s juntos, 1.2 s en serie
    assert ask(api_slow, EMPLOYEE).status_code == 200
    start = time.perf_counter()
    body = ask(api_slow, BOTH).json()
    elapsed = time.perf_counter() - start
    assert body["agents_used"] == ["employee_agent", "department_agent"]
    assert 0.6 <= elapsed < 1.1


def test_personal_data_is_redacted_and_audited_without_its_value(audited):
    response = ask(audited.client, f"{EMPLOYEE} Mi correo es {EMAIL}")
    assert response.status_code == 200
    assert EMAIL not in response.text
    detections = audited.audits("pii_detected")
    assert detections and "email" in detections[0]["types"]
    assert EMAIL not in audited.text()
    assert get_metrics(audited.client).json()["pii_detections"]["email"] >= 1


def test_block_mode_rejects_personal_data_with_422(api_blocking):
    assert ask(api_blocking, f"{EMPLOYEE} Mi correo es {EMAIL}").status_code == 422
    assert ask(api_blocking, EMPLOYEE).status_code == 200


def test_a_failed_login_is_audited_without_the_key(audited):
    response = audited.client.post(
        "/ask", json={"question": EMPLOYEE}, headers={"X-API-Key": WRONG_KEY}
    )
    assert response.status_code == 401
    assert audited.audits("auth_failed")
    assert WRONG_KEY not in audited.text()


def test_startup_and_delegations_are_audited(audited):
    assert ask(audited.client, BOTH).status_code == 200
    assert audited.audits("startup")
    agents = {event.get("agent") for event in audited.audits("delegation")}
    assert {"employee_agent", "department_agent"} <= agents


def test_each_scope_opens_only_its_own_route(api):
    assert api.get("/metrics").status_code == 403
    assert get_metrics(api).status_code == 200
    only_metrics = {"X-API-Key": METRICS_KEY}
    assert api.post("/ask", json={"question": EMPLOYEE}, headers=only_metrics
                    ).status_code == 403


def test_metrics_report_agents_errors_cost_and_cache(api):
    ask(api, BOTH)
    metrics = get_metrics(api).json()
    assert {"employee_agent", "department_agent"} <= set(metrics["by_agent"])
    assert "p99" in metrics["latency_ms"]
    assert metrics["cost_per_request_usd"] > 0
    for key in ("errors_by_type", "answer_cache", "pii_detections"):
        assert isinstance(metrics[key], dict)


def test_twenty_concurrent_requests_all_succeed(api):
    questions = [EMPLOYEE, DEPARTMENT, BOTH, "¿Qué puesto tiene EMP-0005?"] * 5
    with ThreadPoolExecutor(max_workers=20) as pool:
        responses = list(pool.map(lambda question: ask(api, question), questions))
    assert [r.status_code for r in responses] == [200] * 20
    assert len({r.json()["request_id"] for r in responses}) == 20
