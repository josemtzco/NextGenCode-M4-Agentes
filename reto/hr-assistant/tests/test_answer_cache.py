"""Pruebas de ``app.answer_cache.AnswerCache`` (spec/05-reto.md, punto 3.3).

Interfaz que se espera: ``AnswerCache(ttl_seconds, size, clock)`` con
``get(question)`` (``None`` si no está o venció), ``put(question, value)`` y
``stats()`` con ``hits``, ``misses``, ``size`` y ``hit_rate``. El TTL se mide con
``clock.monotonic_ms()``.

El módulo se importa dentro de cada prueba: mientras no exista, fallan estas
pruebas y no se corta la recolección de las de los demás dueños.
"""

import importlib

import pytest
from conftest import ManualClock


def _answer_cache_class():
    """Importa ``AnswerCache`` al usarla."""
    return importlib.import_module("app.answer_cache").AnswerCache


def test_entry_expires_after_the_ttl_measured_with_the_injected_clock():
    """Vale hasta el segundo 299 y ya no a los 301."""
    AnswerCache = _answer_cache_class()  # pylint: disable=invalid-name
    clock = ManualClock()
    cache = AnswerCache(ttl_seconds=300, size=10, clock=clock)
    cache.put("¿Quién es EMP-0004?", {"answer": "Jorge"})

    clock.advance(299)
    assert cache.get("¿Quién es EMP-0004?") == {"answer": "Jorge"}
    clock.advance(2)
    assert cache.get("¿Quién es EMP-0004?") is None

    stats = cache.stats()
    assert (stats["hits"], stats["misses"]) == (1, 1)
    assert stats["hit_rate"] == pytest.approx(0.5)


def test_least_recently_used_entry_is_evicted_and_the_key_is_normalized():
    """Con tamaño 2, leer «a» lo protege y sale «b»; la llave ignora espacios y
    mayúsculas."""
    AnswerCache = _answer_cache_class()  # pylint: disable=invalid-name
    cache = AnswerCache(ttl_seconds=300, size=2, clock=ManualClock())
    cache.put("¿Quién es EMP-0001?", "a")
    cache.put("¿Quién es EMP-0002?", "b")

    assert cache.get("  ¿QUIÉN   es emp-0001? ") == "a"
    cache.put("¿Quién es EMP-0003?", "c")

    assert cache.get("¿Quién es EMP-0002?") is None
    assert cache.get("¿quién es EMP-0003?") == "c"
    assert cache.stats()["size"] == 2
