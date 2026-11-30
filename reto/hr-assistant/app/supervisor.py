"""Supervisor que decide qué especialista responde, y el modo de un solo agente.

El supervisor aplica primero una regla en código (id ``EMP-\\d{4}``, departamento
conocido o los dos). Solo si la regla no decide, llama a ``MODEL_SMALL`` con un
único mensaje que empieza con ``Clasifica la pregunta: ``. Con los dos
especialistas, corren en paralelo con ``ThreadPoolExecutor``; cada hilo hereda
el contexto de la traza con ``contextvars.copy_context()``.

Ambos equipos (``Supervisor`` y ``SingleAgentTeam``) reciben por petición un
objeto ``hooks`` con cuatro métodos:

- ``model_for(role, model_name)``: el modelo (con reintentos) de ese papel.
- ``tool_callback(agent)``: la función ``(tool, args)`` que audita cada
  herramienta del agente.
- ``delegated(agent)``: avisa que el supervisor delegó en ese especialista.
- ``observe(agent, function, result_of=None)``: corre la función del agente,
  mide su latencia y emite su evento ``agent_run``.

Cada agente es un nodo de la traza con ``agent`` en sus metadatos: el
``supervisor`` es el padre de los especialistas, también de los que corren en
paralelo, porque cada hilo hereda el contexto.
"""

import contextvars
import functools
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from app.agent import Agent, AgentResult
from app.llm import (
    CLASSIFY_PREFIX,
    HELP_ANSWER,
    ROLE_AGENT,
    ROLE_DEPARTMENT,
    ROLE_EMPLOYEE,
    ROLE_SUPERVISOR,
    ROUTE_BOTH,
    ROUTE_DEPARTMENTS,
    ROUTE_EMPLOYEES,
    ROUTE_NONE,
    rule_route,
)
from app.specialists import SPECIALISTS
from app.tracing import NullTracer

SUPERVISOR_NAME = ROLE_SUPERVISOR
SINGLE_ROUTE = "single"
RULE_PREFIX = "rule:"
LLM_PREFIX = "llm:"
ANSWER_SEPARATOR = "\n"
# Orden fijo de los especialistas: primero empleados, después departamentos.
AGENTS_BY_ROUTE = {
    ROUTE_EMPLOYEES: (ROLE_EMPLOYEE,),
    ROUTE_DEPARTMENTS: (ROLE_DEPARTMENT,),
    ROUTE_BOTH: (ROLE_EMPLOYEE, ROLE_DEPARTMENT),
    ROUTE_NONE: (),
}


@dataclass
class TeamOutcome:
    """Resultado de un equipo de agentes para una pregunta.

    :param result: Totales de la petición (respuesta unida, pasos, herramientas,
        tokens y salidas de herramientas)
    :type result: app.agent.AgentResult
    :param agents_used: Especialistas que respondieron, en orden
    :type agents_used: list
    :param supervisor_route: ``rule:<destino>``, ``llm:<destino>`` o ``single``
    :type supervisor_route: str
    :param runs: Resultado de cada agente que participó, con su nombre como llave
    :type runs: dict
    """

    result: AgentResult
    agents_used: list
    supervisor_route: str
    runs: dict = field(default_factory=dict)


def parse_classification(text):
    """Lee la respuesta de clasificación del modelo.

    :param text: Texto devuelto por el modelo
    :type text: str
    :return: ``employees``, ``departments``, ``both`` o ``none``; cualquier otra
        respuesta vale ``none``
    :rtype: str
    """
    try:
        reply = json.loads(text)
    except (TypeError, ValueError):
        return ROUTE_NONE
    route = reply.get("route") if isinstance(reply, dict) else None
    return route if route in AGENTS_BY_ROUTE else ROUTE_NONE


def run_in_parallel(tasks):
    """Corre las tareas a la vez y devuelve sus resultados en el mismo orden.

    Cada tarea corre en una copia del contexto actual, para que herede el padre
    de la traza y sus metadatos. Una sola tarea corre en el hilo actual.

    :param tasks: Funciones sin argumentos
    :type tasks: list
    :return: El resultado de cada tarea, en orden
    :rtype: list
    :raises Exception: La excepción de la primera tarea que falle
    """
    if len(tasks) == 1:
        return [tasks[0]()]
    with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
        futures = [
            pool.submit(contextvars.copy_context().run, task) for task in tasks
        ]
        return [future.result() for future in futures]


