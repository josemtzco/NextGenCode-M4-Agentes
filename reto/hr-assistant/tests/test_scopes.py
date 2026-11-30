"""Pruebas de los scopes de ``API_KEYS`` al arrancar (spec/05-reto.md, punto 2.4)."""

import pytest
from conftest import make_env

from app.config import ConfigError, load_config

SECRET = "monitor-secret-0123456789"


@pytest.mark.parametrize(
    "bad_entry",
    [f"monitor:{SECRET}:", f"monitor:{SECRET}:ask+admin"],
    ids=["empty_scope", "unknown_scope"],
)
def test_empty_or_unknown_scope_stops_startup_without_revealing_the_key(bad_entry):
    """El error nombra ``API_KEYS``, la entrada y su largo; nunca la clave."""
    with pytest.raises(ConfigError) as error:
        load_config(make_env(API_KEYS=f"asker:asker-key-0123456789,{bad_entry}"))

    message = str(error.value)
    assert "API_KEYS" in message
    assert "2" in message
    assert str(len(bad_entry)) in message
    assert SECRET not in message
    assert "asker-key-0123456789" not in message
