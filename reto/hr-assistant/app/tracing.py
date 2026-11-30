"""Trazas opcionales en LangSmith.

``build_tracer(config)`` devuelve un trazador nulo, que deja las funciones tal
cual, salvo que ``LANGSMITH_TRACING`` sea ``true`` y exista ``LANGSMITH_API_KEY``.
Solo entonces se importa ``langsmith``; la clave la lee su cliente del entorno y
este módulo nunca la toca.

Cada ``POST /ask`` es un árbol (spec/05-reto.md, punto 4.1)::

    ask
      supervisor
        employee_agent / department_agent (hermanos si corren en paralelo)
          llm, get_employee / search_by_department
      reviewer

``context(request_id, client)`` pone ``request_id`` y ``client`` en los
metadatos de todos los nodos de la petición; ``wrap(..., metadata=...)`` agrega
los propios del nodo, como ``agent``. ``annotate(...)`` suma metadatos al nodo
que está corriendo (por ejemplo, ``cost_usd`` al terminar un agente). Nunca se
manda una clave, y el texto de preguntas y respuestas solo viaja si
``HIDE_INPUTS``/``HIDE_OUTPUTS`` valen ``false``.
"""

import importlib
from contextlib import nullcontext

LLM_NODE = "llm"


class NullTracer:
    """Trazador que no hace nada: el producto funciona igual sin LangSmith."""

    active = False

    def wrap(self, function, name, run_type, metadata=None):
        """Devuelve la función sin cambios.

        :param function: Función a trazar
        :type function: callable
        :param name: Nombre del nodo
        :type name: str
        :param run_type: Tipo de nodo (``chain``, ``llm`` o ``tool``)
        :type run_type: str
        :param metadata: Metadatos propios del nodo (por ejemplo ``agent``)
        :type metadata: dict or None
        :return: La misma función
        :rtype: callable
        """
        del name, run_type, metadata
        return function

    def context(self, request_id, client):
        """Devuelve un contexto vacío.

        :param request_id: Id de la petición
        :type request_id: str
        :param client: Nombre del cliente que pregunta (nunca su clave)
        :type client: str or None
        :return: Contexto que no hace nada
        :rtype: contextlib.AbstractContextManager
        """
        del request_id, client
        return nullcontext()

    def annotate(self, **metadata):
        """No hace nada.

        :param metadata: Metadatos que se agregarían al nodo actual
        :type metadata: object
        """
        del metadata


class LangSmithTracer:
    """Trazador basado en ``langsmith.traceable``.

    :param langsmith: Módulo ``langsmith`` ya importado (o uno falso en pruebas)
    :type langsmith: module
    :param hide_inputs: Si no se mandan las entradas de cada traza
    :type hide_inputs: bool
    :param hide_outputs: Si no se mandan las salidas de cada traza
    :type hide_outputs: bool
    """

    active = True

    def __init__(self, langsmith, hide_inputs, hide_outputs):
        self._langsmith = langsmith
        self._client = langsmith.Client(
            hide_inputs=hide_inputs, hide_outputs=hide_outputs
        )

    def wrap(self, function, name, run_type, metadata=None):
        """Envuelve la función con ``traceable`` y los metadatos del nodo.

        :param function: Función a trazar
        :type function: callable
        :param name: Nombre del nodo
        :type name: str
        :param run_type: Tipo de nodo (``chain``, ``llm`` o ``tool``)
        :type run_type: str
        :param metadata: Metadatos propios del nodo (por ejemplo ``agent``)
        :type metadata: dict or None
        :return: Función trazada
        :rtype: callable
        """
        decorator = self._langsmith.traceable(
            name=name,
            run_type=run_type,
            client=self._client,
            metadata=dict(metadata or {}),
        )
        return decorator(function)

    def context(self, request_id, client):
        """Abre un contexto de trazas con el id y el cliente en los metadatos.

        La clave del cliente nunca llega aquí: solo su nombre.

        :param request_id: Id de la petición
        :type request_id: str
        :param client: Nombre del cliente que pregunta
        :type client: str or None
        :return: Contexto de ``langsmith.tracing_context``
        :rtype: contextlib.AbstractContextManager
        """
        return self._langsmith.tracing_context(
            metadata={"request_id": request_id, "client": client}, enabled=True
        )

    def annotate(self, **metadata):
        """Agrega metadatos al nodo que está corriendo, si hay uno.

        Sirve para lo que se sabe al final, como ``cost_usd``. Solo recibe
        números y nombres, nunca texto de la petición.

        :param metadata: Metadatos que se agregan al nodo actual
        :type metadata: object
        """
        current = getattr(self._langsmith, "get_current_run_tree", None)
        run = current() if callable(current) else None
        if run is not None and hasattr(run, "add_metadata"):
            run.add_metadata(metadata)


class TracedModel:
    """Modelo cuyo ``complete`` queda trazado como el nodo ``llm`` de un agente.

    :param model: Modelo con ``complete(messages)``
    :type model: app.llm.LanguageModel
    :param tracer: Trazador a usar
    :type tracer: NullTracer or LangSmithTracer
    :param agent: Agente que usa el modelo (va en los metadatos del nodo)
    :type agent: str or None
    """

    def __init__(self, model, tracer, agent=None):
        self.complete = tracer.wrap(
            model.complete, LLM_NODE, "llm", metadata={"agent": agent}
        )


def build_tracer(config, importer=importlib.import_module):
    """Crea el trazador que corresponde a la configuración.

    :param config: Configuración de la aplicación
    :type config: app.config.Config
    :param importer: Función que importa un módulo por nombre (inyectable)
    :type importer: callable
    :return: Trazador de LangSmith si está encendido y hay clave; si no, nulo
    :rtype: NullTracer or LangSmithTracer
    """
    if not (config.langsmith_tracing and config.langsmith_key_present):
        return NullTracer()
    return LangSmithTracer(
        importer("langsmith"), config.hide_inputs, config.hide_outputs
    )
