"""Reloj, log JSON y métricas en memoria del proceso.

La hora y la latencia salen de un ``Clock`` inyectado, para que las pruebas sean
deterministas. El log escribe una línea JSON por evento; las métricas viven en
memoria y son de este proceso.

``Metrics.snapshot`` es el resumen de la sesión 2 y 3; ``Metrics.report`` le
agrega lo del reto (spec/05-reto.md, punto 4.3): ``p99``, ``by_agent``,
``errors_by_type``, ``cost_per_request_usd``, ``answer_cache`` y
``pii_detections``. Ninguna métrica guarda texto de la petición: solo conteos,
latencias y costos.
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
# Tipos de error de ``errors_by_type``; ``/metrics`` siempre trae todas las llaves.
ERROR_AUTH_FAILED = "auth_failed"
ERROR_FORBIDDEN = "forbidden"
ERROR_RATE_LIMITED = "rate_limited"
ERROR_VALIDATION = "validation"
ERROR_GUARDRAIL_BLOCKED = "guardrail_blocked"
ERROR_MODEL_FALLBACK = "model_fallback"
ERROR_MODEL_UNAVAILABLE = "model_unavailable"
ERROR_INTERNAL = "internal"
ERROR_TYPES = (
    ERROR_AUTH_FAILED,
    ERROR_FORBIDDEN,
    ERROR_RATE_LIMITED,
    ERROR_VALIDATION,
    ERROR_GUARDRAIL_BLOCKED,
    ERROR_MODEL_FALLBACK,
    ERROR_MODEL_UNAVAILABLE,
    ERROR_INTERNAL,
)
# Tipo de error por código HTTP de la respuesta; los demás códigos no cuentan.
ERROR_BY_STATUS = {
    401: ERROR_AUTH_FAILED,
    403: ERROR_FORBIDDEN,
    422: ERROR_VALIDATION,
    429: ERROR_RATE_LIMITED,
    500: ERROR_INTERNAL,
    502: ERROR_MODEL_UNAVAILABLE,
}
EMPTY_CACHE_STATS = {"hits": 0, "misses": 0, "size": 0, "hit_rate": 0.0}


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


class _AgentStats:
    """Corridas, errores, costo y latencias de un agente.

    No tiene candado propio: lo usa ``Metrics`` con el suyo.
    """

    def __init__(self):
        self.runs = 0
        self.errors = 0
        self.cost_usd = 0.0
        self.latencies = deque(maxlen=LATENCY_WINDOW)

    def as_dict(self):
        """Forma de cada agente en ``by_agent``.

        :return: ``runs``, ``errors``, ``cost_usd`` y ``latency_ms`` (p50, p95)
        :rtype: dict
        """
        latencies = sorted(self.latencies)
        return {
            "runs": self.runs,
            "errors": self.errors,
            "cost_usd": self.cost_usd,
            "latency_ms": {
                "p50": nearest_rank(latencies, 50),
                "p95": nearest_rank(latencies, 95),
            },
        }


class Metrics:
    """Contadores de peticiones, latencias, tokens, costo y agentes del proceso.

    Guarda solo las últimas ``LATENCY_WINDOW`` latencias (de las peticiones y de
    cada agente). Es seguro entre hilos: los especialistas en paralelo y las
    peticiones simultáneas comparten un solo candado.
    """

    def __init__(self):
        self._lock = threading.Lock()
        # requests, server_errors, answers (200 de /ask) y tokens.
        self._counts = dict.fromkeys(
            ("requests", "server_errors", "answers", "input", "output"), 0
        )
        self._cost_usd = 0.0
        self._latencies = deque(maxlen=LATENCY_WINDOW)
        self._errors_by_type = dict.fromkeys(ERROR_TYPES, 0)
        self._pii_detections = {}
        self._agents = {}

    def record_request(self, latency_ms, status):
        """Registra una petición terminada.

        :param latency_ms: Latencia de la petición en milisegundos
        :type latency_ms: float
        :param status: Código HTTP de la respuesta; 5xx cuenta como error
        :type status: int
        """
        with self._lock:
            self._counts["requests"] += 1
            if status >= SERVER_ERROR_STATUS:
                self._counts["server_errors"] += 1
            self._latencies.append(latency_ms)

    def add_tokens(self, input_tokens, output_tokens):
        """Suma los tokens de una corrida del agente.

        :param input_tokens: Tokens de entrada
        :type input_tokens: int
        :param output_tokens: Tokens de salida
        :type output_tokens: int
        """
        with self._lock:
            self._counts["input"] += input_tokens
            self._counts["output"] += output_tokens

    def add_cost(self, cost_usd):
        """Suma el costo de una respuesta.

        :param cost_usd: Costo de la respuesta en USD
        :type cost_usd: float
        """
        with self._lock:
            self._cost_usd += cost_usd

    def count_answer(self):
        """Cuenta una respuesta ``200`` de ``POST /ask`` (también de la caché).

        Es el divisor de ``cost_per_request_usd``.
        """
        with self._lock:
            self._counts["answers"] += 1

    def record_error(self, error_type):
        """Cuenta un error de ``errors_by_type``.

        :param error_type: Uno de ``ERROR_TYPES``
        :type error_type: str
        :raises ValueError: Si el tipo no está en ``ERROR_TYPES``
        """
        if error_type not in ERROR_TYPES:
            raise ValueError(f"tipo de error desconocido: {error_type}")
        with self._lock:
            self._errors_by_type[error_type] += 1

    def add_pii(self, counts):
        """Suma las detecciones de PII por tipo (nunca los valores).

        :param counts: Cuántos valores de cada tipo, por ejemplo ``{"email": 1}``
        :type counts: dict
        """
        with self._lock:
            for kind, amount in counts.items():
                self._pii_detections[kind] = (
                    self._pii_detections.get(kind, 0) + amount
                )

    def record_agent(self, agent, latency_ms, cost_usd, failed=False):
        """Registra la corrida de un agente.

        :param agent: Nombre del agente (``supervisor``, ``employee_agent``, ...)
        :type agent: str
        :param latency_ms: Latencia de la corrida en milisegundos
        :type latency_ms: float
        :param cost_usd: Costo de la corrida en USD
        :type cost_usd: float
        :param failed: ``True`` si la corrida no dio una respuesta válida
        :type failed: bool
        """
        with self._lock:
            stats = self._agents.setdefault(agent, _AgentStats())
            stats.runs += 1
            stats.errors += int(failed)
            stats.cost_usd += cost_usd
            stats.latencies.append(latency_ms)

    def report(self, pid, slo_p95_ms, cache_stats=None):
        """Devuelve el cuerpo de ``GET /metrics``: ``snapshot`` más lo del reto.

        :param pid: Id del proceso que reporta
        :type pid: int
        :param slo_p95_ms: Meta de latencia p95 en milisegundos
        :type slo_p95_ms: int
        :param cache_stats: ``stats()`` de la caché de respuestas; ``None`` da
            ceros
        :type cache_stats: dict or None
        :return: Métricas del proceso con ``p99``, ``by_agent``,
            ``errors_by_type``, ``cost_per_request_usd``, ``answer_cache`` y
            ``pii_detections``
        :rtype: dict
        """
        body = self.snapshot(pid, slo_p95_ms)
        with self._lock:
            latencies = sorted(self._latencies)
            answers = self._counts["answers"]
            by_agent = {
                agent: stats.as_dict() for agent, stats in self._agents.items()
            }
            errors_by_type = dict(self._errors_by_type)
            pii_detections = dict(self._pii_detections)
        body["latency_ms"]["p99"] = nearest_rank(latencies, 99)
        body["by_agent"] = by_agent
        body["errors_by_type"] = errors_by_type
        body["cost_per_request_usd"] = body["cost_usd"] / answers if answers else 0.0
        body["answer_cache"] = dict(cache_stats or EMPTY_CACHE_STATS)
        body["pii_detections"] = pii_detections
        return body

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
            requests = self._counts["requests"]
            errors = self._counts["server_errors"]
            latencies = sorted(self._latencies)
            tokens = {"input": self._counts["input"], "output": self._counts["output"]}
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
