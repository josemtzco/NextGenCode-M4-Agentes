"""Pruebas de ``app.compliance``: las reglas de producción, una por una."""

from dataclasses import replace

import pytest
from conftest import GATEWAY_ENV, make_env

from app.compliance import check_compliance, enforce_compliance
from app.config import ConfigError, load_config

# Exactamente 16 caracteres: el mínimo que acepta producción.
SIXTEEN_CHAR_KEY = "sixteen-chars-ok"
SHORT_KEY = "fifteen-chars-1"


def _production_config(**changes):
    """Configuración de producción segura, con los cambios indicados.

    Se arma con ``replace`` sobre una configuración de desarrollo, para probar
    las reglas sin pasar por ``load_config``.
    """
    base = replace(
        load_config(make_env(**GATEWAY_ENV)),
        environment="production",
        api_keys={"alpha": SIXTEEN_CHAR_KEY},
        langsmith_tracing=False,
        langsmith_key_present=True,
        hide_inputs=True,
        hide_outputs=True,
    )
    return replace(base, **changes)


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, []),
        ({"model_provider": "fake"}, ["MODEL_PROVIDER"]),
        ({"api_keys": {}}, ["API_KEYS"]),
        ({"api_keys": {"alpha": SHORT_KEY}}, ["API_KEYS"]),
        ({"langsmith_tracing": True, "hide_inputs": False}, ["HIDE_INPUTS"]),
        ({"langsmith_tracing": True, "hide_outputs": False}, ["HIDE_OUTPUTS"]),
        ({"hide_inputs": False, "hide_outputs": False}, []),
    ],
    ids=[
        "safe_config_with_a_16_char_key",
        "fake_model",
        "no_api_keys",
        "key_shorter_than_16",
        "tracing_shows_inputs",
        "tracing_shows_outputs",
        "tracing_off_hides_nothing_needed",
    ],
)
def test_each_production_rule_is_reported_on_its_own(changes, expected):
    """Cada regla produce una sola violación, que nombra su variable."""
    violations = check_compliance(_production_config(**changes))

    assert len(violations) == len(expected)
    for violation, variable in zip(violations, expected):
        assert variable in violation
        assert SHORT_KEY not in violation


def test_all_violations_are_reported_together_without_revealing_keys():
    """``enforce_compliance`` junta todas las violaciones en un solo error."""
    config = _production_config(
        model_provider="fake",
        api_keys={"alpha": SHORT_KEY},
        langsmith_tracing=True,
        hide_inputs=False,
    )

    with pytest.raises(ConfigError) as error:
        enforce_compliance(config)

    message = str(error.value)
    for variable in ("MODEL_PROVIDER", "API_KEYS", "HIDE_INPUTS"):
        assert variable in message
    assert SHORT_KEY not in message
