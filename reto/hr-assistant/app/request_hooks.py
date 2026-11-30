"""Ganchos de una petición de ``POST /ask`` para el equipo de agentes.

``RequestHooks`` es el objeto ``hooks`` que reciben ``Supervisor`` y
``SingleAgentTeam`` (ver ``app.supervisor``). Lleva el ``request_id`` y el
cliente a los eventos ``audit``, ``fallback`` y ``agent_run``, y suma cada
agente a ``by_agent`` en ``/metrics``. El cliente es solo su nombre, nunca su
clave, y ningún evento lleva la pregunta ni la respuesta.
"""

from app.agent import AgentResult
from app.observability import ERROR_MODEL_FALLBACK


class RequestHooks:
    """Ganchos de una petición para el supervisor, los especialistas y el revisor.

    :param context: Dependencias de ``POST /ask``: ``config``, ``models``,
        ``prices``, ``tracer``, ``logger``, ``metrics`` y ``clock``
    :type context: object
    :param request_id: Id de la petición
    :type request_id: str
    :param client: Nombre del cliente autenticado
    :type client: str or None
    """

    def __init__(self, context, request_id, client):
        self._context = context
        self._request_id = request_id
        self._client = client

    def model_for(self, role, model_name):
        """Modelo de un papel, con reintentos y el evento ``fallback``.

        :param role: Papel del agente
        :type role: str
        :param model_name: Modelo principal
        :type model_name: str
        :return: Modelo con ``complete(messages)``
        :rtype: app.tracing.TracedModel
        """

        def on_fallback(**fields):
            """Escribe el evento ``fallback`` y lo cuenta en ``errors_by_type``."""
            self._context.logger.emit(
                "fallback",
                self._request_id,
                agent=role,
                client=self._client,
                **fields,
            )
            self._context.metrics.record_error(ERROR_MODEL_FALLBACK)

        return self._context.models.build(role, model_name, on_fallback)

    def observe(self, agent, function, result_of=None):
        """Corre un agente, mide su latencia con el reloj y emite ``agent_run``.

        Si la corrida lanza una excepción, igual deja su ``agent_run`` (con
        ``error_type``) y la cuenta como error del agente antes de relanzarla.

        :param agent: Nombre del agente
        :type agent: str
        :param function: Corrida del agente, sin argumentos
        :type function: collections.abc.Callable
        :param result_of: Saca el ``AgentResult`` propio del valor devuelto;
            por omisión el valor es el resultado
        :type result_of: collections.abc.Callable or None
        :return: Lo que devuelve ``function``
        :rtype: object
        """
        clock = self._context.clock
        start = clock.monotonic_ms()
        try:
            value = function()
        except Exception as error:
            self.agent_finished(
                agent,
                AgentResult(answer=""),
                clock.monotonic_ms() - start,
                error_type=type(error).__name__,
            )
            raise
        result = value if result_of is None else result_of(value)
        self.agent_finished(agent, result, clock.monotonic_ms() - start)
        return value

    def agent_finished(self, agent, result, latency_ms, error_type=None):
        """Emite el ``agent_run`` de un agente, suma sus métricas y anota su costo.

        Solo lleva conteos, tokens, costo y nombres: nunca la pregunta ni la
        respuesta. ``model`` es ``null`` si el agente no llamó al modelo. Cuenta
        como error si lanzó una excepción o se agotó su tope de vueltas.

        :param agent: Nombre del agente
        :type agent: str
        :param result: Resultado propio del agente
        :type result: app.agent.AgentResult
        :param latency_ms: Latencia de la corrida en milisegundos
        :type latency_ms: float
        :param error_type: Tipo de la excepción, si la hubo
        :type error_type: str or None
        """
        context = self._context
        cost_usd = float(
            result.cost_usd(context.prices, result.model or context.config.model_small)
        )
        latency_ms = round(latency_ms, 3)
        extra = {} if error_type is None else {"error_type": error_type}
        context.logger.emit(
            "agent_run",
            self._request_id,
            agent=agent,
            steps=result.steps,
            tools=list(result.tools_used),
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            cached_calls=result.cached_calls,
            cost_usd=cost_usd,
            latency_ms=latency_ms,
            stopped=result.stopped,
            model=result.model,
            client=self._client,
            **extra,
        )
        context.metrics.record_agent(
            agent, latency_ms, cost_usd, failed=error_type is not None or result.stopped
        )
        context.tracer.annotate(agent=agent, cost_usd=cost_usd)

    def tool_callback(self, agent):
        """Función que audita cada herramienta que ejecuta un agente.

        :param agent: Nombre del agente
        :type agent: str
        :return: Función ``audit(tool, args)``
        :rtype: collections.abc.Callable
        """

        def audit(tool, args):
            """Escribe el evento ``audit`` de una llamada a herramienta."""
            self._context.logger.emit(
                "audit",
                self._request_id,
                action="tool_call",
                tool=tool,
                args=args,
                agent=agent,
                client=self._client,
            )

        return audit

    def delegated(self, agent):
        """Escribe el evento ``audit`` de una delegación del supervisor.

        :param agent: Especialista en el que delega
        :type agent: str
        """
        self._context.logger.emit(
            "audit",
            self._request_id,
            action="delegation",
            agent=agent,
            client=self._client,
        )
