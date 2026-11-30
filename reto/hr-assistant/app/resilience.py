"""Reintentos con espera exponencial y modelo de respaldo.

``ResilientModel`` tiene la misma interfaz ``complete(messages)`` que cualquier
modelo. Ante ``ModelUnavailable`` reintenta con el mismo modelo; si sigue
fallando, pasa al otro. La espera se inyecta (``sleep``), así que las pruebas
nunca duermen.
"""

from app.llm import ModelUnavailable

MS_PER_SECOND = 1000.0


class NamedModel:
    """Le da nombre a un modelo que no lo trae (por ejemplo, uno de prueba).

    :param model: Objeto con el método ``complete(messages)``
    :type model: app.llm.LanguageModel
    :param name: Nombre con el que se cobra y se reporta
    :type name: str
    """

    def __init__(self, model, name):
        self.name = name
        self._model = model

    def complete(self, messages):
        """Delega en el modelo envuelto.

        :param messages: Mensajes con ``role`` y ``content``
        :type messages: list
        :return: Respuesta del modelo envuelto
        :rtype: app.llm.Completion
        """
        return self._model.complete(messages)


def backoff_seconds(backoff_ms, attempt):
    """Espera antes del reintento ``attempt`` (desde 1).

    :param backoff_ms: Espera base en milisegundos
    :type backoff_ms: int
    :param attempt: Número del reintento, desde 1
    :type attempt: int
    :return: ``backoff_ms * 2 ** (attempt - 1)`` en segundos
    :rtype: float
    """
    return backoff_ms * 2 ** (attempt - 1) / MS_PER_SECOND


class ResilientModel:
    """Modelo que reintenta y cambia al de respaldo si el principal no responde.

    :param primary: Modelo principal, con ``name`` y ``complete(messages)``
    :type primary: app.llm.LanguageModel
    :param fallback: Modelo de respaldo; ``None`` si no hay
    :type fallback: app.llm.LanguageModel or None
    :param retries: Reintentos por modelo después del primer intento
    :type retries: int
    :param backoff_ms: Espera base; se duplica en cada reintento
    :type backoff_ms: int
    :param sleep: Función que espera los segundos que recibe
    :type sleep: collections.abc.Callable
    :param on_fallback: Recibe ``from_model``, ``to_model`` y ``error_type``
        como argumentos con nombre al cambiar de modelo
    :type on_fallback: collections.abc.Callable or None
    """

    # La firma es la que fija la spec (punto 1.5): cada argumento es distinto.
    def __init__(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self, primary, fallback, retries, backoff_ms, sleep, on_fallback=None
    ):
        self._primary = primary
        self._fallback = fallback
        self._retries = retries
        self._backoff_ms = backoff_ms
        self._sleep = sleep
        self._on_fallback = on_fallback

    @property
    def name(self):
        """Nombre del modelo principal.

        :return: Nombre del modelo
        :rtype: str
        """
        return self._primary.name

    def complete(self, messages):
        """Pide la respuesta al principal y, si no responde, al de respaldo.

        :param messages: Mensajes con ``role`` y ``content``
        :type messages: list
        :return: Respuesta con ``model`` igual al modelo que respondió
        :rtype: app.llm.Completion
        :raises app.llm.ModelUnavailable: Si ninguno de los dos responde
        """
        try:
            return self._attempt(self._primary, messages)
        except ModelUnavailable as error:
            if self._fallback is None:
                raise
            if self._on_fallback is not None:
                self._on_fallback(
                    from_model=self._primary.name,
                    to_model=self._fallback.name,
                    error_type=type(error).__name__,
                )
        return self._attempt(self._fallback, messages)

    def _attempt(self, model, messages):
        """Llama a un modelo con sus reintentos y su espera exponencial.

        :param model: Modelo con ``name`` y ``complete(messages)``
        :type model: app.llm.LanguageModel
        :param messages: Mensajes con ``role`` y ``content``
        :type messages: list
        :return: Respuesta con ``model`` igual al nombre de ``model``
        :rtype: app.llm.Completion
        :raises app.llm.ModelUnavailable: Si falla en todos los intentos
        """
        last_error = None
        for attempt in range(self._retries + 1):
            if attempt > 0:
                self._sleep(backoff_seconds(self._backoff_ms, attempt))
            try:
                completion = model.complete(messages)
            except ModelUnavailable as error:
                last_error = error
                continue
            return completion._replace(model=model.name)
        raise last_error
