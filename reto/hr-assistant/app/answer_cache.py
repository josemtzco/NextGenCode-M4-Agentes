"""Caché de respuestas en el proceso: LRU con TTL y reloj inyectado.

Palanca de costo del reto (spec/05-reto.md, punto 3.3). Un acierto devuelve la
respuesta guardada sin llamar a ningún modelo. La llave es la pregunta
normalizada: sin espacios a los lados, con los espacios repetidos colapsados y
sin distinguir mayúsculas.

Solo entran preguntas sin historial y sin datos personales en la entrada, cuya
revisión pasó. La detección de PII es de ``app.pii`` (dueño: ``security``), que
la conecta con el parámetro ``input_had_pii`` de :func:`is_eligible`. Mientras
tanto, y también después como segunda barrera, :func:`may_hold_personal_data`
descarta de la caché cualquier pregunta con ``@`` o con una serie larga de
dígitos. No redacta ni audita nada: solo evita guardar.
"""

import re
import threading
from collections import OrderedDict

MS_PER_SECOND = 1000.0
# Un correo o 10 dígitos o más, aunque vayan separados por espacios, guiones,
# puntos, paréntesis o ``+`` (teléfono, NSS, tarjeta, CLABE). Un id
# ``EMP-0004`` tiene 4 dígitos y nunca cuenta.
_PERSONAL_DATA_HINT = re.compile(r"@|\d(?:[\s().+-]*\d){9,}")


def normalize_question(question):
    """Arma la llave de la caché a partir de la pregunta.

    :param question: Pregunta de la persona
    :type question: str
    :return: Pregunta sin espacios a los lados, con los espacios colapsados y en
        minúsculas (``casefold``)
    :rtype: str
    """
    return " ".join(question.split()).casefold()


def may_hold_personal_data(text):
    """Barrera conservadora de la caché: dice si el texto podría tener PII.

    No es la detección de PII del producto (``app.pii``); solo evita que la caché
    guarde preguntas con un correo o con números largos.

    :param text: Pregunta de la persona
    :type text: str
    :return: ``True`` si tiene ``@`` o 10 dígitos o más seguidos o separados
    :rtype: bool
    """
    return _PERSONAL_DATA_HINT.search(text) is not None


def is_eligible(question, history, input_had_pii=False):
    """Dice si una pregunta puede leerse de la caché o guardarse en ella.

    :param question: Pregunta ya limpia (y, si aplica, redactada)
    :type question: str
    :param history: Historial que mandó el cliente
    :type history: collections.abc.Sized
    :param input_had_pii: ``True`` si la detección de PII de entrada encontró
        algo en la pregunta o el historial (gancho para ``security``)
    :type input_had_pii: bool
    :return: ``True`` solo sin historial, sin PII de entrada y sin indicios de
        datos personales
    :rtype: bool
    """
    return not history and not input_had_pii and not may_hold_personal_data(
        question
    )


class AnswerCache:
    """LRU con TTL, segura entre hilos.

    Con ``ttl_seconds`` o ``size`` en 0 la caché está apagada: ``get`` devuelve
    ``None`` sin contar un fallo y ``put`` no guarda nada.

    :param ttl_seconds: Segundos que vale cada entrada (``ANSWER_CACHE_TTL_SECONDS``)
    :type ttl_seconds: int
    :param size: Entradas máximas (``ANSWER_CACHE_SIZE``)
    :type size: int
    :param clock: Reloj con ``monotonic_ms()``
    :type clock: app.observability.Clock
    """

    def __init__(self, ttl_seconds, size, clock):
        self._ttl_ms = ttl_seconds * MS_PER_SECOND
        self._size = size
        self._clock = clock
        self._entries = OrderedDict()
        self._lock = threading.Lock()
        self._hits = 0
        self._misses = 0

    @property
    def enabled(self):
        """Indica si la caché guarda respuestas.

        :return: ``True`` si el TTL y el tamaño son mayores que 0
        :rtype: bool
        """
        return self._ttl_ms > 0 and self._size > 0

    def get(self, question):
        """Busca la respuesta guardada de una pregunta.

        Un acierto la marca como la más reciente. Una entrada vencida se borra y
        cuenta como fallo.

        :param question: Pregunta de la persona (sin normalizar)
        :type question: str
        :return: El valor guardado o ``None`` si no está, venció o la caché está
            apagada
        :rtype: object or None
        """
        if not self.enabled:
            return None
        key = normalize_question(question)
        now = self._clock.monotonic_ms()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None or now - entry[0] >= self._ttl_ms:
                self._entries.pop(key, None)
                self._misses += 1
                return None
            self._entries.move_to_end(key)
            self._hits += 1
            return entry[1]

    def put(self, question, value):
        """Guarda la respuesta de una pregunta; si no cabe, sale la menos usada.

        :param question: Pregunta de la persona (sin normalizar)
        :type question: str
        :param value: Respuesta que se repite en los aciertos
        :type value: object
        """
        if not self.enabled:
            return
        key = normalize_question(question)
        now = self._clock.monotonic_ms()
        with self._lock:
            self._entries[key] = (now, value)
            self._entries.move_to_end(key)
            while len(self._entries) > self._size:
                self._entries.popitem(last=False)

    def stats(self):
        """Conteos para ``GET /metrics``.

        :return: ``hits``, ``misses``, ``size`` (entradas guardadas) y
            ``hit_rate`` (0 si no hubo búsquedas)
        :rtype: dict
        """
        with self._lock:
            lookups = self._hits + self._misses
            return {
                "hits": self._hits,
                "misses": self._misses,
                "size": len(self._entries),
                "hit_rate": self._hits / lookups if lookups else 0.0,
            }
