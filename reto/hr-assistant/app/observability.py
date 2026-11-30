"""Reloj, log JSON y métricas en memoria del proceso.

La hora y la latencia salen de un ``Clock`` inyectado, para que las pruebas sean
deterministas. El log escribe una línea JSON por evento; las métricas viven en
memoria y son de este proceso.
"""

import json
import math
import threading
import time
from collections import deque
from datetime import datetime, timezone
from typing import Protocol

LATENCY_WINDOW = 1000
SERVER_ERROR_STATUS = 500


class Clock(Protocol):
    """Interfaz del reloj que usan el log y las métricas."""

    def now_iso(self):
        """Devuelve la hora actual en ISO 8601 UTC.

        :return: Hora en formato ISO 8601 con zona UTC
        :rtype: str
        """

    def monotonic_ms(self):
        """Devuelve un contador en milisegundos que nunca retrocede.

        :return: Milisegundos desde un origen arbitrario
        :rtype: float
        """


class SystemClock:
    """Reloj real basado en ``time.time()`` y ``time.perf_counter()``."""

    def now_iso(self):
        """Devuelve la hora actual en ISO 8601 UTC.

        :return: Hora en formato ISO 8601 con zona UTC
        :rtype: str
        """
        return datetime.fromtimestamp(time.time(), tz=timezone.utc).isoformat()

    def monotonic_ms(self):
        """Devuelve un contador monótono en milisegundos.

        :return: Milisegundos desde un origen arbitrario
        :rtype: float
        """
        return time.perf_counter() * 1000.0


class JsonLogger:
    """Escribe una línea JSON por evento con los campos comunes.

    :param stream: Flujo de texto donde se escribe (por ejemplo ``sys.stdout``)
    :type stream: typing.TextIO
    :param clock: Reloj que da la hora de cada evento
    :type clock: Clock
    :param service: Valor del campo ``service``
    :type service: str
    """

    def __init__(self, stream, clock, service):
        self._stream = stream
        self._clock = clock
        self._service = service
        self._lock = threading.Lock()

    def emit(self, event, request_id, **fields):
        """Escribe un evento en una sola línea JSON.

        :param event: Nombre del evento (``request``, ``agent_run``, ...)
        :type event: str
        :param request_id: Id de la petición a la que pertenece el evento
        :type request_id: str
        :param fields: Campos propios del evento
        :type fields: object
        """
        record = {
            "ts": self._clock.now_iso(),
            "service": self._service,
            "event": event,
            "request_id": request_id,
        }
        record.update(fields)
        line = json.dumps(record, ensure_ascii=False)
        with self._lock:
            self._stream.write(line + "\n")
            self._stream.flush()


def nearest_rank(sorted_values, percentile):
    """Calcula un percentil por rango más cercano.

    :param sorted_values: Valores ordenados de menor a mayor
    :type sorted_values: list
    :param percentile: Percentil entre 0 y 100
    :type percentile: float
    :return: El valor del percentil, o 0 si no hay valores
    :rtype: float
    """
    if not sorted_values:
        return 0
    rank = max(1, math.ceil(percentile / 100 * len(sorted_values)))
    return sorted_values[rank - 1]


class Metrics:
    """Contadores de peticiones, latencias, tokens y costo de este proceso.

    Guarda solo las últimas ``LATENCY_WINDOW`` latencias. Es seguro entre hilos.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._requests = 0
        self._errors = 0
        self._latencies = deque(maxlen=LATENCY_WINDOW)
        self._input_tokens = 0
        self._output_tokens = 0
        self._cost_usd = 0.0

    def record_request(self, latency_ms, status):
        """Registra una petición terminada.

        :param latency_ms: Latencia de la petición en milisegundos
        :type latency_ms: float
        :param status: Código HTTP de la respuesta; 5xx cuenta como error
        :type status: int
        """
        with self._lock:
            self._requests += 1
            if status >= SERVER_ERROR_STATUS:
                self._errors += 1
            self._latencies.append(latency_ms)

    def add_tokens(self, input_tokens, output_tokens):
        """Suma los tokens de una corrida del agente.

        :param input_tokens: Tokens de entrada
        :type input_tokens: int
        :param output_tokens: Tokens de salida
        :type output_tokens: int
        """
        with self._lock:
            self._input_tokens += input_tokens
            self._output_tokens += output_tokens

    def add_cost(self, cost_usd):
        """Suma el costo de una respuesta.

        :param cost_usd: Costo de la respuesta en USD
        :type cost_usd: float
        """
        with self._lock:
            self._cost_usd += cost_usd

    def snapshot(self, pid, slo_p95_ms):
        """Devuelve las métricas actuales del proceso.

        :param pid: Id del proceso que reporta
        :type pid: int
        :param slo_p95_ms: Meta de latencia p95 en milisegundos
        :type slo_p95_ms: int
        :return: Peticiones, tasa de error, p50/p95, tokens, costo acumulado en
            USD y estado del SLO
        :rtype: dict
        """
        with self._lock:
            requests = self._requests
            errors = self._errors
            latencies = sorted(self._latencies)
            tokens = {"input": self._input_tokens, "output": self._output_tokens}
            cost_usd = self._cost_usd
        p95 = nearest_rank(latencies, 95)
        return {
            "pid": pid,
            "requests": requests,
            "error_rate": errors / requests if requests else 0.0,
            "latency_ms": {"p50": nearest_rank(latencies, 50), "p95": p95},
            "tokens": tokens,
            "cost_usd": cost_usd,
            "slo": {"p95_ms_target": slo_p95_ms, "met": p95 < slo_p95_ms},
        }
