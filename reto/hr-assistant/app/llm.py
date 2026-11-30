"""Interfaz del modelo de lenguaje, modelo simulado y modelo real por AI Gateway.

El agente solo conoce ``complete(messages)``, que devuelve un ``Completion`` con el
texto de la respuesta (un objeto JSON según el protocolo), los tokens de entrada y
salida y si la llamada salió del caché.
"""

import json
import re
from typing import NamedTuple, Protocol

import httpx

from app.directory import normalize_text

TOOL_RESULT_PREFIX = "Resultado de la herramienta: "
ANSWER_PREFIX = "Según el directorio: "
HELP_ANSWER = "Pregúntame por un empleado (EMP-0001) o un departamento."
EMPLOYEE_ID_PATTERN = re.compile(r"EMP-\d{4}")
GATEWAY_URL_TEMPLATE = (
    "https://gateway.ai.cloudflare.com/v1/{account_id}/{gateway_id}"
    "/workers-ai/v1/chat/completions"
)
GATEWAY_TIMEOUT_SECONDS = 30.0
CACHE_TTL_HEADER = "cf-aig-cache-ttl"
CACHE_STATUS_HEADER = "cf-aig-cache-status"
CACHE_HIT = "HIT"
GATEWAY_AUTH_HEADER = "cf-aig-authorization"
SYSTEM_PROMPT = (
    "Eres el asistente de Recursos Humanos. Responde SIEMPRE con un solo objeto "
    "JSON y nada más. Para consultar el directorio usa una herramienta: "
    '{"tool": "get_employee", "args": {"employee_id": "EMP-0001"}} o '
    '{"tool": "search_by_department", "args": {"department": "Ventas"}}. '
    "Cuando recibas un mensaje que empieza con 'Resultado de la herramienta:' "
    'o ya sepas la respuesta, contesta en español con {"answer": "..."}. '
    "No inventes datos que no estén en el directorio."
)


class Completion(NamedTuple):
    """Resultado de una llamada al modelo.

    :param text: Texto JSON de la respuesta según el protocolo
    :type text: str
    :param input_tokens: Tokens de entrada
    :type input_tokens: int
    :param output_tokens: Tokens de salida
    :type output_tokens: int
    :param cached: ``True`` si la llamada salió del caché y no cuesta
    :type cached: bool
    """

    text: str
    input_tokens: int
    output_tokens: int
    cached: bool


class ModelUnavailable(Exception):
    """El modelo real no respondió o respondió algo que no se puede usar."""


class LanguageModel(Protocol):
    """Interfaz que debe cumplir cualquier modelo usado por el agente."""

    def complete(self, messages):
        """Genera la siguiente respuesta de la conversación.

        :param messages: Mensajes con ``role`` y ``content``
        :type messages: list
        :return: Texto JSON, tokens y si salió del caché
        :rtype: Completion
        """


def count_words(text):
    """Cuenta palabras separadas por espacios.

    :param text: Texto a contar
    :type text: str
    :return: Número de palabras
    :rtype: int
    """
    return len(text.split())


class FakeModel:
    """Modelo simulado que decide con reglas fijas sobre el último mensaje.

    Tiene nombre para que su costo se calcule con el precio de ese modelo.

    :param name: Nombre del modelo que simula
    :type name: str
    :param departments: Departamentos que existen en los datos
    :type departments: list
    """

    def __init__(self, name, departments):
        self.name = name
        self._departments = tuple(departments)

    def complete(self, messages):
        """Responde con una herramienta o una respuesta según las reglas.

        :param messages: Mensajes con ``role`` y ``content``
        :type messages: list
        :return: Texto JSON y tokens contados como palabras; nunca cacheado
        :rtype: Completion
        """
        last = messages[-1]["content"] if messages else ""
        reply = json.dumps(self._decide(last), ensure_ascii=False)
        input_tokens = sum(count_words(message["content"]) for message in messages)
        return Completion(reply, input_tokens, count_words(reply), False)

    def _decide(self, last):
        """Aplica las cuatro reglas en orden de prioridad.

        :param last: Contenido del último mensaje
        :type last: str
        :return: Objeto del protocolo (herramienta o respuesta)
        :rtype: dict
        """
        if last.startswith(TOOL_RESULT_PREFIX):
            return {"answer": ANSWER_PREFIX + last[len(TOOL_RESULT_PREFIX):]}
        match = EMPLOYEE_ID_PATTERN.search(last)
        if match:
            return {"tool": "get_employee", "args": {"employee_id": match.group(0)}}
        department = self._find_department(last)
        if department is not None:
            return {"tool": "search_by_department", "args": {"department": department}}
        return {"answer": HELP_ANSWER}

    def _find_department(self, text):
        """Busca un departamento conocido mencionado en el texto.

        :param text: Texto donde buscar
        :type text: str
        :return: Nombre del departamento o ``None``
        :rtype: str or None
        """
        normalized = normalize_text(text)
        for department in self._departments:
            if normalize_text(department) in normalized:
                return department
        return None