def traced_agent(tracer, hooks, agent, function, result_of=None):
    """Envuelve la corrida de un agente como nodo de la traza y con ``agent_run``.

    El nodo se llama como el agente y lleva ``agent`` en sus metadatos. Dentro
    del nodo, ``hooks.observe`` mide la latencia, emite ``agent_run`` y anota el
    costo del agente en el nodo.

    :param tracer: Trazador de los nodos del árbol
    :type tracer: app.tracing.NullTracer or app.tracing.LangSmithTracer
    :param hooks: Ganchos de la petición
    :type hooks: object
    :param agent: Nombre del agente
    :type agent: str
    :param function: Corrida del agente
    :type function: collections.abc.Callable
    :param result_of: Saca el ``AgentResult`` propio del valor que devuelve
        ``function``; por omisión el valor es el resultado
    :type result_of: collections.abc.Callable or None
    :return: Función trazada con los mismos argumentos que ``function``
    :rtype: collections.abc.Callable
    """

    def observed(*args, **kwargs):
        """Corre el agente bajo la observación de la petición."""
        return hooks.observe(
            agent,
            functools.partial(function, *args, **kwargs),
            result_of=result_of,
        )

    return tracer.wrap(observed, agent, "chain", metadata={"agent": agent})


def _own_result(outcome):
    """Resultado propio del supervisor (su llamada de clasificación, si hubo).

    :param outcome: Resultado del equipo
    :type outcome: TeamOutcome
    :return: Pasos, tokens y modelo del supervisor, sin los especialistas
    :rtype: app.agent.AgentResult
    """
    return outcome.runs[SUPERVISOR_NAME]


def _combine(own, results, label):
    """Une las respuestas de los especialistas y suma los totales.

    Sin especialistas, la respuesta es el mensaje de ayuda.

    :param own: Resultado del supervisor (su llamada de clasificación, si hubo)
    :type own: app.agent.AgentResult
    :param results: Resultado de cada especialista, en orden, con su nombre
    :type results: dict
    :param label: ``supervisor_route`` de la decisión
    :type label: str
    :return: Totales de la petición
    :rtype: TeamOutcome
    """
    if results:
        answer = ANSWER_SEPARATOR.join(item.answer for item in results.values())
    else:
        answer = HELP_ANSWER
    total = AgentResult(answer=answer)
    total.merge(own)
    for result in results.values():
        total.merge(result)
    runs = {SUPERVISOR_NAME: own, **results}
    return TeamOutcome(total, list(results), label, runs)


