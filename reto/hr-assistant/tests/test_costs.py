"""Pruebas de ``app.costs``: precio por respuesta y ventana de historial."""

import pytest
from conftest import FOUR_MESSAGE_HISTORY, LARGE_MODEL, PRICES_PATH, SMALL_MODEL

from app.costs import PriceTable, window


def test_cost_uses_the_real_prices_per_million_tokens():
    """El costo es ``(entrada * precio + salida * precio) / 1 000 000`` en USD."""
    prices = PriceTable(PRICES_PATH)

    small = prices.cost_usd(SMALL_MODEL, 1_000_000, 1_000_000)
    large = prices.cost_usd(LARGE_MODEL, 1000, 100)

    assert small == pytest.approx(0.045 + 0.384)
    assert large == pytest.approx((1000 * 0.293 + 100 * 2.253) / 1_000_000)


def test_model_without_price_is_rejected_instead_of_costing_zero():
    """Un modelo que no está en la tabla no puede pasar como gratis."""
    prices = PriceTable(PRICES_PATH)

    with pytest.raises(KeyError):
        prices.cost_usd("@cf/unknown/model", 10, 10)


@pytest.mark.parametrize(
    ("size", "kept"),
    [(6, 4), (4, 4), (2, 2), (0, 0)],
    ids=["window_larger", "window_equal", "window_smaller", "window_zero"],
)
def test_window_keeps_only_the_last_messages(size, kept):
    """``window`` deja los últimos ``size`` mensajes y no toca el original."""
    history = [dict(message) for message in FOUR_MESSAGE_HISTORY]
    original = list(history)

    result = window(history, size)

    assert result == history[len(history) - kept:]
    assert history == original
