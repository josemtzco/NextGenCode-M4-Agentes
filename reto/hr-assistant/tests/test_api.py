"""Pruebas de la API sin estado y de la página web estática."""

import uuid

import pytest
from conftest import API_KEY_HEADER, FOUR_MESSAGE_HISTORY, INDEX_HTML, read_log

from app.llm import Completion

HELP_ANSWER = "Pregúntame por un empleado (EMP-0001) o un departamento."


def test_history_is_optional_and_requests_do_not_share_state(make_client):
    """Una petición con historial no cambia la respuesta de la siguiente."""
    client = make_client()
    history = [
        {"role": "user", "content": "¿Quién es EMP-0004?"},
        {"role": "assistant", "content": "Jorge Díaz"},
    ]

    first = client.post("/ask", json={"question": "¿Y EMP-0001?", "history": history})
    second = client.post("/ask", json={"question": "Hola"})
    fresh = make_client().post("/ask", json={"question": "Hola"})

    assert first.status_code == 200
    assert first.json()["tools_used"] == ["get_employee"]
    assert second.status_code == 200
    # request_id cambia en cada petición (spec/02-observability.md); se compara
    # el resto del cuerpo.
    second_body = {k: v for k, v in second.json().items() if k != "request_id"}
    fresh_body = {k: v for k, v in fresh.json().items() if k != "request_id"}
    assert second_body == fresh_body
    assert second.json()["answer"] == HELP_ANSWER


def test_page_paints_answers_with_text_content_only():
    """La página trae los controles y nunca usa ``innerHTML``."""
    html = INDEX_HTML.read_text(encoding="utf-8")

    for test_id in ("question", "send", "answer"):
        assert f'data-testid="{test_id}"' in html
    assert "textContent" in html
    assert "innerHTML" not in html


def test_rejected_question_still_carries_the_request_id(
    make_observed_client, log_stream
):
    """Un 422 también devuelve el id y queda en el log como ``request``."""
    client = make_observed_client()

    response = client.post(
        "/ask", json={"question": ""}, headers={"X-Request-ID": "demo-422"}
    )

    assert response.status_code == 422
    assert response.headers["X-Request-ID"] == "demo-422"
    (request_event,) = [e for e in read_log(log_stream) if e["event"] == "request"]
    assert request_event["request_id"] == "demo-422"
    assert request_event["method"] == "POST"
    assert request_event["path"] == "/ask"
    assert request_event["status"] == 422
    assert request_event["latency_ms"] >= 0


def test_oversized_client_request_id_is_replaced_by_a_uuid(make_observed_client):
    """Un id de más de 128 caracteres no se acepta: se genera uno nuevo."""
    client = make_observed_client()

    response = client.get("/health", headers={"X-Request-ID": "x" * 129})

    uuid.UUID(response.headers["X-Request-ID"])


@pytest.mark.parametrize(
    ("messages", "status"),
    [(2, 200), (3, 422)],
    ids=["at_the_limit", "over_the_limit"],
)
def test_history_longer_than_max_history_messages_is_rejected(
    make_client, messages, status
):
    """Con ``MAX_HISTORY_MESSAGES=2`` pasan dos mensajes y tres dan 422."""
    client = make_client(MAX_HISTORY_MESSAGES="2")
    history = [dict(message) for message in FOUR_MESSAGE_HISTORY[:messages]]

    response = client.post("/ask", json={"question": "Hola", "history": history})

    assert response.status_code == status
    if status == 422:
        assert "history" in response.json()["detail"]


@pytest.mark.parametrize(
    ("content", "status"),
    [("x" * 5, 200), ("x" * 6, 422)],
    ids=["at_the_limit", "over_the_limit"],
)
def test_history_message_longer_than_max_message_chars_is_rejected(
    make_client, content, status
):
    """Con ``MAX_MESSAGE_CHARS=5`` pasa un mensaje de 5 caracteres y uno de 6 da 422."""
    client = make_client(MAX_MESSAGE_CHARS="5")
    history = [
        {"role": "user", "content": "uno"},
        {"role": "assistant", "content": content},
    ]

    response = client.post("/ask", json={"question": "Hola", "history": history})

    assert response.status_code == status
    if status == 422:
        assert "history message" in response.json()["detail"]


class RecordingModel:
    """Modelo que responde de inmediato y guarda los mensajes que recibe."""

    def __init__(self):
        self.calls = []

    def complete(self, messages):
        """Guarda los mensajes y responde sin herramientas."""
        self.calls.append(messages)
        return Completion('{"answer": "hola"}', 5, 2, False)


def test_history_window_sends_only_the_last_messages_and_the_question(
    make_observed_client,
):
    """Con ``HISTORY_WINDOW=2`` el modelo ve dos mensajes viejos y la pregunta.

    Usa el agente único (``MULTI_AGENT=false``): con el supervisor, «Hola» se
    clasifica primero con un solo mensaje y nunca llega a un especialista.
    """
    model = RecordingModel()
    client = make_observed_client(
        model=model, HISTORY_WINDOW="2", MULTI_AGENT="false"
    )
    history = [dict(message) for message in FOUR_MESSAGE_HISTORY]

    response = client.post("/ask", json={"question": "Hola", "history": history})

    assert response.status_code == 200
    assert model.calls[0] == history[2:] + [{"role": "user", "content": "Hola"}]


def test_invalid_json_without_a_key_is_rejected_with_401_not_422(
    make_observed_client,
):
    """Sin clave no se lee el cuerpo: un JSON roto da 401, no 422."""
    client = make_observed_client(api_key=None)

    response = client.post(
        "/ask", content="{not json", headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "invalid or missing API key"}


def test_rejected_access_still_carries_the_request_id(make_observed_client):
    """401 y 429 pasan por la observabilidad: llevan ``X-Request-ID``.

    Con ``RATE_LIMIT_PER_MINUTE=1`` la segunda pregunta del minuto da 429. El 401
    no cuenta en el límite porque no hay cliente.
    """
    client = make_observed_client(RATE_LIMIT_PER_MINUTE="1")

    unauthorized = client.post(
        "/ask",
        json={"question": "Hola"},
        headers={API_KEY_HEADER: "", "X-Request-ID": "no-key"},
    )
    first = client.post("/ask", json={"question": "Hola"})
    limited = client.post(
        "/ask", json={"question": "Hola"}, headers={"X-Request-ID": "too-many"}
    )

    assert unauthorized.status_code == 401
    assert unauthorized.headers["X-Request-ID"] == "no-key"
    assert first.status_code == 200
    assert limited.status_code == 429
    assert limited.json() == {"detail": "rate limit exceeded"}
    assert limited.headers["X-Request-ID"] == "too-many"
    assert 1 <= int(limited.headers["Retry-After"]) <= 60


def test_page_asks_for_the_key_in_a_password_field_kept_in_session_storage():
    """La clave va en un campo de contraseña y vive solo en ``sessionStorage``."""
    html = INDEX_HTML.read_text(encoding="utf-8")

    assert 'data-testid="api-key"' in html
    assert 'type="password"' in html
    assert "sessionStorage" in html
    assert "localStorage" not in html
    assert API_KEY_HEADER in html
    assert "Clave inválida" in html
    assert "Demasiadas preguntas; espera" in html
    assert "Retry-After" in html
