# Verificación — Fase 2
**Veredicto:** APROBADA

Volví a correr todos los comandos de los criterios desde `reto/`, sobre el commit e474ce2 y con el árbol limpio. Los cinco criterios se cumplen y no encontré cambios fuera de alcance.

## Criterios de aceptación
| Criterio | Estado | Evidencia |
|----------|--------|-----------|
| Existe `reto/spec/05-reto.md` y cada punto tiene dueño y un comportamiento comprobable | ✅ | Hay 6 secciones con dueño explícito: `## 1. Multi-agente (dueño: developer)` en la línea 13, security en la 87, costs en la 156, observability en la 177, deploy en la 206 y architect en la 229. Cada punto fija valores comprobables: rutas `rule:*`, códigos 422/403/502, nombres de eventos y llaves de `/metrics`. Cubre todo lo que pide el plan, incluidos los ADR 0013 a 0017 (líneas 235-240), la tabla de variables nuevas (242-254) y la sección de cómo se comprueba (270-282). |
| `verification contract` falla en el contrato 05 y los contratos 01 a 04 siguen en verde | ✅ | `uv run python -m verification contract` → `11 failed, 24 passed`, `[FAIL] contract`. Los 11 fallos son todos de `test_contract_05.py`. `uv run python -m pytest -q verification/contract --deselect verification/contract/test_contract_05.py` → `22 passed, 13 deselected`. |
| `verification unit` sigue en `[OK]` | ✅ | `uv run python -m verification unit` → `160 passed`, cobertura 97.79 %, `[OK] unit`. |
| `pytest tests` pasa, incluidas las pruebas de permissions, evaluate y load | ✅ | `uv run python -m pytest -q tests` → `83 passed in 0.50s`. Existen `reto/tests/test_load.py` (nuevo), `test_permissions.py` y `test_evaluate.py` (ampliados). |
| `verification load` existe y escribe `output/load-report.json` | ✅ | `uv run python -m verification load` → ráfaga normal `requests=100 ok=100 429=0 5xx=0 p95=23.3 ms`, ráfaga de abuso `requests=40 ok=20 429=20 5xx=0`, `[OK] load`. Se escribió `reto/output/load-report.json` con `"passed": true` y `"slo_p95_ms": 2000`. |

Comprobaciones extra:
- **evaluate:** `uv run python -m verification evaluate` → línea base 0.001790 USD, optimizada 0.000269 USD, calidad 100 % en las dos, ahorro 84.98 %, `[OK] evaluate`.
- **verify.py:** `uv run python scripts/verify.py` → `[OK]` en pruebas y cobertura, en pylint (9.97/10) y en emojis.
- **Compuertas:** `reto/output/gates/` tiene `contract.txt`, `evaluate.txt`, `load.txt`, `qa.txt` y `unit.txt`, todos en UTF-8 o ASCII. `output/` está en `reto/.gitignore:3`, así que no se versiona.
- **Contrato 05:** tiene 13 pruebas (`reto/verification/contract/test_contract_05.py`, líneas 33-126) y cubren todo lo que pide el plan: salud, documentos, agentes por pregunta, paralelo, PII redactada y auditada sin su valor, `block` → 422, 403 sin scope, métricas y 20 peticiones concurrentes.
- **Agentes:** `grep -L "05-reto" reto/.claude/agents/*.md` no devuelve nada: los 10 citan la spec 05.
- **`/factory`:** el flujo de `reto/.claude/skills/factory/SKILL.md` (líneas 3-6) coincide con el del plan.
- **Permisos:** `reto/hooks/permissions.py` suma `product/docker-compose.yml` para `deploy` y cada documento nuevo para su dueño (`security.md`, `observability.md` y `cost-report.md`).

## Fuera de alcance detectado
Nada que pese:
- `git diff --stat 6f23594 e474ce2 -- reto/product` sale vacío: no se tocó `reto/product/`.
- Todos los archivos cambiados caen en las rutas previstas (`reto/spec`, `verification`, `.claude`, `hooks`, `tests`, `README.md` y `CLAUDE.md`) o en `.ai/`.
- El cambio a los contratos 02 y 03 (`get_metrics()`) y el arreglo de `verification/qa.py` están declarados en el log. El primero también está registrado en `.ai/decisiones.md`.
- Incluir en este commit `.ai/verificacion/fase-1.md` y marcar la fase 1 como verificada en el plan es mantenimiento de proceso, no código.

## Problemas de higiene
- **Secretos:** no hay ninguno real. Solo aparecen claves falsas de prueba, por ejemplo `factory-key-0123456789` en `reto/verification/server.py`.
- **Prints:** los `print` nuevos en `reto/verification/evaluate.py` (la tabla) y `reto/verification/load.py` (el resumen) son la salida normal de la herramienta, no restos de depuración.
- **TODOs:** no hay TODO, FIXME, `breakpoint` ni `pdb` nuevos en el diff.
- **Tests:** ninguno roto.
- **Menor:** pylint da 9.97/10 por 3 avisos en `tests/test_snapshot.py`, que vienen de la fase 1. El log ya lo anota y no bloquea.

## Discrepancias con el log de la fase
Ninguna de fondo. Todas las cifras que pude reproducir coinciden con el log:
- `83 passed` en las pruebas de la fábrica.
- `160 passed` y 97.79 % en `unit`.
- `11 failed, 24 passed` en `contract`, con los 2 aprobados del contrato 05 que el log menciona.
- `22 passed` en los contratos 01 a 04.
- Los montos y el 84.98 % de `evaluate`.
- El pylint de 9.97.

El p95 de `load` varía de una corrida a otra (el log dice 26.7 ms; mi corrida dio 23.3 ms), cosa normal.

## Pruebas manuales recomendadas
- **Ninguna bloqueante:** todos los criterios se comprobaron por línea de comandos.
- **`/factory` y el hook de permisos:** que se comporten bien con agentes reales (orden del flujo, bloqueo de escrituras) solo se verá al correr la fase 3. Para comprobarlo, revisa la bitácora de actividad y confirma que cada agente escribió únicamente en sus rutas de `WRITABLE`.
