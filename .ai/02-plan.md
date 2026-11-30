# Plan — Reto M4: Sistema Multi-Agente en Producción

Parte del HR Assistant de la sesión 4 (un agente, en producción en Render). La fábrica de `reto/` lo convierte en un
sistema multi-agente con observabilidad, costos y seguridad de producción. Las decisiones están en
`.ai/decisiones.md` (2026-11-30).

| Fase | Objetivo | Estado | Verificada |
|------|----------|--------|------------|
| 1 | Rama `reto-4`, carpeta `reto/`, copia de línea base y `.ai/` | implementada | ✅ |
| 2 | Fábrica del reto: spec 05, contrato, evaluate, load, agentes y hooks | implementada | ✅ |
| 3 | Correr `/factory hr-assistant` hasta que las compuertas pasen | implementada | ✅ |
| 4 | Publicar en `hr-assistant` y operar en Render | implementada | ✅ |
| 5 | Evidencias, copia final del producto y README del reto | implementada | ✅ |
| 6 | PR en el fork (`reto-4` → `main`, `Share-OK`) y guion del video | implementada | ✅ |
| 7 | Reporte final de evidencia (`reto/REPORTE.md` + PDF) | implementada | — |

## Fase 1 — Rama, carpeta `reto/`, copia de línea base y `.ai/`
**Entregables:**
- La rama `reto-4`, avanzada en fast-forward a `origin/main`.
- `reto/`, copiada de `sesion04/` sin `.venv`, `output` ni cachés. `reto/product/` lleva su `.git` (el de
  `hr-assistant`).
- `reto/scripts/snapshot.py` y sus pruebas.
- `reto/hr-assistant/`: la copia de línea base.
- `.ai/`

**Archivos que probablemente toca:** `reto/**`, `.ai/*`.

**Criterios de aceptación:**
- [ ] `git branch --show-current` da `reto-4` y contiene `origin/main`.
- [ ] `cd reto && uv run python -m verification unit` da `[OK] unit`.
- [ ] `uv run python -m pytest tests/test_snapshot.py` pasa.
- [ ] `uv run python scripts/snapshot.py` da `[OK]`, y en `reto/hr-assistant/` no hay `.env` ni `.git`.
- [ ] `git check-ignore reto/product` lo ignora y `reto/hr-assistant/` sí se rastrea.

**Fuera de alcance en esta fase:** cambiar el spec, los agentes o el producto.

## Fase 2 — Fábrica del reto
**Entregables:**

`reto/spec/05-reto.md`, con puntos numerados y un dueño cada uno:
1. **developer** (multi-agente):
   - `Agent` con `tools=` (un subconjunto de herramientas).
   - `Supervisor`: primero una regla (`EMP-\d{4}` → empleados; departamento conocido → departamentos; ambos → en
     paralelo con `ThreadPoolExecutor`); el LLM solo clasifica si la pregunta es ambigua.
   - `EmployeeAgent` (solo `get_employee`) y `DepartmentAgent` (solo `search_by_department`).
   - `Reviewer` determinista: respuesta no vacía, tope de largo, cada `EMP-xxxx` citado viene de una herramienta
     y, si no, mensaje seguro.
   - Reintentos con espera exponencial (2) y después el otro modelo; si los dos fallan, 502 y evento
     `fallback`.
   - `FakeModel` cubre los papeles.
   - `AskResponse` agrega `agents_used`, `supervisor_route` y `review` al final.
2. **security**:
   - `app/pii.py`: email, teléfono MX, CURP, RFC, NSS, tarjeta (Luhn) y CLABE. Revisa la entrada antes del LLM y
     la salida después. `PII_MODE=redact|block` (en `block`, 422).
   - Heurística de inyección: auditoría y bloqueo configurable.
   - Quita caracteres de control.
   - Scopes por cliente: `cliente:clave[:scope]`; sin scope vale `ask`. `/metrics` exige `metrics` (si no,
     403).
   - Evento `audit` con `action` ∈ {`auth_failed`, `rate_limited`, `forbidden`, `tool_call`, `delegation`,
     `pii_detected`, `guardrail_blocked`, `startup`}, sin valores sensibles.
   - `doc/security.md`: amenazas, matriz de mínimo privilegio y secretos.
3. **costs**:
   - Despacho por regla, prompts por especialista y caché de respuestas en proceso (LRU + TTL, solo para preguntas
     sin historial y sin PII): `ANSWER_CACHE_TTL_SECONDS` y `ANSWER_CACHE_SIZE`.
   - `doc/cost-report.md` con los trade-offs.
4. **observability**:
   - Árbol en LangSmith (`ask` → `supervisor` → especialista → `llm`/`tool` → `reviewer`) con `request_id`,
     `client`, `agent` y `cost_usd`.
   - `agent_run` por agente.
   - `/metrics` agrega `by_agent`, `errors_by_type`, `cost_per_request_usd`, `p99`, `answer_cache` y
     `pii_detections`.
   - `doc/observability.md`.
5. **deploy**:
   - `docker-compose.yml`.
   - `scripts/load_test.py` (httpx + asyncio; p50/p95, errores y 429; la clave solo por variable de entorno;
     escribe un JSON).
   - CI con `gitleaks` y `pip-audit`.
   - `render.yaml` con las variables nuevas.
6. **architect**: `doc/architecture.md` (diagramas multi-agente) y los ADR 0013 a 0017.

Contrato y verificación (los escribe la persona/docente):
- `verification/contract/test_contract_05.py` (salud, docs, agentes por pregunta, paralelo, PII redactada y
  auditada sin valor, `block` → 422, 403 sin scope y 20 peticiones concurrentes).
