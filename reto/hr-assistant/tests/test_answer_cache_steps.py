"""Pasos de los escenarios de ``features/answer_cache.feature`` con pytest-bdd."""

import pytest
from conftest import SpyModel
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("features/answer_cache.feature")

HISTORY = [
    {"role": "user", "content": "Hola"},
    {"role": "assistant", "content": "¿En qué te ayudo?"},
]
REPEATED_FIELDS = (
    "answer",
    "tools_used",
    "model",
    "route",
    "agents_used",
    "review",
)


@pytest.fixture
def spy():
    """Modelo simulado que guarda lo que recibe."""
    return SpyModel()


@given(
    "the HR assistant is running with a spy model and the answer cache on",
    target_fixture="client",
)
def running_with_cache(make_observed_client, spy):
    """Caché de respuestas encendida por 300 s."""
    return make_observed_client(model=spy, ANSWER_CACHE_TTL_SECONDS="300")


def _ask_twice(client, spy, first, second, history=None):
    """Hace dos preguntas y anota cuántas llamadas hubo tras la primera."""
    extra = {"history": history} if history else {}
    first_response = client.post("/ask", json={"question": first, **extra})
    calls_after_first = len(spy.calls)
    second_response = client.post("/ask", json={"question": second, **extra})
    return {
        "responses": [first_response, second_response],
        "calls_after_first": calls_after_first,
    }


@when(
    parsers.parse('I ask "{first}" and then "{second}"'),
    target_fixture="outcome",
)
def ask_two_questions(client, spy, first, second):
    """Envía dos preguntas sin historial."""
    return _ask_twice(client, spy, first, second)


@when(
    parsers.parse('I ask "{question}" twice with a history'),
    target_fixture="outcome",
)
def ask_twice_with_history(client, spy, question):
    """Envía la misma pregunta dos veces con historial."""
    return _ask_twice(client, spy, question, question, HISTORY)


@then("both answers are 200 with the same answer, agents and review")
def same_answers(outcome):
    """El acierto repite los campos de la respuesta original."""
    first, second = (response.json() for response in outcome["responses"])
    assert [r.status_code for r in outcome["responses"]] == [200, 200]
    for field in REPEATED_FIELDS:
        assert second[field] == first[field], field
    assert second["request_id"] != first["request_id"]


@then("the second answer comes from the cache with zero steps, tokens and cost")
def second_from_cache(outcome):
    """Un acierto no cuesta y lo dice ``supervisor_route``."""
    first, second = (response.json() for response in outcome["responses"])
    assert first["supervisor_route"] == "rule:employees"
    assert second["supervisor_route"] == "cache"
    for field in ("steps", "input_tokens", "output_tokens", "cached_calls"):
        assert second[field] == 0, field
    assert second["cost_usd"] == 0


@then("the model was called only for the first answer")
def model_called_once(outcome, spy):
    """Un acierto no llama a ningún modelo."""
    assert outcome["calls_after_first"] > 0
    assert len(spy.calls) == outcome["calls_after_first"]


@then("the second answer does not come from the cache")
def second_not_from_cache(outcome, spy):
    """Con historial o con PII en la entrada, la respuesta no se guarda."""
    second = outcome["responses"][1]
    assert second.status_code == 200
    assert second.json()["supervisor_route"] != "cache"
    assert len(spy.calls) > outcome["calls_after_first"]
