"""Corre una verificación del producto y termina con su código de salida.

Uso: ``uv run python -m verification <paso>``, con uno de estos pasos:

- ``unit``: las pruebas que escribió qa-unit, con cobertura de 80 % o más.
  Acepta argumentos de pytest, por ejemplo ``unit -k pii``; esa corrida
  parcial queda en ``output/gates/unit-partial.txt``.
- ``contract``: las pruebas de la fábrica contra el producto corriendo.
- ``qa``: la parte de QA.md que revisa un programa (``verification/qa.py``).
- ``e2e``: las pruebas de Playwright que escribió qa-e2e (``verification/e2e.py``).
- ``evaluate``: costo y calidad contra la línea base (``verification/evaluate.py``).
- ``load``: la prueba de carga local (``verification/load.py``).
- ``production <url>``: la prueba de humo contra Render (``verification.production``).

Código 0: pasa. Cualquier otro: falla, y la salida dice por qué. La salida de
cada paso también queda en ``output/gates/<paso>.txt``, como evidencia.
"""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRODUCT = ROOT / "product"
GATES = ROOT / "output" / "gates"
PYTEST = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
STEPS = {
    "unit": (PYTEST + ["tests", "--cov=app", "--cov-fail-under=80"], PRODUCT),
    "contract": (PYTEST + ["verification/contract"], ROOT),
    "qa": ([sys.executable, "-m", "verification.qa"], ROOT),
    "e2e": ([sys.executable, "-m", "verification.e2e"], ROOT),
    "evaluate": ([sys.executable, "-m", "verification.evaluate"], ROOT),
    "load": ([sys.executable, "-m", "verification.load"], ROOT),
    "production": ([sys.executable, "-m", "verification.production"], ROOT),
}


def _echo(chunk: bytes) -> None:
    """Escribe en la consola los bytes del paso, tal como llegaron."""
    sys.stdout.flush()
    sys.stdout.buffer.write(chunk)
    sys.stdout.buffer.flush()


def _run_and_record(command: list[str], folder: Path, gate: Path) -> int:
    """Corre ``command`` mostrando su salida y guardándola en ``gate``.

    :param command: El comando del paso
    :type command: list[str]
    :param folder: Carpeta donde corre
    :type folder: pathlib.Path
    :param gate: Archivo donde queda la salida
    :type gate: pathlib.Path
    :return: Código de salida del comando
    :rtype: int
    """
    gate.parent.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    with open(gate, "wb") as record, subprocess.Popen(
        command, cwd=folder, env=env, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    ) as process:
        for chunk in iter(process.stdout.readline, b""):
            _echo(chunk)
            record.write(chunk)
        code = process.wait()
        verdict = f"[{'OK' if code == 0 else 'FAIL'}] {Path(gate).stem}\n"
        record.write(verdict.encode("utf-8"))
    return code


def run(step: str, extra: list[str] | None = None) -> int:
    """Corre la verificación ``step`` e imprime ``[OK]`` o ``[FAIL]``.

    ``extra`` son argumentos para el paso, por ejemplo la URL de ``production``.
    """
    if step not in STEPS:
        print(f"Uso: python -m verification {{{'|'.join(STEPS)}}}")
        return 2
    command, folder = STEPS[step]
    if not (PRODUCT / "app").is_dir():
        print(f"[FAIL] {step}: todavía no existe product/app/")
        return 1
    # Una corrida parcial (``unit -k pii``) no reemplaza la evidencia de la completa
    partial = bool(extra) and step != "production"
    gate = GATES / f"{step}{'-partial' if partial else ''}.txt"
    code = _run_and_record(command + (extra or []), folder, gate)
    print(f"[{'OK' if code == 0 else 'FAIL'}] {step}")
    return code


if __name__ == "__main__":
    sys.exit(run(sys.argv[1] if len(sys.argv) > 1 else "", sys.argv[2:]))
