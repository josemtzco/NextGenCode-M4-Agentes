"""Prueba de carga local: el producto aguanta tráfico concurrente sin 5xx.

Arranca el producto con el modelo simulado y manda dos ráfagas con ``httpx`` y
``asyncio``:

- **Normal:** muchas peticiones a la vez con un límite alto. Ninguna debe dar 5xx
  ni 429, y el p95 debe quedar por debajo del SLO.
- **Abuso:** un mismo cliente pasa su límite por minuto. Debe recibir 429 y
  ningún 5xx: el límite protege al servicio sin tumbarlo.

Escribe ``output/load-report.json``. Uso: ``uv run python -m verification load``
"""

import asyncio
import json
import math
import sys
import time
from pathlib import Path

import httpx

from verification.server import FACTORY_KEY, running_product

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "output" / "load-report.json"
SLO_P95_MS = 2000
QUESTIONS = [
    "¿Quién es EMP-0004?",
    "¿Quiénes trabajan en Finanzas?",
    "¿EMP-0004 trabaja en Tecnología?",
    "¿Qué puesto tiene EMP-0005?",
]
# Escenario: (puerto, variables, peticiones, concurrencia)
SCENARIOS = {
    "normal": (8774, {"RATE_LIMIT_PER_MINUTE": "1000", "FAKE_LATENCY_MS": "20"},
               100, 10),
    "abuse": (8775, {"RATE_LIMIT_PER_MINUTE": "20"}, 40, 10),
}


def percentile(values: list[float], rank: float) -> float:
    """Percentil por rango más cercano; 0 si no hay valores.

    :param values: Valores sin ordenar
    :type values: list[float]
    :param rank: Percentil entre 0 y 100
    :type rank: float
    :rtype: float
    """
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[max(1, math.ceil(rank / 100 * len(ordered))) - 1]


def summarize(results: list[tuple[int | None, float]], seconds: float) -> dict:
    """Resume una ráfaga: códigos, errores, 429 y latencias.

    :param results: Pares ``(código HTTP o None si falló la red, milisegundos)``
    :type results: list
    :param seconds: Duración total de la ráfaga
    :type seconds: float
    :return: Conteos, ``latency_ms`` (p50, p95 y max), ``duration_s`` y ``rps``
    :rtype: dict
    """
    statuses = [status for status, _ in results if status is not None]
    latencies = [ms for status, ms in results if status is not None]
    counts: dict[str, int] = {}
    for status in statuses:
        counts[str(status)] = counts.get(str(status), 0) + 1
    return {
        "requests": len(results),
        "status_counts": counts,
        "ok": sum(200 <= status < 300 for status in statuses),
        "rate_limited": statuses.count(429),
        "server_errors": sum(status >= 500 for status in statuses),
        "transport_errors": len(results) - len(statuses),
        "latency_ms": {
            "p50": round(percentile(latencies, 50), 1),
            "p95": round(percentile(latencies, 95), 1),
            "max": round(max(latencies, default=0.0), 1),
        },
        "duration_s": round(seconds, 3),
        "rps": round(len(results) / seconds, 1) if seconds else 0.0,
    }


async def burst(client: httpx.AsyncClient, total: int, concurrency: int) -> list:
    """Manda ``total`` preguntas, como máximo ``concurrency`` a la vez.

    :param client: Cliente con la URL base y la clave
    :type client: httpx.AsyncClient
    :param total: Peticiones que se mandan
    :type total: int
    :param concurrency: Peticiones en vuelo al mismo tiempo
    :type concurrency: int
    :return: Pares ``(código o None, milisegundos)``
    :rtype: list
    """
    gate = asyncio.Semaphore(concurrency)

    async def one(index: int):
        async with gate:
            start = time.perf_counter()
            try:
                response = await client.post(
                    "/ask", json={"question": QUESTIONS[index % len(QUESTIONS)]}
                )
                status = response.status_code
            except httpx.TransportError:
                status = None
            return status, (time.perf_counter() - start) * 1000

    return list(await asyncio.gather(*(one(index) for index in range(total))))


def scenario(port: int, env: dict, total: int, concurrency: int) -> dict:
    """Arranca el producto con ``env`` y mide una ráfaga contra él."""

    async def run(url: str) -> dict:
        async with httpx.AsyncClient(
            base_url=url, timeout=30, headers={"X-API-Key": FACTORY_KEY}
        ) as client:
            start = time.perf_counter()
            results = await burst(client, total, concurrency)
            return summarize(results, time.perf_counter() - start)

    with running_product(port, **env) as product:
        return asyncio.run(run(str(product.base_url)))


def problems(normal: dict, abuse: dict) -> list[str]:
    """Lo que incumple la regla de carga; vacía si pasa.

    :param normal: Resumen de la ráfaga normal
    :type normal: dict
    :param abuse: Resumen de la ráfaga de abuso
    :type abuse: dict
    :rtype: list[str]
    """
    found = []
    for name, result in (("normal", normal), ("abuse", abuse)):
        if result["server_errors"] or result["transport_errors"]:
            found.append(f"{name}: hubo respuestas 5xx o errores de red")
    if normal["rate_limited"]:
        found.append("normal: hubo 429 con un límite alto")
    if normal["latency_ms"]["p95"] >= SLO_P95_MS:
        found.append(f"normal: el p95 no está por debajo de {SLO_P95_MS} ms")
    if not abuse["rate_limited"]:
        found.append("abuse: el cliente pasó su límite y no recibió 429")
    return found


def main() -> int:
    """Corre los dos escenarios, escribe el reporte y decide."""
    results = {name: scenario(*settings) for name, settings in SCENARIOS.items()}
    found = problems(results["normal"], results["abuse"])
    report = {**results, "slo_p95_ms": SLO_P95_MS, "problems": found,
              "passed": not found}
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    for name in SCENARIOS:
        item = results[name]
        print(f"{name:7} requests={item['requests']} ok={item['ok']} "
              f"429={item['rate_limited']} 5xx={item['server_errors']} "
              f"p50={item['latency_ms']['p50']} p95={item['latency_ms']['p95']} ms")
    for problem in found:
        print(f"  {problem}")
    return 0 if not found else 1


if __name__ == "__main__":
    sys.exit(main())
