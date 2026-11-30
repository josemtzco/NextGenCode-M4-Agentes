# Verificación — Fase 1
**Veredicto:** APROBADA

Los cinco criterios se cumplen, cada uno con evidencia que obtuve yo. El log de la fase es veraz. Queda un fallo en `tests/test_qa.py`, pero viene de `sesion04/` y el log ya lo declara como pendiente.

## Criterios de aceptación
| Criterio | Estado | Evidencia |
|----------|--------|-----------|
| `git branch --show-current` da `reto-4` y contiene `origin/main` | ✅ | `git branch --show-current` → `reto-4`. `git merge-base --is-ancestor origin/main HEAD` → `contains origin/main`, con `origin/main` = `b9395ce5…` (después de `git fetch`). |
| `cd reto && uv run python -m verification unit` da `[OK] unit` | ✅ | `160 passed in 1.98s`, `Total coverage: 97.79%`, `[OK] unit` |
| `uv run python -m pytest tests/test_snapshot.py` pasa | ✅ | `7 passed in 0.15s` |
| `scripts/snapshot.py` da `[OK]` y en `reto/hr-assistant/` no hay `.env` ni `.git` | ✅ | Corrí el mismo `snapshot.snapshot(PRODUCT, <tmp>/hr-assistant)` contra una carpeta temporal para no reescribir la copia versionada. Salida: `[OK] snapshot: 62 archivos en hr-assistant/` (exit 0). `diff -r <tmp>/hr-assistant reto/hr-assistant` → idénticos. `ls -A reto/hr-assistant` no muestra `.env`, `.git` ni `.coverage`, solo `.env.example`, que tiene todos los secretos vacíos. |
| `git check-ignore reto/product` lo ignora y `reto/hr-assistant/` se rastrea | ✅ | `git check-ignore -v` → `reto/.gitignore:2:product/ reto/product` y `reto/.gitignore:6:.venv/ reto/.venv`. `reto/hr-assistant/app/main.py` no aparece como ignorado. `git ls-files reto/hr-assistant \| wc -l` → 62. `git ls-files reto/product \| wc -l` → 0. |

Entregables adicionales comprobados:
- **La copia es fiel:** `diff -rq sesion04 reto` (excluyendo `.venv`, `output`, `product`, `hr-assistant` y cachés) da solo dos diferencias, `reto/scripts/snapshot.py` y `reto/tests/test_snapshot.py`. No se copió `output/`.
- **`reto/product/` conserva su repo:** tiene su `.git`, con remoto `origin https://github.com/josemtzco/hr-assistant.git` y commit `5a1cc47`.
- **`.ai/`:** el commit incluye `00-idea.md`, `01-analisis.md`, `02-plan.md`, `fases/fase-1.md` y `verificacion/.gitkeep`. `decisiones.md` tiene las 4 decisiones nuevas del 2026-11-30 (líneas 18, 29, 36 y 47).

## Fuera de alcance detectado
- Nada relevante. `git log b9395ce..6f23594` da un solo commit, `6f23594 feat(fase-1): …`, que toca 122 archivos y todos están en `reto/**` y `.ai/*`. Ni el spec ni los agentes ni el producto cambiaron respecto de `sesion04/`, según el diff anterior.
- **Fuera del repo:** se añadió `D:/agentic-course/NextGenCode-M4-Agentes/reto/product` al `safe.directory` global de git (`git config --global --get-all safe.directory`). El log lo declara y es necesario. Aparte, `sesion04/product` está repetido 4 veces en esa configuración global. Es inofensivo y no lo causó esta fase.

## Problemas de higiene
- **Secretos:** ninguno real. Busqué en el diff patrones como `lsv2_`, `ghp_`, `sk-`, `AKIA` y `TOKEN|KEY=<valor>`. Solo aparecen valores falsos de prueba, como `cf-secret-token-123` y `test-key-0123456789abcdef` en `reto/hr-assistant/tests/conftest.py`, `ci-example-key-0123456789` en `reto/hr-assistant/.github/workflows/ci.yml` y `factory-key-0123456789` en `reto/verification/server.py`. No se versionó ningún `.env`.
- **Depuración y TODOs:** no hay TODO, FIXME, `breakpoint` ni `pdb` nuevos. Los `print` de `reto/scripts/snapshot.py:115-130` son la salida normal de la herramienta, no restos de depuración.
- **Una prueba falla en la suite completa de la fábrica:** `uv run python -m pytest -q tests` → `1 failed, 57 passed`, en `tests/test_qa.py::test_emojis_loose_markdown_and_missing_readme_are_reported`. Confirmé que ya fallaba antes: en `sesion04/`, `uv run python -m pytest -q tests/test_qa.py` → `1 failed, 2 passed`. No la rompió esta fase, ningún criterio exige esa suite y el log la declara como pendiente. Aun así, la fábrica no queda en verde y hay que corregirla en la fase 2, como propone el log.
- **Limitación del escáner (no bloquea):** en `reto/scripts/snapshot.py:44-60` basta con que el texto encontrado contenga una palabra de la lista de ejemplos ("clave", "example", "fake"…) para descartarlo. Por eso una clave real como `API_KEYS=web:miclaveXYZ123` pasaría sin aviso. Además, los patrones no cubren tokens de Cloudflare sueltos, sin el nombre de la variable delante. Esta decisión está registrada en `decisiones.md:47`, pero conviene tenerla en cuenta para la copia final de la fase 5.

## Discrepancias con el log de la fase
- Ninguna. Todo lo que afirma el log se sostiene: 160 pruebas con 97.79 % de cobertura, 7 pruebas del snapshot, 62 archivos, ni `.env` ni `.git` en la copia, los `check-ignore`, el `safe.directory` y que el fallo de `test_qa.py` ya existía en `sesion04/`.
- Matiz sin importancia: el log dice que se copió "sin `.venv`", y hoy `reto/.venv` sí existe. Lo crea `uv run` al ejecutarse, está en `.gitignore` y no está versionado.

## Pruebas manuales recomendadas
- Ningún criterio quedó en ⚠️.
- Opcional: ejecuta `cd reto && uv run python scripts/snapshot.py && git status --short reto/hr-assistant`. Debe salir `[OK]` y la copia versionada no debe cambiar. Lo comprobé con una carpeta temporal en lugar de ejecutarlo sobre la copia real, para no modificar archivos.
