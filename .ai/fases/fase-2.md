# Fase 2 — Fábrica del reto: spec 05, contrato, evaluate, load, agentes y hooks

## Qué se hizo
- **`reto/spec/05-reto.md`**: 6 puntos numerados, cada uno con su dueño (`developer`, `security`, `costs`,
  `observability`, `deploy` y `architect`) y un comportamiento comprobable. Además trae la tabla de variables
  nuevas, las pruebas por dueño y cómo se comprueba.
- **Contrato 05** (`verification/contract/test_contract_05.py`), con 13 pruebas:
  - Salud y existencia de los documentos y archivos de despliegue.
  - Qué agentes responde cada tipo de pregunta, y el paralelo medido por tiempo.
  - PII redactada y auditada sin su valor, y `block` → 422.
  - Login fallido auditado sin la clave, y auditoría de `startup` y `delegation`.
  - 403 sin scope, métricas nuevas y 20 peticiones concurrentes.
- **`verification/server.py`**:
  - `running_product(..., log_file=)` guarda el log JSON del producto para que el contrato lo lea.
  - Segundo cliente `monitor:<clave>:metrics`.
  - `get_metrics()`, que vale con y sin scopes.
  - `conftest.py` suma los fixtures `audited`, `api_blocking` y `api_slow`.
- **Contratos 02 y 03**: piden `/metrics` con `get_metrics()`, y el 02 acepta `p99`.
- **`verification/evaluate.py`**:
  - Línea base `MULTI_AGENT=false`, `ROUTING=false`, `HISTORY_WINDOW=1000` y sin caché, contra la optimizada (con
    caché).
  - Pregunta cada caso con historial y 2 veces sin él.
  - Escribe `output/cost-report.json` e imprime una tabla Markdown.
- **`verification/load.py`** (paso nuevo `load`): dos ráfagas con httpx y asyncio. La normal debe dar sin 5xx, sin
  429 y con un p95 menor que el SLO. La de abuso debe dar 429 sin ningún 5xx. Escribe `output/load-report.json`.
- **`verification/__main__.py`**:
  - La salida de cada compuerta también queda en `output/gates/<paso>.txt`.
  - `unit -k <palabra>` queda en `unit-partial.txt`.
- **`verification/qa.py`**: ordena las rutas como texto. Esto arregla el fallo de `tests/test_qa.py` en Windows, que
  venía de `sesion04/`.
- **Agentes**: los 10 apuntan a spec 05. `/factory` sigue el flujo nuevo: architect → aprobación → qa-unit (rojo) →
  developer → costs → [security ∥ deploy ∥ qa-e2e] → observability → compuertas (con `load`) → qa-style →
  aprobación → publish → humo y triage.
- **`hooks/permissions.py`**: `docker-compose.yml` para `deploy`, y cada documento nuevo para su dueño
  (`security.md`, `observability.md` y `cost-report.md`). También `README.md` y `.env.example` para `developer`,
  `.env.example` para `observability` y `README.md` para `deploy`.
- **Pruebas de la fábrica**:
  - `test_load.py` (nueva).
  - `test_evaluate.py`, `test_permissions.py` y `test_verification.py` (ampliadas).
- **`reto/README.md`** y **`reto/CLAUDE.md`**: describen la fábrica del reto.

## Archivos tocados
- `reto/spec/05-reto.md` (nuevo)
- `reto/verification/__main__.py`, `server.py`, `evaluate.py`, `qa.py`, `load.py` (nuevo)
- `reto/verification/contract/conftest.py`, `test_contract_02.py`, `test_contract_03.py`, `test_contract_05.py`
  (nuevo)
- `reto/hooks/permissions.py`
- `reto/.claude/agents/*.md` (los 10) y `reto/.claude/skills/factory/SKILL.md`
- `reto/tests/test_evaluate.py`, `test_permissions.py`, `test_verification.py`, `test_load.py` (nuevo)
- `reto/README.md`, `reto/CLAUDE.md`
- `.ai/02-plan.md`, `.ai/decisiones.md`, `.ai/fases/fase-2.md`, `.ai/verificacion/fase-1.md` (venía sin commit)

