"""Pruebas de ``app.config``: valores por omisión y valores inválidos."""

from pathlib import Path

import pytest
from conftest import (
    AIG_TOKEN,
    CF_TOKEN,
    GATEWAY_ENV,
    LARGE_MODEL,
    PRODUCT_DIR,
    SMALL_MODEL,
    TEST_API_KEY,
    TEST_CLIENT,
    make_env,
)

from app.config import ConfigError, load_config


def test_defaults_are_used_when_environment_is_empty(monkeypatch):
    """Sin variables, se usan los valores por omisión de la especificación."""
    monkeypatch.chdir(PRODUCT_DIR)

    config = load_config({})

    assert config.model_provider == "fake"
    assert config.agent_max_steps == 3
    assert config.max_question_chars == 2000
    assert Path(config.employees_path) == Path("data/employees.json")


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("AGENT_MAX_STEPS", "0"),
        ("AGENT_MAX_STEPS", "abc"),
        ("MAX_QUESTION_CHARS", "-5"),
        ("MODEL_PROVIDER", "openai"),
        ("EMPLOYEES_PATH", "no/such/employees.json"),
    ],
)
def test_invalid_value_stops_startup_with_clear_message(name, value):
    """Un valor inválido lanza ``ConfigError`` y el mensaje nombra la variable."""
    with pytest.raises(ConfigError) as error:
        load_config(make_env(**{name: value}))

    assert name in str(error.value)


def test_observability_defaults_are_safe():
    """Por omisión: SLO de 2000 ms, trazas apagadas y texto oculto a LangSmith."""
    config = load_config(make_env())

    assert config.service_name == "hr-assistant"
    assert config.slo_p95_ms == 2000
    assert config.langsmith_tracing is False
    assert config.hide_inputs is True
    assert config.hide_outputs is True
    assert config.langsmith_key_present is False


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("SLO_P95_MS", "0"),
        ("LANGSMITH_TRACING", "quizas"),
        ("HIDE_INPUTS", "yes"),
        ("HIDE_OUTPUTS", "1"),
    ],
)
def test_invalid_observability_value_stops_startup(name, value):
    """Los booleanos solo aceptan ``true``/``false`` y el SLO debe ser positivo."""
    with pytest.raises(ConfigError) as error:
        load_config(make_env(**{name: value}))

    assert name in str(error.value)


def test_langsmith_key_is_detected_but_never_stored():
    """La configuración sabe que hay clave, pero su valor no aparece en ``repr``."""
    config = load_config(make_env(LANGSMITH_API_KEY="lsv2-secret-value"))

    assert config.langsmith_key_present is True
    assert "lsv2-secret-value" not in repr(config)


def test_cost_defaults_match_the_specification():
    """Por omisión: enrutamiento encendido, ventana 6, tope 300 y caché apagada."""
    config = load_config(make_env())

    assert config.model_small == SMALL_MODEL
    assert config.model_large == LARGE_MODEL
    assert config.routing is True
    assert config.router_max_chars == 80
    assert config.history_window == 6
    assert config.model_max_tokens == 300
    assert config.model_temperature == 0
    assert config.cache_ttl_seconds == 0
    assert config.cf_gateway_id == "default"


@pytest.mark.parametrize("missing", ["CF_ACCOUNT_ID", "CF_GATEWAY_ID", "CF_API_TOKEN"])
def test_gateway_without_a_cloudflare_variable_does_not_start(missing):
    """Con ``MODEL_PROVIDER=gateway`` las tres variables ``CF_*`` son obligatorias."""
    env = make_env(**GATEWAY_ENV)
    env[missing] = ""

    with pytest.raises(ConfigError) as error:
        load_config(env)

    assert missing in str(error.value)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("MODEL_TEMPERATURE", "hot"),
        ("HISTORY_WINDOW", "-1"),
        ("PRICES_PATH", "no/such/prices.json"),
        ("MODEL_SMALL", "@cf/unpriced/model"),
    ],
    ids=["bad_temperature", "negative_window", "missing_prices", "unpriced_model"],
)
def test_invalid_cost_setting_stops_startup(name, value):
    """Temperatura no numérica, ventana negativa o precios faltantes: no arranca."""
    with pytest.raises(ConfigError) as error:
        load_config(make_env(**{name: value}))

    assert name in str(error.value)


def test_history_limits_default_to_100_messages_and_4000_characters():
    """Por omisión: hasta 100 mensajes de historial de hasta 4000 caracteres."""
    config = load_config(make_env())

    assert config.max_history_messages == 100
    assert config.max_message_chars == 4000


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("MAX_HISTORY_MESSAGES", "-1"),
        ("MAX_HISTORY_MESSAGES", "many"),
        ("MAX_MESSAGE_CHARS", "0"),
        ("MAX_MESSAGE_CHARS", "long"),
    ],
    ids=[
        "negative_history_messages",
        "text_history_messages",
        "zero_message_chars",
        "text_message_chars",
    ],
)
def test_invalid_history_limit_stops_startup(name, value):
    """Mensajes negativos, largo cero o valores no numéricos: no arranca."""
    with pytest.raises(ConfigError) as error:
        load_config(make_env(**{name: value}))

    assert name in str(error.value)


