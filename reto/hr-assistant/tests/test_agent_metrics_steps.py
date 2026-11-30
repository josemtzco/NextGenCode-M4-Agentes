"""Pasos de los escenarios de ``features/agent_metrics.feature`` con pytest-bdd."""

from pytest_bdd import given, parsers, scenarios, then, when

scenarios("features/agent_metrics.feature")


@given("the HR assistant is running with a captured log", target_fixture="client")
def running_with_captured_log(make_observed_client):
    """Aplicación con reloj fijo y log en memoria."""
    return make_observed_client()


@when(parsers.parse('I ask "{question}"'), target_fixture="response")
def ask(client, question):
    """Envía una pregunta sin historial."""
    return client.post("/ask", json={"question": question})


@when(parsers.parse('I open "{path}"'), target_fixture="response")
def open_path(client, path):
    """Hace un ``GET`` a la ruta indicada."""
    return client.get(path)


@then(parsers.parse("the response status is {status:d}"))
def response_status(response, status):
    """Comprueba el código HTTP."""
    assert response.status_code == status


@then(parsers.parse('the metrics have one run of "{agents}"'))
def one_run_per_agent(response, agents):
    """``by_agent`` tiene corridas, errores, costo y latencia de cada agente."""
    by_agent = response.json()["by_agent"]
    for agent in (name.strip() for name in agents.split(",")):
        stats = by_agent[agent]
        assert stats["runs"] == 1, agent
        assert stats["errors"] == 0, agent
        assert stats["cost_usd"] >= 0, agent
        assert set(stats["latency_ms"]) == {"p50", "p95"}, agent
    assert by_agent["employee_agent"]["cost_usd"] > 0


@then("the latency has p50, p95 and p99")
def latency_has_p99(response):
    """``p99`` se agrega junto a ``p50`` y ``p95``."""
    latency = response.json()["latency_ms"]
    assert latency["p50"] <= latency["p95"] <= latency["p99"]


@then("the answer cache reports hits, misses, size and hit rate")
def answer_cache_stats(response):
    """La caché está apagada por omisión, pero sus llaves siempre están."""
    assert set(response.json()["answer_cache"]) == {
        "hits",
        "misses",
        "size",
        "hit_rate",
    }
