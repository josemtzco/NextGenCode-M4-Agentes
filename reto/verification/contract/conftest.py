"""El producto corriendo, para las pruebas de contrato."""

import json
from pathlib import Path
from typing import NamedTuple

import httpx
import pytest

from verification.server import running_product


class AuditedProduct(NamedTuple):
    """El producto corriendo y el archivo donde escribe su log JSON."""

    client: httpx.Client
    log_file: Path

    def text(self) -> str:
        """Todo lo que el producto escribió hasta ahora en su log."""
        return self.log_file.read_text(encoding="utf-8")

    def events(self) -> list[dict]:
        """Las líneas del log que son objetos JSON."""
        found = []
        for line in self.text().splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict):
                found.append(event)
        return found

    def audits(self, action: str) -> list[dict]:
        """Los eventos ``audit`` con esa ``action``."""
        return [
            e for e in self.events()
            if e.get("event") == "audit" and e.get("action") == action
        ]


@pytest.fixture(scope="session")
def api():
    """El producto con su configuración por omisión."""
    with running_product(8765) as client:
        yield client


@pytest.fixture(scope="session")
def api_one_step():
    """El producto con el bucle limitado a una sola vuelta."""
    with running_product(8766, AGENT_MAX_STEPS="1") as client:
        yield client


@pytest.fixture(scope="session")
def api_limited():
    """El producto con un límite de dos peticiones por minuto."""
    with running_product(8770, RATE_LIMIT_PER_MINUTE="2") as client:
        yield client


@pytest.fixture(scope="session")
def audited(tmp_path_factory):
    """El producto por omisión, con su log JSON en un archivo que se puede leer."""
    log_file = tmp_path_factory.mktemp("audited") / "product.log"
    with running_product(8771, log_file=log_file) as client:
        yield AuditedProduct(client, log_file)


@pytest.fixture(scope="session")
def api_blocking():
    """El producto que rechaza PII e inyecciones en lugar de redactarlas."""
    with running_product(8772, PII_MODE="block", INJECTION_MODE="block") as client:
        yield client


@pytest.fixture(scope="session")
def api_slow():
    """El producto con 300 ms por llamada al modelo simulado."""
    with running_product(8773, FAKE_LATENCY_MS="300") as client:
        yield client