def test_cloudflare_token_never_appears_in_repr():
    """El token de Cloudflare se guarda, pero no se imprime."""
    config = load_config(make_env(**GATEWAY_ENV))

    assert config.model_provider == "gateway"
    assert config.cf_api_token == CF_TOKEN
    assert CF_TOKEN not in repr(config)


def test_gateway_token_is_empty_by_default():
    """Sin ``CF_AIG_TOKEN`` el gateway no está autenticado."""
    config = load_config(make_env())

    assert config.cf_aig_token == ""


def test_gateway_starts_without_a_gateway_token():
    """``CF_AIG_TOKEN`` es opcional: vacía, el proveedor ``gateway`` arranca igual."""
    config = load_config(make_env(**GATEWAY_ENV, CF_AIG_TOKEN=""))

    assert config.model_provider == "gateway"
    assert config.cf_aig_token == ""


def test_gateway_token_is_stored_but_never_appears_in_repr():
    """El token del gateway se guarda, pero es secreto como ``CF_API_TOKEN``."""
    config = load_config(make_env(**GATEWAY_ENV, CF_AIG_TOKEN=AIG_TOKEN))

    assert config.cf_aig_token == AIG_TOKEN
    assert AIG_TOKEN not in repr(config)


def test_access_settings_default_to_development_and_keys_stay_out_of_repr():
    """Por omisión: desarrollo y 30 por minuto; la clave no se imprime."""
    config = load_config(make_env())

    assert config.environment == "development"
    assert config.rate_limit_per_minute == 30
    assert config.api_keys == {TEST_CLIENT: TEST_API_KEY}
    assert TEST_API_KEY not in repr(config)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("ENVIRONMENT", "prod"),
        ("RATE_LIMIT_PER_MINUTE", "0"),
        ("RATE_LIMIT_PER_MINUTE", "-3"),
        ("RATE_LIMIT_PER_MINUTE", "many"),
    ],
    ids=["misspelled_environment", "zero_limit", "negative_limit", "text_limit"],
)
def test_invalid_environment_or_rate_limit_stops_startup(name, value):
    """Un entorno mal escrito no se salta las reglas: impide arrancar."""
    with pytest.raises(ConfigError) as error:
        load_config(make_env(**{name: value}))

    assert name in str(error.value)


def test_challenge_settings_default_to_the_specification():
    """Por omisión, las variables del reto valen lo que dice ``spec/05-reto.md``."""
    config = load_config(make_env())

    assert config.multi_agent is True
    assert config.model_retries == 2
    assert config.retry_backoff_ms == 200
    assert config.max_answer_chars == 1500
    assert config.fake_latency_ms == 0
    assert config.answer_cache_ttl_seconds == 0
    assert config.answer_cache_size == 256
    assert config.pii_mode == "redact"
    assert config.injection_mode == "audit"


def test_challenge_settings_accept_their_other_valid_values():
    """Los extremos válidos arrancan: agente único, 0 y 5 reintentos, modos block."""
    config = load_config(
        make_env(
            MULTI_AGENT="false",
            MODEL_RETRIES="5",
            RETRY_BACKOFF_MS="0",
            PII_MODE="block",
            INJECTION_MODE="block",
        )
    )

    assert config.multi_agent is False
    assert config.model_retries == 5
    assert config.retry_backoff_ms == 0
    assert config.pii_mode == "block"
    assert config.injection_mode == "block"
    assert load_config(make_env(MODEL_RETRIES="0")).model_retries == 0


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("MULTI_AGENT", "yes"),
        ("MODEL_RETRIES", "6"),
        ("MODEL_RETRIES", "-1"),
        ("MODEL_RETRIES", "many"),
        ("RETRY_BACKOFF_MS", "-1"),
        ("MAX_ANSWER_CHARS", "0"),
        ("FAKE_LATENCY_MS", "-5"),
        ("ANSWER_CACHE_TTL_SECONDS", "-1"),
        ("ANSWER_CACHE_SIZE", "0"),
        ("PII_MODE", "mask"),
        ("INJECTION_MODE", "ignore"),
    ],
    ids=[
        "multi_agent_not_boolean",
        "retries_above_five",
        "negative_retries",
        "text_retries",
        "negative_backoff",
        "zero_answer_chars",
        "negative_fake_latency",
        "negative_answer_cache_ttl",
        "zero_answer_cache_size",
        "unknown_pii_mode",
        "unknown_injection_mode",
    ],
)
def test_invalid_challenge_setting_stops_startup(name, value):
    """Un valor inválido de una variable del reto impide arrancar y la nombra."""
    with pytest.raises(ConfigError) as error:
        load_config(make_env(**{name: value}))

    assert name in str(error.value)