def to_protocol_json(content):
    """Convierte el texto del modelo real en un objeto JSON del protocolo.

    Si el texto es un objeto JSON, se usa tal cual. Si no, se extrae el primer
    objeto ``{...}`` que contenga; si no hay ninguno, el texto es la respuesta.

    :param content: Texto devuelto por el modelo
    :type content: str
    :return: Texto de un objeto JSON
    :rtype: str
    """
    stripped = content.strip()
    decoder = json.JSONDecoder()
    start = stripped.find("{")
    while start != -1:
        try:
            value, _ = decoder.raw_decode(stripped, start)
        except ValueError:
            value = None
        if isinstance(value, dict):
            return json.dumps(value, ensure_ascii=False)
        start = stripped.find("{", start + 1)
    return json.dumps({"answer": stripped}, ensure_ascii=False)


class GatewayModel:
    """Modelo real de Workers AI a través de Cloudflare AI Gateway.

    El cliente HTTP se inyecta para que las pruebas nunca salgan a la red. Los
    tokens solo viajan en los encabezados ``Authorization`` y, si hay
    ``CF_AIG_TOKEN``, ``cf-aig-authorization``: nunca aparecen en errores ni logs.

    :param name: Nombre del modelo de Workers AI
    :type name: str
    :param config: Configuración con las variables ``CF_*`` y las palancas
    :type config: app.config.Config
    :param client: Cliente HTTP; por omisión uno con tiempo límite
    :type client: httpx.Client or None
    """

    def __init__(self, name, config, client=None):
        self.name = name
        self._config = config
        self._client = (
            client
            if client is not None
            else httpx.Client(timeout=GATEWAY_TIMEOUT_SECONDS)
        )
        self._url = GATEWAY_URL_TEMPLATE.format(
            account_id=config.cf_account_id, gateway_id=config.cf_gateway_id
        )

    def _headers(self):
        """Arma los encabezados de la llamada.

        :return: Encabezados con ``Authorization`` y, si aplican, el token del
            gateway autenticado y el TTL del caché
        :rtype: dict
        """
        headers = {"Authorization": f"Bearer {self._config.cf_api_token}"}
        if self._config.cf_aig_token:
            headers[GATEWAY_AUTH_HEADER] = f"Bearer {self._config.cf_aig_token}"
        if self._config.cache_ttl_seconds > 0:
            headers[CACHE_TTL_HEADER] = str(self._config.cache_ttl_seconds)
        return headers

    def complete(self, messages):
        """Llama al gateway y devuelve la respuesta en el protocolo JSON.

        :param messages: Mensajes con ``role`` y ``content``
        :type messages: list
        :return: Texto JSON, tokens de ``usage`` y si salió del caché
        :rtype: Completion
        :raises ModelUnavailable: Si hay error de red, tiempo agotado, estado
            distinto de 2xx o un cuerpo sin ``choices`` o ``usage``
        """
        body = {
            "model": self.name,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}]
            + [dict(message) for message in messages],
            "max_tokens": self._config.model_max_tokens,
            "temperature": self._config.model_temperature,
        }
        try:
            response = self._client.post(
                self._url, json=body, headers=self._headers()
            )
        except httpx.HTTPError as error:
            raise ModelUnavailable(
                f"el gateway no respondió: {type(error).__name__}"
            ) from None
        if not response.is_success:
            raise ModelUnavailable(
                f"el gateway respondió el estado {response.status_code}"
            )
        return self._parse(response)

    def _parse(self, response):
        """Lee el texto, los tokens y el estado del caché de la respuesta.

        :param response: Respuesta HTTP exitosa del gateway
        :type response: httpx.Response
        :return: Respuesta en el protocolo JSON
        :rtype: Completion
        :raises ModelUnavailable: Si el cuerpo no tiene ``choices`` o ``usage``
        """
        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
            input_tokens = int(data["usage"]["prompt_tokens"])
            output_tokens = int(data["usage"]["completion_tokens"])
        except (ValueError, KeyError, IndexError, TypeError):
            raise ModelUnavailable(
                "el gateway respondió un cuerpo incompleto"
            ) from None
        if not isinstance(content, str):
            raise ModelUnavailable("el gateway respondió un contenido que no es texto")
        cache_status = response.headers.get(CACHE_STATUS_HEADER, "")
        return Completion(
            to_protocol_json(content),
            input_tokens,
            output_tokens,
            cache_status.strip().upper() == CACHE_HIT,
        )


def build_models(config, departments, client=None):
    """Crea los dos modelos de la configuración, con su nombre como clave.

    :param config: Configuración de la aplicación
    :type config: app.config.Config
    :param departments: Departamentos conocidos del directorio
    :type departments: list
    :param client: Cliente HTTP para ``gateway``; por omisión uno nuevo
    :type client: httpx.Client or None
    :return: ``{MODEL_SMALL: modelo, MODEL_LARGE: modelo}``
    :rtype: dict
    :raises ValueError: Si el proveedor no está soportado
    """
    names = (config.model_small, config.model_large)
    if config.model_provider == "fake":
        return {name: FakeModel(name, departments) for name in names}
    if config.model_provider == "gateway":
        if client is None:
            client = httpx.Client(timeout=GATEWAY_TIMEOUT_SECONDS)
        return {name: GatewayModel(name, config, client) for name in names}
    raise ValueError(f"MODEL_PROVIDER no soportado: {config.model_provider!r}")
