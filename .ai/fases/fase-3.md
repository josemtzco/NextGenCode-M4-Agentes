# Fase 3 — Correr `/factory hr-assistant` hasta que las compuertas pasen

## Qué se hizo
Se corrió `/factory hr-assistant` desde `reto/`. Ninguna persona editó el producto a mano: lo construyeron los
agentes a partir de `reto/spec/05-reto.md`, y la persona aprobó el plan y la publicación.

1. **Plan:** `architect` escribió `output/plan.md`, reescribió `product/doc/architecture.md` y agregó los ADR 0013
   a 0017. La persona lo aprobó en la primera vuelta.
2. **Pruebas primero:** `qa-unit` agregó 40 pruebas. `unit` quedó en rojo, como se esperaba: 40 fallan y 160
   pasan.
3. **`developer`, punto 1:** `specialists.py`, `supervisor.py` (regla, clasificación con `MODEL_SMALL`, paralelo
   con `ThreadPoolExecutor`), `reviewer.py` y `resilience.py`.
4. **`costs`, punto 3:** `prompts.py` (un prompt por papel), `answer_cache.py` (LRU con TTL) y
   `doc/cost-report.md`.
5. **En paralelo:**
   - **`security`, punto 2:** `pii.py`, `guardrails.py`, `screening.py`, scopes en `security.py`,
     `doc/security.md` y el checklist.
   - **`deploy`, punto 5:** `docker-compose.yml`, `scripts/load_test.py`, los trabajos `secrets` y `pip-audit`
     del CI y las variables de `render.yaml`.
   - **`qa-e2e`:** 2 pruebas de Playwright, 8 en total.
6. **`observability`, punto 4:** árbol de trazas, `agent_run` por agente, las métricas nuevas de `/metrics`
   (`p99`, `by_agent`, `errors_by_type`, `answer_cache`, `pii_detections`), `request_hooks.py` y
   `doc/observability.md`.
7. **Compuertas:**
   - Primera pasada: `qa` falló por 5 avisos de pylint en `tests/`, y `qa-unit` los corrigió (corrección 1 de 2).
   - Segunda pasada: las seis compuertas en verde.
8. **`qa-style`:**
   - Primera vuelta, CAMBIOS con 4 hallazgos:
     - ADR 0007 y 0012 desactualizados (`architect`).
     - Referencias rotas en `doc/security.md` (`security`) y en `doc/observability.md` (`observability`).
     - Faltaban las pruebas de las 9 variables nuevas (`qa-unit`, 13 pruebas).
     - Un archivo `app/_metrics_tail.tmp` sobrante, que borró la persona.
   - Se repitieron las seis compuertas y salieron en verde.
   - Segunda vuelta: APROBADO.
9. **Aprobación para publicar:** la persona respondió «si» y se escribió `output/approved.txt`. La publicación y
   la prueba de humo (pasos 10 a 12 de la fábrica) pertenecen a la fase 4 y quedan descritas allí.
10. **Reporte:** `scripts/pipeline.py` escribió `output/pipeline.md` (32 pasos) y se escribió `output/report.md`.

## Archivos tocados
`reto/product/` y `reto/output/` están en `.gitignore`: no se versionan en esta fase. La copia versionada del
producto (`reto/hr-assistant/`) se hace en la fase 5 con `snapshot.py`.

- **`reto/product/app/`, nuevos:** `specialists.py`, `supervisor.py`, `reviewer.py`, `resilience.py`,
  `prompts.py`, `answer_cache.py`, `pii.py`, `guardrails.py`, `screening.py`, `request_hooks.py`.
- **`reto/product/app/`, modificados:** `agent.py`, `llm.py`, `config.py`, `main.py`, `security.py`,
  `observability.py`, `tracing.py`, `static/index.html`.
- **`reto/product/doc/`:** `architecture.md`, ADR 0002, 0007, 0012 y 0013 a 0017, `cost-report.md`, `security.md`,
  `observability.md` y `compliance-checklist.md`.
- **Despliegue en `reto/product/`:** `docker-compose.yml`, `scripts/load_test.py`, `.github/workflows/ci.yml`,
  `render.yaml`, `README.md` y `.env.example`.
- **Pruebas:**
  - `reto/product/tests/`: 7 archivos `.feature`, 19 archivos de prueba nuevos y 6 modificados, entre ellos
    `conftest.py` y `test_config.py`.
  - `reto/product/e2e/test_chat.py`.
- **`reto/output/`:** `plan.md`, `qa-review.md`, `approved.txt`, `pipeline.md`, `report.md`, `activity.jsonl`,
  `cost-report.json`, `load-report.json` y `gates/*.txt`.
- **En `.ai/`:** este log, `decisiones.md` y la tabla de `02-plan.md`.

