"""Arranca el producto con el modelo simulado para probarlo por HTTP.

Las verificaciones no importan el código del producto: le hablan como un
cliente, así que valen sin importar cómo lo haya escrito el agente.
"""

import os
import subprocess
import sys
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path

import httpx

PRODUCT = Path(__file__).resolve().parent.parent / "product"
# Claves de prueba de la fábrica: no son secretos, solo existen en estas corridas
FACTORY_KEY = "factory-key-0123456789"
METRICS_KEY = "factory-metrics-0123456789"
DEFAULTS = {
    "MODEL_PROVIDER": "fake",
    # factory solo pregunta (sin scope vale ask); monitor solo lee /metrics
    "API_KEYS": f"factory:{FACTORY_KEY},monitor:{METRICS_KEY}:metrics",
    "RATE_LIMIT_PER_MINUTE": "1000",
}


@contextmanager
def running_product(port: int, log_file: Path | None = None, **env: str):
    """Corre ``uvicorn app.main:app`` en ``port`` mientras dure el bloque.

    El cliente que entrega ya manda la clave de la fábrica en ``X-API-Key``.

    :param port: Puerto local
    :type port: int
    :param log_file: Si se da, la salida estándar del producto (su log JSON) se
        escribe ahí en UTF-8, para que las pruebas la lean
    :type log_file: pathlib.Path or None
    :param env: Variables de entorno que se suman a ``DEFAULTS``
    :type env: str
    """
    settings = {**os.environ, **DEFAULTS, **env}
    command = [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)]
    with ExitStack() as stack:
        output = None
        if log_file is not None:
            settings["PYTHONIOENCODING"] = "utf-8"
            output = stack.enter_context(open(log_file, "w", encoding="utf-8"))
        server = subprocess.Popen(command, cwd=PRODUCT, env=settings, stdout=output)
        url = f"http://127.0.0.1:{port}"
        try:
            for _ in range(40):
                try:
                    httpx.get(f"{url}/health", timeout=1)
                    break
                except httpx.TransportError:
                    time.sleep(0.25)
            yield httpx.Client(
                base_url=url, timeout=10, headers={"X-API-Key": FACTORY_KEY}
            )
        finally:
            server.terminate()
            server.wait(timeout=10)


def get_metrics(client: httpx.Client) -> httpx.Response:
    """Pide ``GET /metrics`` con la clave que tiene el scope ``metrics``.

    El producto de la sesión 4 no conoce los scopes: toma todo lo que sigue al
    primer ``:`` como clave. Si responde 401, se repite con ese valor, para que los
    contratos 01 a 04 valgan antes y después del reto. Un producto con scopes que
    rechace la clave correcta también rechaza la segunda, así que no oculta fallas.

    :param client: Cliente del producto corriendo
    :type client: httpx.Client
    :return: La respuesta de ``/metrics``
    :rtype: httpx.Response
    """
    response = client.get("/metrics", headers={"X-API-Key": METRICS_KEY})
    if response.status_code == 401:
        legacy_key = f"{METRICS_KEY}:metrics"
        response = client.get("/metrics", headers={"X-API-Key": legacy_key})
    return response
