"""Pruebas de ``app.router.route``: la regla en código que elige el modelo."""

import pytest
from conftest import LARGE_MODEL, SMALL_MODEL, make_env

from app.config import load_config
from app.router import route


def test_simple_question_goes_to_the_small_model():
    """Sin palabras clave y con pocas letras, gana el modelo barato."""
    config = load_config(make_env())

    result = route("¿Quién es EMP-0004?", config)

    assert result.model == SMALL_MODEL
    assert result.reason == "simple"


def test_question_at_the_char_limit_stays_small_and_one_more_goes_large():
    """El límite es exacto: 80 caracteres va al chico y 81 al grande."""
    config = load_config(make_env(ROUTER_MAX_CHARS="80"))

    at_limit = route("x" * 80, config)
    over_limit = route("x" * 81, config)

    assert at_limit.model == SMALL_MODEL
    assert over_limit.model == LARGE_MODEL
    assert over_limit.reason == "long_question"


@pytest.mark.parametrize(
    ("question", "keyword"),
    [
        ("Compara Ventas y Finanzas", "compara"),
        ("RESUME el equipo de Ventas", "resume"),
        ("Explica el puesto de EMP-0004", "explica"),
        ("¿Por qué EMP-0004 está inactivo?", "por que"),
        ("Analiza la antigüedad de Ventas", "analiza"),
        ("Dame a todos los de Ventas", "todos"),
    ],
)
def test_each_keyword_sends_the_question_to_the_large_model(question, keyword):
    """Las palabras clave se buscan sin importar mayúsculas ni acentos."""
    config = load_config(make_env())

    result = route(question, config)

    assert result.model == LARGE_MODEL
    assert result.reason == f"keyword:{keyword}"
