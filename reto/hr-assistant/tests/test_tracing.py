"""Pruebas de ``app.tracing``: sin clave o apagado, no hay LangSmith."""

import sys
from contextlib import nullcontext

import pytest
from conftest import TEST_API_KEY, TEST_CLIENT, key_headers, make_env
from fastapi.testclient import TestClient

from app.config import load_config
from app.main import create_app
from app.tracing import LangSmithTracer, NullTracer, build_tracer


@pytest.mark.parametrize(
    "overrides",
    [
        {"LANGSMITH_TRACING": "false", "LANGSMITH_API_KEY": "test-key"},
        {"LANGSMITH_TRACING": "true"},
    ],
    ids=["tracing_off", "no_api_key"],
)
def test_tracing_stays_off_and_the_product_still_answers(monkeypatch, overrides):
    """Sin trazas activas no se importa ``langsmith`` y ``/ask`` responde igual."""
    monkeypatch.delitem(sys.modules, "langsmith", raising=False)
    config = load_config(make_env(**overrides))

    tracer = build_tracer(config)
    client = TestClient(
        create_app(config=config, tracer=tracer), headers=key_headers(TEST_API_KEY)
    )
    response = client.post("/ask", json={"question": "¿Quién es EMP-0004?"})

    assert "langsmith" not in sys.modules
    assert response.status_code == 200
    assert "Jorge Díaz" in response.json()["answer"]


class FakeLangSmith:
    """Módulo ``langsmith`` falso que guarda los argumentos de cada contexto."""

    def __init__(self):
        self.contexts = []

    def Client(self, **kwargs):  # pylint: disable=invalid-name
        """Imita ``langsmith.Client``; no se conecta a nada."""
        return kwargs

    def tracing_context(self, **kwargs):
        """Guarda los argumentos y devuelve un contexto vacío."""
        self.contexts.append(kwargs)
        return nullcontext()


def test_trace_context_carries_request_id_and_client_but_never_the_key():
    """Los metadatos de la traza llevan el id y el cliente, no la clave."""
    langsmith = FakeLangSmith()
    tracer = LangSmithTracer(langsmith, hide_inputs=True, hide_outputs=True)

    with tracer.context("req-7", TEST_CLIENT):
        pass
    with NullTracer().context("req-7", TEST_CLIENT):
        pass

    assert len(langsmith.contexts) == 1
    arguments = langsmith.contexts[0]
    assert arguments["metadata"] == {"request_id": "req-7", "client": TEST_CLIENT}
    assert TEST_API_KEY not in repr(arguments)
