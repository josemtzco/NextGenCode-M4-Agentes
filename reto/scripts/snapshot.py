"""Copia el producto a ``hr-assistant/`` para que quede versionado en el PR del reto.

Uso: ``uv run python scripts/snapshot.py``

El producto vive en su propio repositorio (``product/.git``, privado, de donde
publica Render), y ``product/`` está en ``.gitignore``. Esta copia, sin ``.git`` ni
secretos, es la que ve quien revisa el PR. Se corre dos veces: con el producto de
la sesión 4 (línea base) y con el que deja la fábrica, así el diff muestra solo los
cambios del reto.

Antes de tocar el destino revisa todos los archivos: si alguno parece un secreto,
no copia nada y termina con código 1. El valor encontrado nunca se imprime.
"""

import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRODUCT = ROOT / "product"
TARGET = ROOT / "hr-assistant"

# Carpetas y archivos que no se copian: repositorio, entornos, cachés y reportes
SKIP_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache", "htmlcov",
             "test-results", "playwright-report", "node_modules"}
# load-report.json es la salida de load_test.py contra Render: va a evidencia/
SKIP_FILES = {".env", ".coverage", "load-report.json"}

# Formas típicas de un secreto con valor. Las variables vacías de .env.example
# y las referencias ${{ ... }} del CI no coinciden.
SECRET_PATTERNS = (
    re.compile(r"lsv2_[A-Za-z0-9_]{16,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"sk-[A-Za-z0-9_\-]{20,}"),
    re.compile(
        r"(CF_API_TOKEN|CF_AIG_TOKEN|LANGSMITH_API_KEY|SMOKE_API_KEY)"
        r"\s*[=:]\s*['\"]?[A-Za-z0-9_\-]{12,}"
    ),
    re.compile(r"API_KEYS\s*=\s*['\"]?[^\s'\"$]+:[^\s'\"]{8,}"),
)

# Valores de ejemplo que usan la documentación y las pruebas. Un hallazgo cuyo
# texto contiene alguno de estos no cuenta; cualquier otro detiene la copia.
PLACEHOLDERS = ("clave", "example", "ejemplo", "short-key", "secret-value",
                "fake", "dummy", "placeholder", "not-a-secret")


def _is_secret(line: str) -> bool:
    """Indica si la línea tiene algo con forma de secreto que no sea un ejemplo.

    :param line: Línea de un archivo de texto
    :type line: str
    :return: ``True`` si hay al menos un hallazgo real
    :rtype: bool
    """
    for pattern in SECRET_PATTERNS:
        for match in pattern.finditer(line):
            text = match.group(0).lower()
            if not any(word in text for word in PLACEHOLDERS):
                return True
    return False


def files_to_copy(source: Path) -> list[Path]:
    """Los archivos del producto que van en la copia, en orden.

    :param source: Carpeta del producto
    :type source: Path
    :return: Rutas relativas a ``source``
    :rtype: list[Path]
    """
    found = []
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source)
        if any(part in SKIP_DIRS for part in relative.parts):
            continue
        if path.is_file() and path.name not in SKIP_FILES:
            found.append(relative)
    return found


def secret_findings(source: Path, files: list[Path]) -> list[str]:
    """Archivos y líneas que parecen tener un secreto, sin mostrar el valor.

    :param source: Carpeta del producto
    :type source: Path
    :param files: Rutas relativas que se van a copiar
    :type files: list[Path]
    :return: Un texto ``ruta:línea`` por hallazgo
    :rtype: list[str]
    """
    findings = []
    for relative in files:
        try:
            text = (source / relative).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for number, line in enumerate(text.splitlines(), start=1):
            if _is_secret(line):
                findings.append(f"{relative.as_posix()}:{number}")
    return findings


def snapshot(source: Path, target: Path) -> int:
    """Reemplaza ``target`` por una copia limpia de ``source``.

    :param source: Carpeta del producto
    :type source: Path
    :param target: Carpeta versionada de destino
    :type target: Path
    :return: 0 si copió; 1 si falta el producto o hay posibles secretos
    :rtype: int
    """
    if not (source / "app").is_dir():
        print(f"[FAIL] snapshot: no existe {source / 'app'}")
        return 1
    files = files_to_copy(source)
    findings = secret_findings(source, files)
    if findings:
        for finding in findings:
            print(f"  posible secreto en {finding}")
        print("[FAIL] snapshot: no se copió nada")
        return 1
    if target.exists():
        shutil.rmtree(target)
    for relative in files:
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / relative, destination)
    print(f"[OK] snapshot: {len(files)} archivos en {target.name}/")
    return 0


if __name__ == "__main__":
    sys.exit(snapshot(PRODUCT, TARGET))
