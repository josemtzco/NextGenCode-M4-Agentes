"""Pruebas de ``app.directory``: búsqueda por departamento."""

from conftest import EMPLOYEES_PATH

from app.directory import Directory


def test_department_search_ignores_case_and_accents():
    """``TECNOLOGIA`` encuentra a los tres empleados de ``Tecnología``."""
    directory = Directory(EMPLOYEES_PATH)

    employees = directory.search_by_department("TECNOLOGIA")

    ids = sorted(employee["id"] for employee in employees)
    assert ids == ["EMP-0001", "EMP-0003", "EMP-0004"]


def test_unknown_department_returns_no_employees():
    """Un departamento que no existe devuelve una lista vacía, sin error."""
    directory = Directory(EMPLOYEES_PATH)

    assert directory.search_by_department("Marketing") == []
