"""Pruebas del revisor determinista (spec/05-reto.md, punto 1.4).

Se prueban por ``POST /ask`` con un modelo que contesta un texto fijo: la
pregunta «¿Quién trabaja en Ventas?» va por regla a ``department_agent``, sin
llamar al modelo para clasificar.
"""

from conftest import SAFE_ANSWER, AnswerModel, find_events

DEPARTMENT_QUESTION = "¿Quién trabaja en Ventas?"


def test_invented_employee_id_is_replaced_by_the_safe_message(
    make_observed_client, log_stream
):
    """Un id que no está en la pregunta ni en ninguna herramienta no se devuelve."""
    client = make_observed_client(model=AnswerModel("La persona es EMP-0042."))

    response = client.post("/ask", json={"question": DEPARTMENT_QUESTION})

    body = response.json()
    assert response.status_code == 200
    assert body["answer"] == SAFE_ANSWER
    assert body["review"] == {"passed": False, "issues": ["ungrounded_id"]}
    (blocked,) = find_events(log_stream, "audit", action="guardrail_blocked")
    assert blocked["guardrail"] == "reviewer"
    assert blocked["enforced"] is True
    assert blocked["reason"] == "ungrounded_id"
    assert "EMP-0042" not in str(blocked)


def test_blank_answer_is_flagged_as_empty_and_replaced(make_observed_client):
    """Una respuesta con solo espacios no llega a la persona."""
    client = make_observed_client(model=AnswerModel("   "))

    response = client.post("/ask", json={"question": DEPARTMENT_QUESTION})

    body = response.json()
    assert body["answer"] == SAFE_ANSWER
    assert body["review"] == {"passed": False, "issues": ["empty"]}


def test_long_answer_is_truncated_to_max_answer_chars(make_observed_client):
    """Con ``MAX_ANSWER_CHARS=30`` se recorta y se marca, pero no se reemplaza."""
    long_answer = "Ventas tiene un equipo pequeño y muy activo este año."
    client = make_observed_client(
        model=AnswerModel(long_answer), MAX_ANSWER_CHARS="30"
    )

    response = client.post("/ask", json={"question": DEPARTMENT_QUESTION})

    body = response.json()
    assert body["answer"] == long_answer[:30]
    assert body["review"] == {"passed": False, "issues": ["truncated"]}
