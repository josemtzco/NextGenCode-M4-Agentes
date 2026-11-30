"""Agente con bucle con tope y herramientas de solo lectura.

Cada agente recibe la lista de herramientas que puede usar (``tools=``) y un
nombre (``name=``). Por omisión tiene las dos herramientas y se llama ``agent``:
es el agente único de la sesión 4.
"""

import json
from dataclasses import dataclass, field

TOOL_RESULT_PREFIX = "Resultado de la herramienta: "
STEP_LIMIT_ANSWER = (
    "No pude completar la respuesta. Intenta con una pregunta más concreta."
)
TOOL_GET_EMPLOYEE = "get_employee"
TOOL_SEARCH_BY_DEPARTMENT = "search_by_department"
ALL_TOOLS = (TOOL_GET_EMPLOYEE, TOOL_SEARCH_BY_DEPARTMENT)
DEFAULT_AGENT_NAME = "agent"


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
    :param tool_outputs: Salida de cada herramienta ejecutada, en orden; el
        revisor la usa para comprobar los ids citados
    :type tool_outputs: list
    :param billable_by_model: Tokens cobrables por modelo que respondió,
        ``{modelo: [entrada, salida]}``; la llave ``None`` es un modelo sin nombre
    :type billable_by_model: dict
    :param model: Último modelo que respondió; ``None`` si no hubo llamadas
    :type model: str or None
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
    tool_outputs: list = field(default_factory=list)
    billable_by_model: dict = field(default_factory=dict)
    model: str | None = None

    def add_completion(self, completion):
        """Suma una llamada al modelo: un paso, sus tokens y si fue cacheada.

        Los tokens cobrables se guardan también por el modelo que respondió,
        para cobrar con su precio aunque haya habido un respaldo.

        :param completion: Resultado de ``complete(messages)``
        :type completion: app.llm.Completion
        """
        self.steps += 1
        self.input_tokens += completion.input_tokens
        self.output_tokens += completion.output_tokens
        model = getattr(completion, "model", None)
        if model is not None:
            self.model = model
        if completion.cached:
            self.cached_calls += 1
            return
        self.billable_input_tokens += completion.input_tokens
        self.billable_output_tokens += completion.output_tokens
        tokens = self.billable_by_model.setdefault(model, [0, 0])
        tokens[0] += completion.input_tokens
        tokens[1] += completion.output_tokens

    def merge(self, other):
        """Suma a este resultado los pasos, herramientas y tokens de otro.

        La respuesta no se toca: quien combina decide cómo unirlas.

        :param other: Resultado de otro agente
        :type other: AgentResult
        """
        self.steps += other.steps
        self.tools_used.extend(other.tools_used)
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.stopped = self.stopped or other.stopped
        self.cached_calls += other.cached_calls
        self.billable_input_tokens += other.billable_input_tokens
        self.billable_output_tokens += other.billable_output_tokens
        self.tool_outputs.extend(other.tool_outputs)
        for model, (input_tokens, output_tokens) in other.billable_by_model.items():
            tokens = self.billable_by_model.setdefault(model, [0, 0])
            tokens[0] += input_tokens
            tokens[1] += output_tokens

    def cost_usd(self, prices, default_model):
        """Calcula el costo sumando cada modelo con su propio precio.

        :param prices: Tabla de precios
        :type prices: app.costs.PriceTable
        :param default_model: Modelo con el que se cobra una llamada sin nombre
        :type default_model: str
        :return: Costo en USD
        :rtype: float
        """
        return sum(
            prices.cost_usd(model or default_model, input_tokens, output_tokens)
            for model, (input_tokens, output_tokens) in self.billable_by_model.items()
        )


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
    :param tracer: Trazador opcional que envuelve cada herramienta como nodo
        hijo del agente, con ``agent`` en sus metadatos
    :type tracer: app.tracing.NullTracer or None
    :param tools: Nombres de las herramientas que puede usar; por omisión las
        dos. Una herramienta fuera de la lista se trata como desconocida
    :type tools: collections.abc.Iterable or None
    :param name: Nombre del agente en la API, el log y la traza
    :type name: str
    :raises ValueError: Si ``tools`` nombra una herramienta que no existe
    """

    # Cada argumento es una dependencia o un valor de configuración distinto.
    def __init__(  # pylint: disable=too-many-arguments
        self,
        model,
        directory,
        max_steps,
        tracer=None,
        *,
        tools=None,
        name=DEFAULT_AGENT_NAME,
    ):
        self.name = name
        self._model = model
        self._directory = directory
        self._max_steps = max_steps
        available = {
            TOOL_GET_EMPLOYEE: ("employee_id", self._get_employee),
            TOOL_SEARCH_BY_DEPARTMENT: ("department", self._search_by_department),
        }
        allowed = ALL_TOOLS if tools is None else tuple(tools)
        unknown = [tool for tool in allowed if tool not in available]
        if unknown:
            raise ValueError(f"herramientas que no existen: {', '.join(unknown)}")
        tools = {tool: available[tool] for tool in allowed}
        if tracer is not None:
            # Cada herramienta es un nodo hijo del agente, con su nombre.
            metadata = {"agent": self.name}
            tools = {
                tool: (
                    arg_name,
                    tracer.wrap(function, tool, "tool", metadata=metadata),
                )
                for tool, (arg_name, function) in tools.items()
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
            answer, tool_output = self._handle_reply(text, result, on_tool_call)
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

    def _handle_reply(self, text, result, on_tool_call=None):
        """Interpreta la respuesta del modelo.

        :param text: Texto devuelto por el modelo
        :type text: str
        :param result: Resultado donde se registran las herramientas ejecutadas
            y su salida
        :type result: AgentResult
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
        result.tools_used.append(reply["tool"])
        result.tool_outputs.append(output)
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
