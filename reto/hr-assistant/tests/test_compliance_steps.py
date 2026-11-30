"""Pasos de los escenarios de ``features/compliance.feature`` con pytest-bdd.

Cada escenario arma las variables de entorno y llama a ``load_config``, que es
lo mismo que pasa al importar ``app.main`` en el arranque.
"""

import pytest
from conftest import ALPHA_KEY, BETA_KEY, GATEWAY_ENV, make_env
from pytest_bdd import given, parsers, scenarios, then, when

from app.config import ConfigError, load_config

scenarios("features/compliance.feature")

SAFE_PRODUCTION_ENV = {
    **GATEWAY_ENV,
    "ENVIRONMENT": "production",
    "API_KEYS": f"alpha:{ALPHA_KEY},beta:{BETA_KEY}",
    "LANGSMITH_TRACING": "false",
    "LANGSMITH_API_KEY": "lsv2-test-key",
}


def _keys_in(api_keys):
    """Claves de una variable ``API_KEYS``, sin los nombres de los clientes."""
    keys = [entry.partition(":")[2].strip() for entry in api_keys.split(",")]
    return [key for key in keys if key]


@given("a safe production configuration", target_fixture="base_env")
def safe_production():
    """Producción con gateway, claves largas y trazas apagadas."""
    return dict(SAFE_PRODUCTION_ENV)


@given("a development configuration", target_fixture="base_env")
def development():
    """Desarrollo: las reglas de compliance no se aplican."""
    return {"ENVIRONMENT": "development"}


@when(parsers.parse('the product starts with "{settings}"'), target_fixture="startup")
def product_starts(base_env, settings):
    """Aplica ``NOMBRE=valor;...`` sobre la base e intenta cargar la configuración."""
    env = make_env(**base_env)
    for item in filter(None, settings.split(";")):
        name, _, value = item.partition("=")
        env[name] = value
    try:
        return {"env": env, "config": load_config(env), "error": None}
    except ConfigError as error:
        return {"env": env, "config": None, "error": error}


@then(parsers.parse('it refuses to start naming "{variable}"'))
def refuses_to_start(startup, variable):
    """El arranque falla y el mensaje nombra la regla que no se cumple."""
    if startup["error"] is None:
        pytest.fail("the product started with an unsafe configuration")
    assert variable in str(startup["error"])


@then("the error does not reveal any API key")
def error_hides_keys(startup):
    """Ni las claves del entorno ni las de la base aparecen en el mensaje."""
    message = str(startup["error"])
    for key in _keys_in(startup["env"].get("API_KEYS", "")) + [ALPHA_KEY, BETA_KEY]:
        assert key not in message


@then(parsers.parse('it starts in the "{environment}" environment'))
def starts_in(startup, environment):
    """La configuración carga sin error y recuerda su entorno."""
    assert startup["error"] is None, str(startup["error"])
    assert startup["config"].environment == environment
