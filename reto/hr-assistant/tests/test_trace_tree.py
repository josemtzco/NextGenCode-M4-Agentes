"""Pruebas del árbol de trazas (spec/05-reto.md, punto 4.1).

Se espera que cada nodo (``ask``, ``supervisor``, cada especialista, ``llm``, las
herramientas y ``reviewer``) se cree con ``tracer.wrap(function, name, run_type,
...)``, y que los metadatos propios de un nodo, como ``agent``, viajen en
``metadata=`` hasta ``langsmith.traceable``.
"""

import contextvars
import threading
from contextlib import nullcontext

from conftest import MIXED_QUESTION

from app.tracing import LangSmithTracer

_CURRENT_NODE = contextvars.ContextVar("current_node", default=None)


class TreeTracer:
    """Trazador falso que anota cada par ``(padre, hijo)`` al correr un nodo.

    El padre sale de una ``ContextVar``: un hilo que no copia el contexto pierde
    a su padre y la prueba lo detecta. Cualquier otro método que el producto le
    pida al trazador se acepta y no hace nada.
    """

    active = True

    def __init__(self):
        self.edges = set()
        self._lock = threading.Lock()

    def wrap(self, function, name, run_type, **kwargs):
        """Devuelve la función envuelta que anota su lugar en el árbol."""
        del run_type, kwargs

        def traced(*args, **call_kwargs):
            with self._lock:
                self.edges.add((_CURRENT_NODE.get(), name))
            token = _CURRENT_NODE.set(name)
            try:
                return function(*args, **call_kwargs)
            finally:
                _CURRENT_NODE.reset(token)

        return traced

    def context(self, request_id, client, **kwargs):
        """Devuelve un contexto vacío."""
        del request_id, client, kwargs
        return nullcontext()

    def __getattr__(self, name):
        """Acepta ganchos extra del producto como funciones que no hacen nada."""
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda *args, **kwargs: None


def test_mixed_question_builds_the_tree_with_parallel_specialists_as_siblings(
    make_observed_client,
):
    """``ask`` > ``supervisor`` > especialistas > ``llm`` y tools; ``reviewer``."""
    tracer = TreeTracer()
    client = make_observed_client(tracer=tracer)

    response = client.post("/ask", json={"question": MIXED_QUESTION})

    assert response.status_code == 200
    assert {
        (None, "ask"),
        ("ask", "supervisor"),
        ("supervisor", "employee_agent"),
        ("supervisor", "department_agent"),
        ("employee_agent", "llm"),
        ("employee_agent", "get_employee"),
        ("department_agent", "llm"),
        ("department_agent", "search_by_department"),
        ("ask", "reviewer"),
    } <= tracer.edges


class FakeLangSmith:
    """Módulo ``langsmith`` falso que guarda los argumentos de ``traceable``."""

    def __init__(self):
        self.clients = []
        self.traceables = []
        self.contexts = []

    def Client(self, **kwargs):  # pylint: disable=invalid-name
        """Imita ``langsmith.Client``; no se conecta a nada."""
        self.clients.append(kwargs)
        return kwargs

    def traceable(self, **kwargs):
        """Guarda los argumentos y devuelve un decorador que no cambia nada."""
        self.traceables.append(kwargs)
        return lambda function: function

    def tracing_context(self, **kwargs):
        """Guarda los argumentos y devuelve un contexto vacío."""
        self.contexts.append(kwargs)
        return nullcontext()

    def __getattr__(self, name):
        """Cualquier otra función de ``langsmith`` no hace nada."""
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda *args, **kwargs: None


def test_every_trace_node_names_its_agent_and_hide_flags_are_kept(
    make_observed_client,
):
    """Cada nodo lleva ``agent``; las herramientas, el de su especialista."""
    langsmith = FakeLangSmith()
    tracer = LangSmithTracer(langsmith, hide_inputs=True, hide_outputs=False)
    client = make_observed_client(tracer=tracer)

    client.post("/ask", json={"question": MIXED_QUESTION})

    assert langsmith.clients == [{"hide_inputs": True, "hide_outputs": False}]
    agents = {}
    for kwargs in langsmith.traceables:
        metadata = kwargs.get("metadata") or {}
        assert "agent" in metadata, kwargs["name"]
        agents.setdefault(kwargs["name"], set()).add(metadata["agent"])
    for agent in ("supervisor", "employee_agent", "department_agent", "reviewer"):
        assert agents[agent] == {agent}
    assert agents["get_employee"] == {"employee_agent"}
    assert agents["search_by_department"] == {"department_agent"}
    assert {"employee_agent", "department_agent"} <= agents["llm"]
    assert {"request_id", "client"} <= set(langsmith.contexts[-1]["metadata"])
