"""Precios por modelo y ventana de historial.

Los precios se leen de ``model_prices.json`` (USD por millón de tokens) y no están
fijos en el código, porque cambian.
"""

import json
from pathlib import Path

TOKENS_PER_PRICE_UNIT = 1_000_000


class PriceTable:
    """Tabla de precios cargada de un archivo JSON.

    :param path: Ruta del archivo con la clave ``models``; cada modelo tiene
        ``input`` y ``output`` en USD por millón de tokens
    :type path: str or pathlib.Path
    :raises OSError: Si el archivo no se puede leer
    :raises ValueError: Si el archivo no tiene el formato esperado
    """

    def __init__(self, path):
        with Path(path).open(encoding="utf-8") as handle:
            data = json.load(handle)
        models = data.get("models") if isinstance(data, dict) else None
        if not isinstance(models, dict):
            raise ValueError("el archivo de precios no tiene la clave 'models'")
        self._prices = {
            name: (float(price["input"]), float(price["output"]))
            for name, price in models.items()
        }

    def has_price(self, model):
        """Indica si el modelo tiene precio en la tabla.

        :param model: Nombre del modelo
        :type model: str
        :return: ``True`` si el modelo tiene precio
        :rtype: bool
        """
        return model in self._prices

    def cost_usd(self, model, input_tokens, output_tokens):
        """Calcula el costo en USD de una cantidad de tokens.

        :param model: Nombre del modelo
        :type model: str
        :param input_tokens: Tokens de entrada cobrables
        :type input_tokens: int
        :param output_tokens: Tokens de salida cobrables
        :type output_tokens: int
        :return: Costo en USD
        :rtype: float
        :raises KeyError: Si el modelo no tiene precio (nunca se cobra 0 por omisión)
        """
        input_price, output_price = self._prices[model]
        total = input_tokens * input_price + output_tokens * output_price
        return total / TOKENS_PER_PRICE_UNIT


def window(history, size):
    """Deja solo los últimos ``size`` mensajes del historial.

    :param history: Mensajes previos con ``role`` y ``content``
    :type history: list
    :param size: Cantidad de mensajes a conservar (0 deja el historial vacío)
    :type size: int
    :return: Lista nueva con los últimos mensajes; el original no cambia
    :rtype: list
    """
    if size <= 0:
        return []
    return list(history[-size:])
