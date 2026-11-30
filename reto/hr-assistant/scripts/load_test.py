"""Prueba de carga contra el producto (spec/05-reto.md, punto 5.2).

Uso: ``LOAD_API_KEY=<clave> python scripts/load_test.py <url>``
``[--requests 50] [--concurrency 5] [--out load-report.json]``

Manda ``--requests`` preguntas a ``POST /ask``, como máximo ``--concurrency`` a la
vez, con ``httpx`` y ``asyncio``. Escribe un reporte JSON y termina con 0 solo si
no hubo respuestas 5xx ni errores de red. Un 429 no es una falla: es el límite
de peticiones protegiendo al servicio.

La clave se lee solo de la variable ``LOAD_API_KEY``: nunca de un argumento,
porque quedaría en el historial de la terminal. Nunca se imprime ni se escribe
en el reporte.
"""

import argparse
import asyncio
import json
import math
import os
import sys
import time
from pathlib import Path

import httpx

KEY_VARIABLE = "LOAD_API_KEY"
QUESTIONS = [
    "¿Quién es EMP-0004?",
    "¿Quiénes trabajan en Finanzas?",
    "¿EMP-0004 trabaja en Tecnología?",
    "¿Qué puesto tiene EMP-0005?",
]
# Render despierta un servicio dormido en hasta un minuto
TIMEOUT_SECONDS = 90
USAGE_ERROR = 2


def percentile(values: list[float], rank: float) -> float:
    """Percentil por rango más cercano; 0 si no hay valores.

    :param values: Valores sin ordenar
    :type values: list[float]
    :param rank: Percentil entre 0 y 100
    :type rank: float
    :return: El valor del percentil pedido
    :rtype: float
    """
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[max(1, math.ceil(rank / 100 * len(ordered))) - 1]


def summarize(results: list[tuple[int | None, float]], seconds: float) -> dict:
    """Resume la ráfaga: códigos, errores, 429 y latencias.

    :param results: Pares ``(código HTTP o None si falló la red, milisegundos)``
    :type results: list[tuple[int | None, float]]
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
        "status_counts": dict(sorted(counts.items())),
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


async def burst(
    client: httpx.AsyncClient, total: int, concurrency: int
) -> list[tuple[int | None, float]]:
    """Manda ``total`` preguntas, como máximo ``concurrency`` a la vez.

    :param client: Cliente con la URL base y la clave
    :type client: httpx.AsyncClient
    :param total: Peticiones que se mandan
    :type total: int
    :param concurrency: Peticiones en vuelo al mismo tiempo
    :type concurrency: int
    :return: Pares ``(código HTTP o None si falló la red, milisegundos)``
    :rtype: list[tuple[int | None, float]]
    """
    gate = asyncio.Semaphore(concurrency)

    async def one(index: int) -> tuple[int | None, float]:
        async with gate:
            question = QUESTIONS[index % len(QUESTIONS)]
            start = time.perf_counter()
            try:
                response = await client.post("/ask", json={"question": question})
                status: int | None = response.status_code
            except httpx.TransportError:
                status = None
            return status, (time.perf_counter() - start) * 1000

    return list(await asyncio.gather(*(one(index) for index in range(total))))


async def run(url: str, key: str, total: int, concurrency: int) -> dict:
    """Corre la ráfaga contra ``url`` y devuelve su resumen.

    :param url: URL base del servicio, sin barra final
    :type url: str
    :param key: Clave de un cliente con el scope ``ask``
    :type key: str
    :param total: Peticiones que se mandan
    :type total: int
    :param concurrency: Peticiones en vuelo al mismo tiempo
    :type concurrency: int
    :return: Resumen de la ráfaga
    :rtype: dict
    """
    limits = httpx.Limits(max_connections=concurrency)
    async with httpx.AsyncClient(
        base_url=url,
        timeout=TIMEOUT_SECONDS,
        limits=limits,
        headers={"X-API-Key": key},
    ) as client:
        start = time.perf_counter()
        results = await burst(client, total, concurrency)
        return summarize(results, time.perf_counter() - start)


def positive(text: str) -> int:
    """Convierte un argumento en un entero mayor que 0.

    :param text: Texto del argumento
    :type text: str
    :return: El entero
    :rtype: int
    :raises argparse.ArgumentTypeError: Si no es un entero mayor que 0
    """
    try:
        value = int(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError("debe ser un entero") from error
    if value < 1:
        raise argparse.ArgumentTypeError("debe ser mayor que 0")
    return value


def parse_args(args: list[str]) -> argparse.Namespace:
    """Lee los argumentos de la línea de comandos.

    :param args: Argumentos, sin el nombre del script
    :type args: list[str]
    :return: ``url``, ``requests``, ``concurrency`` y ``out``
    :rtype: argparse.Namespace
    """
    parser = argparse.ArgumentParser(
        description=f"Prueba de carga. La clave se lee de {KEY_VARIABLE}."
    )
    parser.add_argument("url", help="URL base del servicio, por ejemplo http://...")
    parser.add_argument("--requests", type=positive, default=50)
    parser.add_argument("--concurrency", type=positive, default=5)
    parser.add_argument("--out", type=Path, default=Path("load-report.json"))
    return parser.parse_args(args)


def print_summary(report: dict) -> None:
    """Imprime el resumen del reporte, sin la clave.

    :param report: Reporte de la prueba de carga
    :type report: dict
    """
    latency = report["latency_ms"]
    print(
        f"requests={report['requests']} concurrency={report['concurrency']} "
        f"ok={report['ok']} 429={report['rate_limited']} "
        f"5xx={report['server_errors']} red={report['transport_errors']}"
    )
    print(
        f"latencia p50={latency['p50']} p95={latency['p95']} max={latency['max']} ms"
        f" | {report['duration_s']} s | {report['rps']} peticiones/s"
    )
    print(f"códigos: {report['status_counts']}")


def main(args: list[str]) -> int:
    """Corre la prueba de carga, escribe el reporte y decide.

    :param args: Argumentos de la línea de comandos, sin el nombre del script
    :type args: list[str]
    :return: 0 si no hubo 5xx ni errores de red, 1 si los hubo, 2 si el uso es
        incorrecto
    :rtype: int
    """
    options = parse_args(args)
    key = os.environ.get(KEY_VARIABLE, "")
    url = options.url.rstrip("/")
    if not key or not url.startswith(("http://", "https://")):
        print(f"Uso: {KEY_VARIABLE}=<clave> python scripts/load_test.py <url>")
        return USAGE_ERROR
    summary = asyncio.run(run(url, key, options.requests, options.concurrency))
    report = {
        "url": url,
        "requests": options.requests,
        "concurrency": options.concurrency,
        **summary,
    }
    options.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print_summary(report)
    passed = not report["server_errors"] and not report["transport_errors"]
    status = "OK" if passed else "FAIL"
    print(f"[{status}] sin 5xx ni errores de red; reporte en {options.out}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