## Desviaciones del plan y por qué
- **La corrección de estilo de `tests/` fue a `qa-unit`.** La tabla del paso 8 de `/factory` no tiene dueño para
  las pruebas unitarias, y `qa-unit` es el único agente que escribe en `tests/`. Queda registrado en
  `decisiones.md`.
- **El archivo `app/_metrics_tail.tmp` lo borró la persona.** Lo creó `observability` por error. Ningún agente puede
  borrar archivos y el orquestador no edita `product/`. Fue el único cambio a mano en `product/`, y solo quitó un
  archivo sin uso.
- **Dos módulos que el plan no tenía.** `security` y `observability` agregaron `screening.py` y `request_hooks.py`
  para que `main.py` no pasara de 1000 líneas, el tope de pylint. El comportamiento no cambió.
- **La caché tiene su propia barrera contra PII.** `costs` agregó `may_hold_personal_data` en `answer_cache.py`
  como segunda defensa, además de la detección real de `security`. Queda registrado en `decisiones.md`.
- **Corte por límite de uso.** `qa-style` se cortó en la primera vuelta por el límite de 5 horas y se reanudó donde
  quedó.

## Cómo probarlo a mano
Desde `reto/`:
1. Correr cada compuerta: `uv run python -m verification unit`, y lo mismo con `contract`, `qa`, `e2e`, `evaluate`
   y `load`. Las seis deben terminar en `[OK]`.
2. `head -1 output/qa-review.md` debe mostrar `APROBADO`.
3. `cat output/approved.txt` debe decir «Aprobado por la persona».
4. Para ver el sistema multi-agente: `cd product`, arrancar con `MODEL_PROVIDER=fake` y `API_KEYS=local:<clave>`, y
   preguntar «¿Quién es EMP-0001 y quién trabaja en Ventas?». En la página aparecen `employee_agent` y
   `department_agent`.

## Comprobaciones ejecutadas (comando → resultado)
- `uv run python -m verification unit` (paso 3, antes del código) → 40 fallan y 160 pasan, `[FAIL]`. Era el rojo
  esperado.
- **Paso 8, primera pasada:**
  - `unit` → 200 pasan, `[OK]`.
  - `contract` → 35 pasan, `[OK]`.
  - `qa` → 9.98/10, `[FAIL]`.
- **Paso 8, segunda pasada** (después de corregir `tests/`):
  - `unit` → 200 pasan, `[OK]`.
  - `contract` → 35 pasan, `[OK]`.
  - `qa` → 10.00/10, `[OK]`.
  - `e2e` → 8 pasan, `[OK]`.
  - `evaluate` → `[OK]`, con un ahorro de 89.7 %.
  - `load` → `[OK]`.
- **Paso 8, tercera pasada** (después de la primera vuelta de `qa-style`):
  - `unit` → 213 pasan, cobertura 98.63 %, `[OK]`.
  - `contract` → 35 pasan, `[OK]`.
  - `qa` → 10.00/10, `[OK]`.
  - `e2e` → 8 pasan, `[OK]`.
  - `evaluate`: la calidad es 100 % en las dos configuraciones; el costo baja de 0.001790 a 0.000184 USD, un
    ahorro de 89.7 %. `[OK]`.
  - `load`:
    - Ráfaga normal: 100 peticiones, 100 correctas, 0 respuestas 429 y 0 respuestas 5xx, con p95 de 76.5 ms.
    - Ráfaga de abuso: 20 respuestas 429 y 0 respuestas 5xx.
    - `[OK]`.
- `head -1 output/qa-review.md` (segunda vuelta) → `APROBADO`.
- **Al escribir este log** (después de borrar el `.tmp`):
  - `unit` → 213 pasan, 98.63 %, `[OK]`.
  - `qa` → 10.00/10, `[OK]`.

## Pendientes descubiertos
- **`deploy` sugiere** fijar las versiones de `requirements.txt` y separar las dependencias de desarrollo en
  `requirements-dev.txt`. Hoy la imagen trae pytest, pylint y playwright.
- **`docker compose up` no se probó en local.** La persona decidió no hacerlo, porque la imagen ya la construye el
  trabajo `docker` del CI.
- **`/factory`:** su tabla de correcciones debería incluir a `qa-unit` como dueño de `tests/`. Además, ningún
  agente puede borrar archivos que creó por error.
- **El orquestador no puede correr la prueba de humo.** `SMOKE_API_KEY` no llega a su shell, así que la persona la
  corrió en su terminal. Conviene documentarlo en `/factory` o en el README del reto.
- **Aviso de pytest en `e2e`:** `PytestRemovedIn10Warning`, por un fixture de sesión definido como método de
  instancia en `verification/`. Hoy no falla.
