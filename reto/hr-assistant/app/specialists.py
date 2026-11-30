"""Especialistas: un ``Agent`` con nombre y una sola herramienta.

Mínimo privilegio: ``EmployeeAgent`` solo puede leer un empleado por su id y
``DepartmentAgent`` solo puede listar un departamento. Si el modelo pide la otra
herramienta, el agente la trata como desconocida y no la ejecuta.
"""

from app.agent import TOOL_GET_EMPLOYEE, TOOL_SEARCH_BY_DEPARTMENT, Agent
from app.llm import ROLE_DEPARTMENT, ROLE_EMPLOYEE


class EmployeeAgent(Agent):
    """Especialista en empleados (``employee_agent``): solo ``get_employee``.

    :param model: Objeto con el método ``complete(messages)``
    :type model: app.llm.LanguageModel
    :param directory: Directorio de empleados
    :type directory: app.directory.Directory
    :param max_steps: Tope de vueltas del bucle
    :type max_steps: int
    :param tracer: Trazador opcional que envuelve cada herramienta
    :type tracer: app.tracing.NullTracer or None
    """

    NAME = ROLE_EMPLOYEE
    TOOLS = (TOOL_GET_EMPLOYEE,)

    def __init__(self, model, directory, max_steps, tracer=None):
        super().__init__(
            model, directory, max_steps, tracer, tools=self.TOOLS, name=self.NAME
        )


class DepartmentAgent(Agent):
    """Especialista en departamentos (``department_agent``): solo
    ``search_by_department``.

    :param model: Objeto con el método ``complete(messages)``
    :type model: app.llm.LanguageModel
    :param directory: Directorio de empleados
    :type directory: app.directory.Directory
    :param max_steps: Tope de vueltas del bucle
    :type max_steps: int
    :param tracer: Trazador opcional que envuelve cada herramienta
    :type tracer: app.tracing.NullTracer or None
    """

    NAME = ROLE_DEPARTMENT
    TOOLS = (TOOL_SEARCH_BY_DEPARTMENT,)

    def __init__(self, model, directory, max_steps, tracer=None):
        super().__init__(
            model, directory, max_steps, tracer, tools=self.TOOLS, name=self.NAME
        )


SPECIALISTS = {
    EmployeeAgent.NAME: EmployeeAgent,
    DepartmentAgent.NAME: DepartmentAgent,
}