class Supervisor:
    """Supervisor que delega en ``employee_agent``, ``department_agent`` o los dos.

    No guarda estado entre peticiones: los especialistas se crean en cada una
    con los modelos que da ``hooks``.

    :param directory: Directorio de empleados
    :type directory: app.directory.Directory
    :param max_steps: Tope de vueltas del bucle de cada especialista
    :type max_steps: int
    :param model_small: Modelo con el que clasifica (``MODEL_SMALL``)
    :type model_small: str
    :param tracer: Trazador de los nodos del árbol
    :type tracer: app.tracing.NullTracer or None
    """

    def __init__(self, directory, max_steps, model_small, tracer=None):
        self._directory = directory
        self._departments = tuple(directory.departments)
        self._max_steps = max_steps
        self._model_small = model_small
        self._tracer = tracer if tracer is not None else NullTracer()

    def run(self, question, history, model_name, hooks):
        """Responde la pregunta delegando en los especialistas.

        :param question: Pregunta ya limpia
        :type question: str
        :param history: Historial ya recortado por la ventana
        :type history: list
        :param model_name: Modelo del enrutador para los especialistas
        :type model_name: str
        :param hooks: Ganchos de la petición (modelos, auditoría y delegación)
        :type hooks: object
        :return: Totales, especialistas usados y cómo decidió el supervisor
        :rtype: TeamOutcome
        :raises app.llm.ModelUnavailable: Si un modelo no responde
        """
        traced = traced_agent(
            self._tracer,
            hooks,
            SUPERVISOR_NAME,
            functools.partial(self._run, hooks=hooks),
            result_of=_own_result,
        )
        return traced(question, history, model_name)

    def _run(self, question, history, model_name, hooks):
        """Cuerpo de ``run``, dentro del nodo ``supervisor`` de la traza.

        Los especialistas se crean y corren aquí dentro, así que sus nodos
        quedan como hijos de ``supervisor``.
        """
        own = AgentResult(answer=HELP_ANSWER)
        decision = rule_route(question, self._departments)
        if decision is None:
            decision = self._classify(question, hooks, own)
            label = LLM_PREFIX + decision
        else:
            label = RULE_PREFIX + decision
        agents = AGENTS_BY_ROUTE[decision]
        for agent in agents:
            hooks.delegated(agent)
        tasks = [
            self._task(agent, question, history, model_name, hooks)
            for agent in agents
        ]
        results = run_in_parallel(tasks) if tasks else []
        return _combine(own, dict(zip(agents, results)), label)

    def _classify(self, question, hooks, own):
        """Pide al modelo chico el destino de una pregunta que la regla no decide.

        :param question: Pregunta ya limpia
        :type question: str
        :param hooks: Ganchos de la petición
        :type hooks: object
        :param own: Resultado del supervisor, donde se suma la llamada
        :type own: app.agent.AgentResult
        :return: ``employees``, ``departments``, ``both`` o ``none``
        :rtype: str
        :raises app.llm.ModelUnavailable: Si el modelo no responde
        """
        model = hooks.model_for(ROLE_SUPERVISOR, self._model_small)
        completion = model.complete(
            [{"role": "user", "content": CLASSIFY_PREFIX + question}]
        )
        own.add_completion(completion)
        return parse_classification(completion.text)

    # Cada argumento es un dato distinto de la petición.
    def _task(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self, agent, question, history, model_name, hooks
    ):
        """Prepara la corrida de un especialista como función sin argumentos.

        :param agent: Nombre del especialista
        :type agent: str
        :param question: Pregunta ya limpia
        :type question: str
        :param history: Historial ya recortado
        :type history: list
        :param model_name: Modelo del enrutador
        :type model_name: str
        :param hooks: Ganchos de la petición
        :type hooks: object
        :return: Función que corre el especialista y devuelve su resultado
        :rtype: collections.abc.Callable
        """
        specialist = SPECIALISTS[agent](
            model=hooks.model_for(agent, model_name),
            directory=self._directory,
            max_steps=self._max_steps,
            tracer=self._tracer,
        )
        traced = traced_agent(self._tracer, hooks, agent, specialist.run)
        on_tool_call = hooks.tool_callback(agent)
        return lambda: traced(question, history, on_tool_call=on_tool_call)


class SingleAgentTeam:
    """Modo de un solo agente (``MULTI_AGENT=false``): el agente de la sesión 4.

    :param directory: Directorio de empleados
    :type directory: app.directory.Directory
    :param max_steps: Tope de vueltas del bucle
    :type max_steps: int
    :param tracer: Trazador de los nodos del árbol
    :type tracer: app.tracing.NullTracer or None
    """

    def __init__(self, directory, max_steps, tracer=None):
        self._directory = directory
        self._max_steps = max_steps
        self._tracer = tracer if tracer is not None else NullTracer()

    def run(self, question, history, model_name, hooks):
        """Responde con un solo agente que tiene las dos herramientas.

        :param question: Pregunta ya limpia
        :type question: str
        :param history: Historial ya recortado por la ventana
        :type history: list
        :param model_name: Modelo del enrutador
        :type model_name: str
        :param hooks: Ganchos de la petición
        :type hooks: object
        :return: Totales, ``agents_used == ["agent"]`` y ruta ``single``
        :rtype: TeamOutcome
        :raises app.llm.ModelUnavailable: Si el modelo no responde
        """
        agent = Agent(
            model=hooks.model_for(ROLE_AGENT, model_name),
            directory=self._directory,
            max_steps=self._max_steps,
            tracer=self._tracer,
        )
        traced = traced_agent(self._tracer, hooks, ROLE_AGENT, agent.run)
        result = traced(
            question, history, on_tool_call=hooks.tool_callback(ROLE_AGENT)
        )
        return TeamOutcome(result, [ROLE_AGENT], SINGLE_ROUTE, {ROLE_AGENT: result})