## Desviaciones del plan y por qué
- **Contratos 02 y 03 modificados.** Los scopes hacen que `/metrics` exija una clave con `metrics`. Para que 01 a 04
  pasen antes y después del reto, se usa `get_metrics()`, que reintenta con la forma que entiende la sesión 4. Está
  en `decisiones.md`.
- **La página muestra los agentes** (`data-testid="agents"`, dueño `developer`), y el tope de e2e sube a 8. El plan
  no lo listaba, pero `qa-e2e` está en el flujo y sin eso no tendría nada nuevo que probar.
- **`FAKE_LATENCY_MS`** en el modelo simulado, para comprobar el paralelo desde afuera.
- **Caché de respuestas apagada por omisión**: encendida, rompe el contrato 03. Se enciende en `render.yaml` y en
  `evaluate`.
- **`deploy` tiene Bash** (solo `verification`), para probar `load` y `qa`.
- **Se corrigió `verification/qa.py`**, que el log de la fase 1 había dejado como pendiente para esta fase.

## Cómo probarlo a mano
```bash
cd reto
uv run python -m pytest -q tests                # pruebas de la fábrica
uv run python scripts/verify.py                 # cobertura, pylint y emojis de la fábrica
uv run python -m verification unit              # [OK]
uv run python -m verification contract          # [FAIL]: solo fallan las del contrato 05
uv run python -m pytest -q verification/contract --deselect verification/contract/test_contract_05.py   # 22 passed
uv run python -m verification load              # [OK] y output/load-report.json
uv run python -m verification evaluate          # [OK], tabla y output/cost-report.json
ls output/gates                                 # un .txt por compuerta
```

## Comprobaciones ejecutadas (comando → resultado)
- `uv run python -m pytest -q tests` → `83 passed` (antes, 1 fallaba en `test_qa.py`).
- `uv run python scripts/verify.py` → `[OK]` en pruebas y cobertura (93.46 %), en pylint (9.97/10) y en emojis.
- `uv run python -m verification unit` → `160 passed`, cobertura 97.79 %, `[OK] unit`.
- `uv run python -m verification contract` → `11 failed, 24 passed`, `[FAIL] contract`. Las 11 son del contrato 05.
  Del contrato 05 pasan 2 que el producto actual ya cumple: salud y 20 peticiones concurrentes.
- `pytest verification/contract --deselect .../test_contract_05.py` → `22 passed` (contratos 01 a 04 en verde).
- `uv run python -m verification load`:
  - Ráfaga normal: 100 peticiones, 100 respuestas 200, ningún 429 ni 5xx, p95 de 26.7 ms.
  - Ráfaga de abuso: 20 respuestas 200 y 20 con 429, ningún 5xx.
  - Resultado: `[OK] load` y se escribió `output/load-report.json`.
- `uv run python -m verification evaluate`:
  - Línea base: 0.001790 USD.
  - Optimizada: 0.000269 USD, con la misma calidad (100 %). Ahorro de 84.98 %.
  - Resultado: `[OK] evaluate` y se escribió `output/cost-report.json`.
- `uv run python -m verification qa` → `[OK] qa`.
- `ls output/gates` → `contract.txt evaluate.txt load.txt unit.txt` (en UTF-8).

## Pendientes descubiertos
- `get_metrics()` tiene un reintento que solo sirve mientras el producto no tenga scopes. Después de la fase 3 se
  puede quitar (es opcional).
- `verification production` sigue comprobando solo lo de la sesión 4 (`/health`, 401 y 200). No revisa el 403 de
  `/metrics` ni `agents_used` en Render. Está fuera del alcance de esta fase: decidir si se amplía antes de la fase
  4.
- Ni el modelo pequeño real ni la cuota gratis de Workers AI se probaron con el prompt de clasificación ni con los
  prompts por especialista. Se verá en la fase 4.
- `tests/test_snapshot.py` (fase 1) tiene 3 avisos de pylint. No bloquean (9.97 ≥ 9.5).
