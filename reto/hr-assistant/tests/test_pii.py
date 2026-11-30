"""Pruebas de ``app.pii`` (spec/05-reto.md, punto 2.1).

Interfaz que se espera: ``redact_pii(text)`` devuelve un objeto con ``text`` (el
texto con las etiquetas), ``types`` (lista ordenada y sin repetidos) y ``count``
(cuántos valores reemplazó).

El módulo se importa dentro de cada prueba: mientras no exista, fallan estas
pruebas y no se corta la recolección de las de los demás dueños.
"""

import importlib


def redact_pii(text):
    """Llama a ``app.pii.redact_pii``, importándolo al usarlo."""
    return importlib.import_module("app.pii").redact_pii(text)

EXAMPLES = [
    ("email", "ana.lopez@empresa-ejemplo.com", "[EMAIL]"),
    ("phone", "+52 (55) 1234-5678", "[TELEFONO]"),
    ("curp", "GODE561231HDFRRN09", "[CURP]"),
    ("rfc", "GODE561231AB1", "[RFC]"),
    ("nss", "12345678901", "[NSS]"),
    ("card", "4111 1111 1111 1111", "[TARJETA]"),
    ("clabe", "002180001234567896", "[CLABE]"),
]


def test_each_type_of_personal_data_is_replaced_by_its_label():
    """Los siete tipos de la tabla; varios valores dan tipos ordenados y únicos."""
    for kind, value, label in EXAMPLES:
        result = redact_pii(f"Mi dato es {value}, gracias.")

        assert result.text == f"Mi dato es {label}, gracias.", kind
        assert result.types == [kind]
        assert result.count == 1

    mixed = redact_pii("Escribe a a@x.com, b@y.com o al 55 1234 5678.")
    assert mixed.text == "Escribe a [EMAIL], [EMAIL] o al [TELEFONO]."
    assert mixed.types == ["email", "phone"]
    assert mixed.count == 3


def test_ids_dates_and_numbers_that_fail_their_checks_are_not_personal_data():
    """``EMP-0004``, fechas, Luhn o CLABE inválidos y números más largos se quedan."""
    texts = [
        "¿Quién es EMP-0004?",
        "Ingresó el 2022-01-10 con 15000 de sueldo.",
        "Tarjeta que no pasa Luhn: 4111111111111112",
        "CLABE con control inválido: 002180001234567890",
        "Folio largo 123456789012345678901",
    ]

    for text in texts:
        result = redact_pii(text)

        assert result.text == text
        assert result.types == []
        assert result.count == 0
