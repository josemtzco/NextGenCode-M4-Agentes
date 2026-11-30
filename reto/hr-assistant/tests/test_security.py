"""Pruebas de ``app.security``: claves por cliente y límite de peticiones."""

import pytest
from conftest import ManualClock, make_env

from app.config import ConfigError, load_config
from app.security import RateLimiter, parse_api_keys


def test_api_keys_are_trimmed_and_split_by_client():
    """Varios clientes y espacios a los lados.

    Desde el reto la clave ya no puede llevar ``:`` (la tercera parte son los
    scopes), así que esta prueba ya no usa una clave con dos puntos.
    """
    keys = parse_api_keys(" alpha : alpha-key-01 , beta:beta-key-02 ")

    assert keys.client_for("alpha-key-01") == "alpha"
    assert keys.client_for("beta-key-02") == "beta"


@pytest.mark.parametrize(
    ("raw", "bad_entry"),
    [
        ("alpha:alpha-key-0123456789,nocolonsecretvalue", "nocolonsecretvalue"),
        (":orphan-secret-value", ":orphan-secret-value"),
        ("lonely-client:", "lonely-client:"),
        ("dup:first-secret-01,dup:second-secret-02", "dup:second-secret-02"),
        ("alpha:alpha-key-0123456789,,beta:beta-key-0123456789", ""),
    ],
    ids=["no_colon", "empty_client", "empty_key", "repeated_client", "empty_entry"],
)
def test_malformed_api_keys_stop_startup_naming_the_length_but_not_the_value(
    raw, bad_entry
):
    """El error dice el largo de la entrada que falla y nunca su contenido."""
    with pytest.raises(ConfigError) as error:
        load_config(make_env(API_KEYS=raw))

    message = str(error.value)
    assert "API_KEYS" in message
    assert str(len(bad_entry)) in message
    for secret in ("alpha-key-0123456789", "beta-key-0123456789"):
        assert secret not in message
    if bad_entry:
        assert bad_entry not in message


@pytest.mark.parametrize(
    "candidate",
    [None, "", "unknown-key-0123456789", "alpha"],
    ids=["missing", "empty", "unknown", "client_name_is_not_a_key"],
)
def test_missing_or_unknown_key_has_no_client(candidate):
    """Sin clave, vacía, desconocida o con el nombre del cliente: no hay cliente."""
    keys = parse_api_keys("alpha:alpha-key-0123456789")

    assert keys.client_for(candidate) is None


def test_rate_limiter_accepts_the_limit_and_rounds_retry_after_up():
    """Pasan dos peticiones, la tercera espera; ``Retry-After`` es al menos 1."""
    clock = ManualClock()
    limiter = RateLimiter(2, clock)

    assert limiter.check("alpha") is None
    clock.advance(10.25)
    assert limiter.check("alpha") is None
    # La primera marca vence a los 60 s: faltan 49.75 s, que se redondean a 50.
    assert limiter.check("alpha") == 50
    clock.advance(49.5)
    # Faltan 0.25 s: se pide esperar 1 s, nunca 0.
    assert limiter.check("alpha") == 1
    clock.advance(0.25)
    assert limiter.check("alpha") is None


def test_rejected_requests_do_not_count_against_the_window():
    """Una petición rechazada no gasta cupo: al vencer la primera, se acepta."""
    clock = ManualClock()
    limiter = RateLimiter(1, clock)

    assert limiter.check("alpha") is None
    clock.advance(30)
    assert limiter.check("alpha") == 30
    clock.advance(30)
    assert limiter.check("alpha") is None
