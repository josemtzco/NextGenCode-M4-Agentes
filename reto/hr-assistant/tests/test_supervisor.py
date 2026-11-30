"""Pruebas del supervisor (spec/05-reto.md, punto 1.3).

La tabla de la regla se prueba en ``features/supervisor.feature``. Aquí van la
clasificación con el modelo, cuando la regla no decide, y el paralelo.
"""

import json
import threading

import pytest
from conftest import CLASSIFY_PREFIX, HELP_ANSWER, MIXED_QUESTION

from app.llm import Completion

NO_RULE_QUESTION = "¿Quién lleva la nómina este mes?"
SPECIALIST_ANSWER = '{"answer": "Según el directorio: sin datos."}'


class ClassifierModel:
    """Modelo que contesta ``classification`` al supervisor y una respuesta fija
    a cualquier especialista.

    :param classification: Texto que devuelve a la llamada de clasificación
    :type classification: str
    """

    def __init__(self, classification):
        self._classification = classification
        self.classify_calls = []

    def complete(self, messages):
        """Distingue al supervisor por el prefijo de su único mensaje."""
        if messages[-1]["content"].startswith(CLASSIFY_PREFIX):
            self.classify_calls.append([dict(message) for message in messages])
            return Completion(self._classification, 8, 4, False)
        return Completion(SPECIALIST_ANSWER, 10, 2, False)


@pytest.mark.parametrize(
    ("classification", "agents", "route"),
    [
        ('{"route": "departments"}', ["department_agent"], "llm:departments"),
        ("no estoy seguro", [], "llm:none"),
    ],
    ids=["valid_route", "reply_outside_the_contract_counts_as_none"],
)
def test_supervisor_asks_the_model_only_when_the_rule_cannot_decide(
    make_observed_client, classification, agents, route
):
    """Una sola llamada con ``Clasifica la pregunta: ``; lo demás vale ``none``."""
    model = ClassifierModel(classification)
    client = make_observed_client(model=model)

    response = client.post("/ask", json={"question": NO_RULE_QUESTION})

    body = response.json()
    assert response.status_code == 200
    assert body["agents_used"] == agents
    assert body["supervisor_route"] == route
    assert len(model.classify_calls) == 1
    call = model.classify_calls[0]
    assert len(call) == 1
    assert call[0]["content"].startswith(CLASSIFY_PREFIX)
    assert NO_RULE_QUESTION in call[0]["content"]
    if not agents:
        assert body["answer"] == HELP_ANSWER
        assert body["steps"] == 1


class BarrierModel:
    """Modelo cuya primera llamada de cada hilo espera al otro especialista.

    Si los especialistas corren uno tras otro, la barrera se rompe a los 5 s y la
    petición falla: la prueba no duerme cuando el paralelo funciona.
    """

    def __init__(self):
        self._barrier = threading.Barrier(2, timeout=5)

    def complete(self, messages):
        """Espera en la barrera y contesta sin herramientas."""
        del messages
        self._barrier.wait()
        return Completion(json.dumps({"answer": "listo"}), 10, 2, False)


def test_mixed_question_runs_both_specialists_at_the_same_time(
    make_observed_client,
):
    """Con ``rule:both`` los dos especialistas llaman al modelo a la vez."""
    client = make_observed_client(model=BarrierModel())

    response = client.post("/ask", json={"question": MIXED_QUESTION})

    body = response.json()
    assert response.status_code == 200
    assert body["agents_used"] == ["employee_agent", "department_agent"]
    assert body["answer"] == "listo\nlisto"
    assert body["steps"] == 2
