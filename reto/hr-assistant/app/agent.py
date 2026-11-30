"""Agente único con bucle con tope y dos herramientas de solo lectura."""

import json
from dataclasses import dataclass, field

TOOL_RESULT_PREFIX = "Resultado de la herramienta: "
STEP_LIMIT_ANSWER = (
    "No pude completar la respuesta. Intenta con una pregunta más concreta."
)


# Un campo por dato que reportan /ask y el log: agruparlos no aclara nada.
@dataclass
class AgentResult:  # pylint: disable=too-many-instance-attributes
    """Resultado de una ejecución del agente.

    :param answer: Respuesta final en español
    :type answer: str
    :param steps: Vueltas del bucle consumidas
    :type steps: int
    :param tools_used: Nombres de las herramientas ejecutadas, en orden
    :type tools_used: list
    :param input_tokens: Tokens de entrada acumulados
    :type input_tokens: int
    :param output_tokens: Tokens de salida acumulados
    :type output_tokens: int
    :param stopped: ``True`` si se agotó el tope de vueltas sin respuesta
    :type stopped: bool
    :param cached_calls: Llamadas al modelo que salieron del caché
    :type cached_calls: int
    :param billable_input_tokens: Tokens de entrada de llamadas no cacheadas
    :type billable_input_tokens: int
    :param billable_output_tokens: Tokens de salida de llamadas no cacheadas
    :type billable_output_tokens: int
    """

    answer: str = STEP_LIMIT_ANSWER
    steps: int = 0
    tools_used: list = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    stopped: bool = False
    cached_calls: int = 0
    billable_input_tokens: int = 0
    billable_output_tokens: int = 0

    def add_completion(self, completion):
        """Suma una llamada al modelo: un paso, sus tokens y si fue cacheada.

        :param completion: Resultado de ``complete(messages)``
        :type completion: app.llm.Completion
        """
        self.steps += 1
        self.input_tokens += completion.input_tokens
        self.output_tokens += completion.output_tokens
        if completion.cached:
            self.cached_calls += 1
        else:
            self.billable_input_tokens += completion.input_tokens
            self.billable_output_tokens += completion.output_tokens


class ToolError(Exception):
    """Error al interpretar o ejecutar la petición de herramienta del modelo."""


def _format_employee(employee):
    """Da formato legible a un empleado.

    :param employee: Datos del empleado
    :type employee: dict
    :return: Texto con los datos del empleado
    :rtype: str
    """
    return (
        f"{employee['id']} {employee['name']}, {employee['role']} "
        f"en {employee['department']}, ingreso {employee['start_date']}, "
        f"estado {employee['status']}"
    )


class Agent:
    """Agente que alterna entre el modelo y las herramientas hasta responder.

    El agente no guarda estado entre ejecuciones: cada ``run`` usa variables
    locales, así que una misma instancia sirve a todas las peticiones.

    :param model: Objeto con el método ``complete(messages)``
    :type model: app.llm.LanguageModel
    :param directory: Directorio de empleados
    :type directory: app.directory.Directory
    :param max_steps: Tope de vueltas del bucle
    :type max_steps: int
    :param tracer: Trazador opcional que envuelve cada herramienta
    :type tracer: app.tracing.NullTracer or None
    """

    def __init__(self, model, directory, max_steps, tracer=None):
        self._model = model
        self._directory = directory
        self._max_steps = max_steps
        tools = {
            "get_employee": ("employee_id", self._get_employee),
            "search_by_department": ("department", self._search_by_department),
        }
        if tracer is not None:
            tools = {
                name: (arg_name, tracer.wrap(function, name, "tool"))
                for name, (arg_name, function) in tools.items()
            }
        self._tools = tools

    def run(self, question, history=None, on_tool_call=None):
        """Responde una pregunta usando el modelo y las herramientas.

        :param question: Pregunta de la persona
        :type question: str
        :param history: Mensajes previos con ``role`` y ``content``
        :type history: list or None
        :param on_tool_call: Función que recibe ``(tool, args)`` por cada
            herramienta ejecutada
        :type on_tool_call: callable or None
        :return: Respuesta, pasos, herramientas, tokens totales y cobrables,
            llamadas cacheadas y si se agotó el tope
        :rtype: AgentResult
        """
        messages = [dict(message) for message in history or []]
        messages.append({"role": "user", "content": question})
        result = AgentResult()
        while result.steps < self._max_steps:
            completion = self._model.complete(
                [dict(message) for message in messages]
            )
            result.add_completion(completion)
            text = completion.text
            answer, tool_output = self._handle_reply(
                text, result.tools_used, on_tool_call
            )
            if answer is not None:
                result.answer = answer
                return result
            messages.append({"role": "assistant", "content": text})
            messages.append(
                {"role": "user", "content": TOOL_RESULT_PREFIX + tool_output}
            )
        result.answer = STEP_LIMIT_ANSWER
        result.stopped = True
        return result

    def _handle_reply(self, text, tools_used, on_tool_call=None):
        """Interpreta la respuesta del modelo.

        :param text: Texto devuelto por el modelo
        :type text: str
        :param tools_used: Lista donde se registran las herramientas ejecutadas
        :type tools_used: list
        :param on_tool_call: Función que recibe ``(tool, args)`` si la
            herramienta se ejecutó
        :type on_tool_call: callable or None
        :return: ``(respuesta, None)`` si el modelo respondió, o
            ``(None, resultado)`` con el resultado de la herramienta o el error
        :rtype: tuple
        """
        try:
            reply = json.loads(text)
        except (TypeError, ValueError):
            return None, "error: la respuesta no es un objeto JSON válido."
        if not isinstance(reply, dict):
            return None, "error: la respuesta no es un objeto JSON válido."
        if isinstance(reply.get("answer"), str):
            return reply["answer"], None
        try:
            output = self._run_tool(reply.get("tool"), reply.get("args"))
        except ToolError as error:
            return None, f"error: {error}"
        tools_used.append(reply["tool"])
        if on_tool_call is not None:
            on_tool_call(reply["tool"], dict(reply["args"]))
        return None, output

    def _run_tool(self, name, args):
        """Ejecuta una herramienta conocida con sus argumentos.

        :param name: Nombre de la herramienta
        :type name: str
        :param args: Argumentos de la herramienta
        :type args: dict
        :return: Resultado en texto
        :rtype: str
        :raises ToolError: Si la herramienta no existe o faltan argumentos
        """
        if not isinstance(name, str) or name not in self._tools:
            known = ", ".join(self._tools)
            raise ToolError(f"herramienta desconocida {name!r}; disponibles: {known}.")
        arg_name, function = self._tools[name]
        if not isinstance(args, dict) or not isinstance(args.get(arg_name), str):
            raise ToolError(f"{name} requiere el argumento de texto {arg_name!r}.")
        return function(args[arg_name])

    def _get_employee(self, employee_id):
        """Herramienta ``get_employee``.

        :param employee_id: Id del empleado
        :type employee_id: str
        :return: Datos del empleado o aviso de que no existe
        :rtype: str
        """
        employee = self._directory.get_employee(employee_id)
        if employee is None:
            return f"El empleado {employee_id} no existe en el directorio."
        return _format_employee(employee)

    def _search_by_department(self, department):
        """Herramienta ``search_by_department``.

        :param department: Nombre del departamento
        :type department: str
        :return: Lista de empleados o aviso de que no hay
        :rtype: str
        """
        employees = self._directory.search_by_department(department)
        if not employees:
            return f"No hay empleados en el departamento {department}."
        lines = "; ".join(_format_employee(employee) for employee in employees)
        return f"Empleados de {department}: {lines}"
