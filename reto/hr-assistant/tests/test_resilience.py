"""Pruebas de ``app.resilience.ResilientModel``: reintentos y modelo de respaldo.

Interfaz que se espera (spec/05-reto.md, punto 1.5)::

    ResilientModel(primary, fallback, retries, backoff_ms, sleep, on_fallback)

``sleep`` recibe segundos, como ``time.sleep``. ``on_fallback`` recibe
``from_model``, ``to_model`` y ``error_type`` como argumentos con nombre.
``complete`` devuelve un ``Completion`` cuyo campo ``model`` es el modelo que
respondió, para cobrar con su precio.

El módulo se importa dentro de la prueba: mientras no exista, falla esta prueba
y no se corta la recolección de las de los demás dueños.
"""

import importlib

import pytest
from conftest import LARGE_MODEL, SMALL_MODEL

from app.llm import Completion, ModelUnavailable

MESSAGES = [{"role": "user", "content": "¿Quién es EMP-0004?"}]


class NamedModel:
    """Modelo con nombre que falla siempre o responde siempre."""

    def __init__(self, name, fails):
        self.name = name
        self._fails = fails
        self.calls = 0

    def complete(self, messages):
        """Lanza ``ModelUnavailable`` o devuelve una respuesta final."""
        del messages
        self.calls += 1
        if self._fails:
            raise ModelUnavailable("caído")
        return Completion('{"answer": "listo"}', 10, 2, False)


def test_failing_model_is_retried_with_backoff_and_then_falls_back():
    """Tres intentos con esperas de 0.2 y 0.4 s; responde el otro modelo."""
    resilient_model = importlib.import_module("app.resilience").ResilientModel
    primary = NamedModel(SMALL_MODEL, fails=True)
    fallback = NamedModel(LARGE_MODEL, fails=False)
    waits = []
    fallbacks = []

    resilient = resilient_model(
        primary,
        fallback,
        retries=2,
        backoff_ms=200,
        sleep=waits.append,
        on_fallback=lambda **fields: fallbacks.append(fields),
    )
    completion = resilient.complete(MESSAGES)

    assert primary.calls == 3
    assert fallback.calls == 1
    assert waits == pytest.approx([0.2, 0.4])
    assert fallbacks == [
        {
            "from_model": SMALL_MODEL,
            "to_model": LARGE_MODEL,
            "error_type": "ModelUnavailable",
        }
    ]
    assert completion.text == '{"answer": "listo"}'
    assert completion.model == LARGE_MODEL
