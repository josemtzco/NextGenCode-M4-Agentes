"""Acceso por clave de cliente y límite de peticiones por cliente.

Las claves se comparan con ``hmac.compare_digest`` contra todas las entradas, sin
cortar en la primera que coincide. Ningún mensaje de este módulo incluye el valor
de una clave: los errores de formato dicen la posición y el largo de la entrada.

El límite es una ventana deslizante de 60 segundos por cliente, medida con el
``Clock`` inyectado, para que las pruebas no tengan que esperar.
"""

import hmac
import math
import threading
from collections import deque

from app.errors import ConfigError

API_KEYS_VARIABLE = "API_KEYS"
ENTRY_SEPARATOR = ","
CLIENT_SEPARATOR = ":"
KEY_ENCODING = "utf-8"
WINDOW_SECONDS = 60
MS_PER_SECOND = 1000.0
MIN_RETRY_AFTER_SECONDS = 1


def _entry_error(position, entry, reason):
    """Arma el error de una entrada mal formada sin revelar su contenido.

    :param position: Posición de la entrada, contando desde 1
    :type position: int
    :param entry: Entrada sin espacios a los lados (solo se usa su largo)
    :type entry: str
    :param reason: Qué le falta a la entrada
    :type reason: str
    :return: Error listo para lanzar
    :rtype: app.errors.ConfigError
    """
    return ConfigError(
        f"{API_KEYS_VARIABLE} mal formada: la entrada {position} "
        f"(largo {len(entry)}) {reason}; "
        "el formato es cliente:clave,cliente2:clave2"
    )


def _parse_entry(position, entry):
    """Separa una entrada ``cliente:clave`` en su primer ``:``.

    :param position: Posición de la entrada, contando desde 1
    :type position: int
    :param entry: Entrada sin espacios a los lados
    :type entry: str
    :return: Par ``(cliente, clave)`` sin espacios a los lados
    :rtype: tuple
    :raises app.errors.ConfigError: Si la entrada está vacía, no tiene ``:``, o
        el cliente o la clave están vacíos
    """
    if not entry:
        raise _entry_error(position, entry, "está vacía")
    client, separator, key = entry.partition(CLIENT_SEPARATOR)
    if not separator:
        raise _entry_error(position, entry, "no tiene ':'")
    client, key = client.strip(), key.strip()
    if not client:
        raise _entry_error(position, entry, "no tiene nombre de cliente")
    if not key:
        raise _entry_error(position, entry, "no tiene clave")
    return client, key


class ApiKeys:
    """Claves de acceso por cliente.

    :param keys_by_client: Clave de cada cliente, con el nombre como llave
    :type keys_by_client: Mapping
    """

    def __init__(self, keys_by_client):
        self._entries = tuple(
            (client, key.encode(KEY_ENCODING))
            for client, key in keys_by_client.items()
        )
        self._keys_by_client = dict(keys_by_client)

    def __repr__(self):
        """Muestra solo los nombres de los clientes, nunca las claves.

        :return: Representación sin secretos
        :rtype: str
        """
        return f"ApiKeys(clients={sorted(self._keys_by_client)!r})"

    @property
    def keys_by_client(self):
        """Copia de la clave de cada cliente, para guardarla en la configuración.

        :return: Clave de cada cliente, con el nombre como llave
        :rtype: dict
        """
        return dict(self._keys_by_client)

    def client_for(self, candidate):
        """Devuelve el cliente dueño de la clave, o ``None`` si no hay ninguno.

        Compara con ``hmac.compare_digest`` contra todas las claves, aunque ya
        haya encontrado una, para que el tiempo no delate cuál coincide.

        :param candidate: Valor del encabezado ``X-API-Key`` o ``None``
        :type candidate: str or None
        :return: Nombre del cliente, o ``None`` si la clave falta o no existe
        :rtype: str or None
        """
        if not candidate:
            return None
        given = candidate.encode(KEY_ENCODING)
        found = None
        for client, key in self._entries:
            if hmac.compare_digest(given, key) and found is None:
                found = client
        return found


def parse_api_keys(raw):
    """Lee ``API_KEYS`` con la forma ``cliente:clave,cliente2:clave2``.

    Recorta espacios y parte cada entrada solo en el primer ``:``, así la clave
    puede contener ``:``. Un texto vacío no tiene clientes.

    :param raw: Valor de la variable ``API_KEYS``
    :type raw: str
    :return: Claves por cliente
    :rtype: ApiKeys
    :raises app.errors.ConfigError: Si alguna entrada está mal formada o un
        cliente se repite; el mensaje dice la posición y el largo, nunca el valor
    """
    text = (raw or "").strip()
    keys_by_client = {}
    if not text:
        return ApiKeys(keys_by_client)
    for position, piece in enumerate(text.split(ENTRY_SEPARATOR), start=1):
        entry = piece.strip()
        client, key = _parse_entry(position, entry)
        if client in keys_by_client:
            raise _entry_error(position, entry, "repite un cliente")
        keys_by_client[client] = key
    return ApiKeys(keys_by_client)


class RateLimiter:
    """Límite de peticiones por cliente en una ventana deslizante de 60 s.

    Solo cuenta las peticiones aceptadas: una rechazada no gasta cupo. Cada
    cliente guarda como máximo ``limit`` marcas de tiempo. Es seguro entre hilos.

    :param limit: Peticiones permitidas por cliente en la ventana
    :type limit: int
    :param clock: Reloj con ``monotonic_ms()``
    :type clock: app.observability.Clock
    """

    def __init__(self, limit, clock):
        self._limit = limit
        self._clock = clock
        self._window_ms = WINDOW_SECONDS * MS_PER_SECOND
        self._accepted = {}
        self._lock = threading.Lock()

    def check(self, client):
        """Registra una petición del cliente si cabe en la ventana.

        :param client: Nombre del cliente ya autenticado
        :type client: str
        :return: ``None`` si se acepta; si no, los segundos que faltan para que
            se libere un lugar, redondeados hacia arriba y como mínimo 1
        :rtype: int or None
        """
        now = self._clock.monotonic_ms()
        with self._lock:
            accepted = self._accepted.setdefault(client, deque())
            while accepted and now - accepted[0] >= self._window_ms:
                accepted.popleft()
            if len(accepted) < self._limit:
                accepted.append(now)
                return None
            wait_ms = accepted[0] + self._window_ms - now
        return max(MIN_RETRY_AFTER_SECONDS, math.ceil(wait_ms / MS_PER_SECOND))
