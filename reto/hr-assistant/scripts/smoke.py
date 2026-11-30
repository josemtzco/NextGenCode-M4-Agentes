"""Prueba de humo contra el producto publicado (spec/04-production.md, punto 8).

Uso: ``SMOKE_API_KEY=<clave> python scripts/smoke.py https://<servicio>.onrender.com``

La clave se lee solo de la variable ``SMOKE_API_KEY``: nunca de un argumento,
porque quedaría en el historial de la terminal. Nunca se imprime.
"""

import os
import sys

import httpx

KEY_VARIABLE = "SMOKE_API_KEY"
QUESTION = {"question": "¿Quién es EMP-0004?"}
# Render despierta un servicio dormido en hasta un minuto
TIMEOUT_SECONDS = 90


def check(name: str, expected: int, response: httpx.Response) -> bool:
    """Imprime ``[OK]`` o ``[FAIL]`` para una comprobación.

    :param name: Qué se comprueba
    :type name: str
    :param expected: Código HTTP esperado
    :type expected: int
    :param response: Respuesta recibida
    :type response: httpx.Response
    :return: ``True`` si el código es el esperado
    :rtype: bool
    """
    passed = response.status_code == expected
    status = "OK" if passed else "FAIL"
    print(f"[{status}] {name} -> {response.status_code} (esperado {expected})")
    return passed


def smoke(url: str, key: str, client: httpx.Client) -> bool:
    """Comprueba ``/health``, ``/ask`` sin clave y ``/ask`` con clave.

    :param url: URL base del servicio, sin barra final
    :type url: str
    :param key: Clave de un cliente válido
    :type key: str
    :param client: Cliente HTTP
    :type client: httpx.Client
    :return: ``True`` si las tres comprobaciones pasan
    :rtype: bool
    """
    results = [
        check("GET /health", 200, client.get(f"{url}/health")),
        check("POST /ask sin clave", 401, client.post(f"{url}/ask", json=QUESTION)),
        check(
            "POST /ask con clave",
            200,
            client.post(f"{url}/ask", json=QUESTION, headers={"X-API-Key": key}),
        ),
    ]
    return all(results)


def main(args: list[str]) -> int:
    """Corre la prueba de humo.

    :param args: Argumentos de la línea de comandos, sin el nombre del script
    :type args: list[str]
    :return: 0 si todo pasa, 1 si algo falla, 2 si el uso es incorrecto
    :rtype: int
    """
    key = os.environ.get(KEY_VARIABLE, "")
    if len(args) != 1 or not key:
        print(f"Uso: {KEY_VARIABLE}=<clave> python scripts/smoke.py <url>")
        return 2
    try:
        with httpx.Client(timeout=TIMEOUT_SECONDS) as client:
            passed = smoke(args[0].rstrip("/"), key, client)
    except httpx.HTTPError as error:
        # Solo el tipo de error: el mensaje podría incluir encabezados
        print(f"[FAIL] no se pudo conectar ({type(error).__name__})")
        return 1
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
