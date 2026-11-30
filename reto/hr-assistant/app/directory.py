"""Directorio de empleados de solo lectura cargado desde ``employees.json``."""

import json
import unicodedata
from pathlib import Path


def normalize_text(text):
    """Normaliza un texto para compararlo sin mayúsculas ni acentos.

    :param text: Texto original
    :type text: str
    :return: Texto en minúsculas y sin marcas diacríticas
    :rtype: str
    """
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(char for char in decomposed if not unicodedata.combining(char))
    return stripped.casefold()


class Directory:
    """Directorio de empleados que se carga una sola vez y no cambia.

    :param path: Ruta del archivo JSON con la lista de empleados
    :type path: str or pathlib.Path
    """

    def __init__(self, path):
        with Path(path).open(encoding="utf-8") as handle:
            employees = json.load(handle)
        self._employees = tuple(dict(employee) for employee in employees)

    @property
    def departments(self):
        """Departamentos conocidos, sin repetir y en orden alfabético.

        :return: Nombres de departamento tal como aparecen en los datos
        :rtype: list
        """
        return sorted({employee["department"] for employee in self._employees})

    def get_employee(self, employee_id):
        """Busca un empleado por su id.

        :param employee_id: Id del empleado, por ejemplo ``EMP-0004``
        :type employee_id: str
        :return: Copia de los datos del empleado o ``None`` si no existe
        :rtype: dict or None
        """
        wanted = str(employee_id).strip().upper()
        for employee in self._employees:
            if employee["id"].upper() == wanted:
                return dict(employee)
        return None

    def search_by_department(self, department):
        """Lista los empleados de un departamento.

        La comparación no distingue mayúsculas ni acentos.

        :param department: Nombre del departamento
        :type department: str
        :return: Copias de los empleados del departamento (vacía si no hay)
        :rtype: list
        """
        wanted = normalize_text(str(department).strip())
        return [
            dict(employee)
            for employee in self._employees
            if normalize_text(employee["department"]) == wanted
        ]