- `verification/evaluate.py` compara la línea base (agente único, `ROUTING=false`, `HISTORY_WINDOW=1000`, sin
  caché) contra la configuración optimizada. Escribe `output/cost-report.json` y una tabla markdown. Pasa solo si
  no hay regresión de calidad y el costo baja.
- Un paso nuevo, `verification load`, que escribe `output/load-report.json`.
- La salida de cada compuerta queda en `output/gates/<paso>.txt`.

Agentes, hooks y orquestador:
- `.claude/agents/*.md` apuntan a spec 05.
- `hooks/permissions.py` suma `docker-compose.yml` y los docs nuevos.
- Flujo de `/factory`: architect → aprobación → qa-unit (rojo) → developer → costs → [security ∥ deploy ∥ qa-e2e]
  → observability → compuertas → qa-style (máx. 2) → aprobación de publicar → `publish.py hr-assistant` → Render
  → production → triage (máx. 2).

**Archivos que probablemente toca:** `reto/spec/05-reto.md`, `reto/verification/**`, `reto/.claude/**`,
`reto/hooks/permissions.py`, `reto/tests/*`, `reto/README.md`, `reto/CLAUDE.md`.

**Criterios de aceptación:**
- [ ] Existe `reto/spec/05-reto.md`, y cada punto tiene un dueño y un comportamiento comprobable.
- [ ] `uv run python -m verification contract` **falla** con el producto actual (rojo esperado) en los contratos
      05, y los contratos 01 a 04 siguen en verde.
- [ ] `uv run python -m verification unit` sigue en `[OK]`.
- [ ] `uv run python -m pytest tests` (las pruebas de la fábrica) pasa, incluidas las de `permissions`, `evaluate`
      y `load`.
- [ ] `uv run python -m verification load` existe y escribe `output/load-report.json`.

**Fuera de alcance en esta fase:** tocar `reto/product/`; eso lo hace la fábrica en la fase 3.

## Fase 3 — Correr `/factory hr-assistant`
**Entregables:**
- El producto multi-agente en `reto/product/`.
- `output/plan.md`, `output/qa-review.md` y `output/pipeline.md`.
- `output/gates/*.txt`, `output/cost-report.json` y `output/load-report.json`.

**Criterios de aceptación:**
- [ ] `unit` (cobertura ≥ 80 %), `contract`, `qa`, `e2e`, `evaluate` y `load` dan código 0.
- [ ] La primera línea de `output/qa-review.md` es `APROBADO`.
- [ ] La persona aprobó el plan y la publicación (`output/approved.txt`).

**Fuera de alcance en esta fase:** editar el producto a mano.

## Fase 4 — Publicar y operar
**Entregables:**
- Push a `hr-assistant` con el CI en verde.
- Render desplegado con las variables nuevas: la persona agrega `monitor:<clave>:metrics` a `API_KEYS`, más
  `LANGSMITH_API_KEY` y `LANGSMITH_TRACING=true`.
- `output/production.txt`.

**Criterios de aceptación:**
- [ ] Las etapas del CI de `hr-assistant` están en verde, incluidas `secrets` y `pip-audit`.
- [ ] `uv run python -m verification production <url>` da 0.
- [ ] `scripts/load_test.py` contra Render: 0 respuestas 5xx; el resultado queda en `output/production.txt`.

**Fuera de alcance en esta fase:** el reporte final.

## Fase 5 — Evidencias y copia final
**Entregables:**
- `snapshot.py` corrido de nuevo (diff contra la línea base).
- `reto/evidencia/`: `cost-report.md` (simulado y una corrida real con el gateway), `load-test.md`,
  `pipeline.md`, `gates/` y las capturas que tome la persona.
- `reto/README.md`, con una tabla requisito → dónde se cumple → evidencia.

**Criterios de aceptación:**
- [ ] `git diff HEAD~1 --stat -- reto/hr-assistant` muestra solo los cambios del reto.
- [ ] `git grep -nE "(CF_API_TOKEN|LANGSMITH_API_KEY)=[^ $]+" reto/` no encuentra nada fuera de ejemplos.
- [ ] Cada archivo enlazado desde `reto/README.md` existe.

## Fase 6 — PR y video
**Entregables:**
- `git push origin reto-4`.
- `gh pr create --repo josemtzco/NextGenCode-M4-Agentes --base main --head reto-4 --label Share-OK`, previa
  confirmación de la persona.
- Guion del video (≤ 5 min).

**Criterios de aceptación:**
- [ ] El PR existe en el fork con la etiqueta `Share-OK` y una descripción por requisito.
- [ ] El guion del video está en `reto/evidencia/guion-video.md`.

## Fase 7 — Reporte final de evidencia
**Entregables:**
- `reto/REPORTE.md` y `reto/evidencia/reporte-reto-m4.pdf`, con la estructura del ejemplo:
  1. Datos de la entrega
  2. Resumen
  3. Arquitectura y despliegue
  4. Observabilidad
  5. Optimización de costos
  6. Seguridad
  7. Evidencia en producción (con los hallazgos reales)
  8. Proceso de la fábrica (correcciones, vueltas y tabla de compuertas)
  9. Correspondencia con la rúbrica
  10. Riesgos abiertos

**Criterios de aceptación:**
- [ ] Cada cifra se puede rastrear hasta un archivo de `reto/evidencia/`; no hay números inventados.
- [ ] `grep -n "PENDIENTE" reto/REPORTE.md` solo muestra lo que depende de la persona (video, capturas).
- [ ] El PDF existe y la descripción del PR lo enlaza.
