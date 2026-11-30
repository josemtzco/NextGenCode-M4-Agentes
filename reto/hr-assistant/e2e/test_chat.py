"""Pruebas de punta a punta de la página del HR Assistant (spec/04 y spec/05).

Se ejecutan contra el producto vivo con el modelo simulado; la URL base la pone
la verificación con ``--base-url`` y la clave válida llega en ``E2E_API_KEY``.
"""

import os
import re

from playwright.sync_api import Page, expect

FIRST_QUESTION = "¿Quién es EMP-0001?"
SECOND_QUESTION = "¿En qué departamento trabaja EMP-0002?"
SPANISH_ERROR = re.compile(r"pregunta", re.IGNORECASE)
INVALID_KEY_TEXT = "Clave inválida"
REQUEST_ID_TEXT = re.compile(r"^request_id: \S+$")
EMPLOYEE_AND_DEPARTMENT_QUESTION = "¿Quién es EMP-0001 y quién trabaja en Ventas?"
EMPLOYEE_AGENT = "employee_agent"
DEPARTMENT_AGENT = "department_agent"
BOTH_AGENTS_IN_ORDER = re.compile(
    re.escape(EMPLOYEE_AGENT) + r"\W+" + re.escape(DEPARTMENT_AGENT)
)


def _open_with_key(page: Page, api_key: str) -> None:
    """Abre la página y escribe la clave en su campo.

    :param page: Página de Playwright
    :type page: Page
    :param api_key: Clave que se escribe en el campo ``api-key``
    :type api_key: str
    """
    page.goto("/")
    page.get_by_test_id("api-key").fill(api_key)


def _open_with_valid_key(page: Page) -> None:
    """Abre la página y escribe la clave válida que pone la verificación.

    :param page: Página de Playwright
    :type page: Page
    """
    _open_with_key(page, os.environ["E2E_API_KEY"])


def _send(page: Page, question: str) -> None:
    """Escribe una pregunta en la caja de texto y la envía con el botón.

    :param page: Página de Playwright abierta en el producto
    :type page: Page
    :param question: Texto que se escribe antes de enviar
    :type question: str
    """
    page.get_by_test_id("question").fill(question)
    page.get_by_test_id("send").click()


def test_sending_a_question_shows_the_answer_and_its_request_id(page: Page) -> None:
    """Con la clave, al preguntar aparecen la pregunta, la respuesta y su request_id."""
    _open_with_valid_key(page)
    _send(page, FIRST_QUESTION)

    request_id = page.get_by_test_id("request-id")
    expect(request_id).to_have_count(1)
    expect(request_id).to_have_text(REQUEST_ID_TEXT)
    answer = page.get_by_test_id("answer")
    expect(answer).to_contain_text(FIRST_QUESTION)
    expect(answer).to_have_text(
        re.compile(re.escape(FIRST_QUESTION) + r"\s*\S.*request_id: \S+", re.S)
    )


def test_sending_an_empty_question_shows_an_error_in_spanish(page: Page) -> None:
    """Enviar la caja vacía muestra un error en español y no llama a la API."""
    _open_with_valid_key(page)
    page.get_by_test_id("send").click()

    expect(page.get_by_test_id("answer")).to_contain_text(SPANISH_ERROR)
    expect(page.get_by_test_id("request-id")).to_have_count(0)


def test_sending_only_spaces_is_treated_as_an_empty_question(page: Page) -> None:
    """Una pregunta con solo espacios cuenta como vacía y muestra el error."""
    _open_with_valid_key(page)
    _send(page, "   ")

    expect(page.get_by_test_id("answer")).to_contain_text(SPANISH_ERROR)
    expect(page.get_by_test_id("request-id")).to_have_count(0)


def test_a_second_question_keeps_the_previous_conversation_on_screen(
    page: Page,
) -> None:
    """La segunda pregunta se agrega sin borrar la primera ni su respuesta."""
    _open_with_valid_key(page)
    _send(page, FIRST_QUESTION)
    request_ids = page.get_by_test_id("request-id")
    expect(request_ids).to_have_count(1)
    first_request_id = request_ids.first.inner_text()

    _send(page, SECOND_QUESTION)

    expect(request_ids).to_have_count(2)
    expect(request_ids.first).to_have_text(first_request_id)
    expect(request_ids.nth(1)).to_have_text(REQUEST_ID_TEXT)
    expect(request_ids.nth(1)).not_to_have_text(first_request_id)
    answer = page.get_by_test_id("answer")
    expect(answer).to_contain_text(FIRST_QUESTION)
    expect(answer).to_contain_text(SECOND_QUESTION)


def test_the_api_key_field_hides_what_is_typed(page: Page) -> None:
    """El campo de clave es de tipo contraseña."""
    page.goto("/")

    expect(page.get_by_test_id("api-key")).to_have_attribute("type", "password")


def test_a_wrong_api_key_shows_invalid_key_in_spanish(page: Page) -> None:
    """Con una clave equivocada la página muestra «Clave inválida» y no responde."""
    wrong_key = "wrong-" + os.environ["E2E_API_KEY"]
    _open_with_key(page, wrong_key)
    _send(page, FIRST_QUESTION)

    answer = page.get_by_test_id("answer")
    expect(answer).to_contain_text(INVALID_KEY_TEXT)
    expect(answer).not_to_contain_text(wrong_key)


def test_asking_about_an_employee_shows_the_employee_agent(page: Page) -> None:
    """Una pregunta solo por un empleado muestra employee_agent y nadie más."""
    _open_with_valid_key(page)
    _send(page, FIRST_QUESTION)

    agents = page.get_by_test_id("agents")
    expect(agents).to_have_count(1)
    expect(agents).to_contain_text(EMPLOYEE_AGENT)
    expect(agents).not_to_contain_text(DEPARTMENT_AGENT)


def test_asking_about_an_employee_and_a_department_shows_both_agents(
    page: Page,
) -> None:
    """Con id y departamento se muestran los dos agentes, primero el de empleados."""
    _open_with_valid_key(page)
    _send(page, EMPLOYEE_AND_DEPARTMENT_QUESTION)

    agents = page.get_by_test_id("agents")
    expect(agents).to_have_count(1)
    expect(agents).to_have_text(BOTH_AGENTS_IN_ORDER)
