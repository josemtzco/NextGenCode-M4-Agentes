# Reto M4 · Sistema multi-agente en producción (la fábrica lo construye)

El HR Assistant de la sesión 4 ya está en producción, pero es un solo agente. La fábrica lo convierte en un
sistema multi-agente a partir de `spec/05-reto.md`:
- Un supervisor que primero decide por regla y delega en dos especialistas con mínimo privilegio, en paralelo si
  hacen falta los dos.
- Un revisor determinista.
- Reintentos y modelo de respaldo.
- PII, guardrails y scopes por cliente.
- Observabilidad por agente, caché de respuestas, prueba de carga y CI con `gitleaks` y `pip-audit`.

**Ningún agente publica por su cuenta.** Primero apruebas tú, y el hook lo garantiza.

| Paso | Quién | Patrón |
| --- | --- | --- |
| Plan, arquitectura y ADR | `architect`, y tú lo apruebas | Humano en el lazo |
| Pruebas primero (rojo) | `qa-unit` | TDD |
| Multi-agente | `developer` | |
| Palancas de costo | `costs` | |
| Seguridad, despliegue y e2e **al mismo tiempo** | `security`, `deploy` y `qa-e2e` | Supervisor con especialistas en paralelo |
| Observabilidad por agente | `observability` | |
| unit → contract → qa → e2e → evaluate → load | El supervisor decide quién corrige (máximo 2) | Flujo con compuertas |
| Revisión contra QA.md | `qa-style` (máximo 2 vueltas) | Evaluador-optimizador |
| **¿Publico?** | **Tú** | Humano en el lazo |
| GitHub, Actions y Render | `scripts/publish.py`, y tú agregas las variables nuevas en Render | |
| Prueba de humo y triage (máximo 2) | `verification production` y `triage` | Enrutamiento de fallas |

## Preparar

`product/` es el repositorio `hr-assistant`, el de la sesión 4. Está fuera de git en este repo: tiene su propio
`.git`, de donde despliega Render.

```bash
cd NextGenCode-M4-Agentes/reto
uv venv --python 3.12
uv pip install -r requirements.txt
uv run playwright install chromium
uv run python scripts/verify.py
```

## Correr la fábrica

La primera vez que abres `claude` en esta carpeta te pregunta **«Do you trust the files in this folder?»**:
responde que sí. Sin esa confianza, Claude Code ignora los permisos de `.claude/settings.json`.

Ejecuta `claude` y, dentro, escribe `/factory hr-assistant`. La fábrica te pregunta dos veces: si apruebas el plan y
si publica.

## Compuertas

Todas con `uv run python -m verification <paso>`. La salida de cada una queda en `output/gates/<paso>.txt`:

| Paso | Qué decide |
| --- | --- |
| `unit` | Las pruebas del producto, con cobertura de 80 % o más (`unit -k pii` corre solo una parte) |
| `contract` | Los contratos 01 a 05 contra el producto corriendo |
| `qa` | pylint, emojis y documentos en su lugar |
| `e2e` | Playwright contra la página |
| `evaluate` | Línea base (agente único) contra la configuración optimizada; escribe `output/cost-report.json` |
| `load` | Ráfaga normal (sin 5xx ni 429) y de abuso (429 sin 5xx); escribe `output/load-report.json` |
| `production <url>` | Prueba de humo contra Render (`SMOKE_API_KEY` en tu terminal) |

## Después de publicar

En **Render > Environment** agrega lo nuevo, **nunca en el chat**:
- En `API_KEYS`, una entrada `monitor:<una clave larga>:metrics` para leer `/metrics`.
- `LANGSMITH_API_KEY` y `LANGSMITH_TRACING=true`.

Cuando el servicio esté **Live**:

```bash
export SMOKE_API_KEY='<tu clave>'
uv run python -m verification production https://<tu-servicio>.onrender.com
```

## Requisitos y evidencia

El producto que se revisa es la copia [`hr-assistant/`](hr-assistant/). En el PR completo esa carpeta aparece
como nueva, porque la línea base de la sesión 4 entra en el commit de la fase 1. Lo que cambió la fábrica
respecto a la sesión 4 se ve en el commit de la fase 5
([`27a600b`](https://github.com/josemtzco/NextGenCode-M4-Agentes/commit/27a600b)). Lo medido está en
[`evidencia/`](evidencia/).

| Requisito (`spec/05-reto.md`) | Dónde se cumple | Evidencia |
| --- | --- | --- |
| 1. Multi-agente: supervisor por regla (LLM solo si es ambiguo), dos especialistas con mínimo privilegio y en paralelo, revisor determinista | [`app/supervisor.py`](hr-assistant/app/supervisor.py), [`app/specialists.py`](hr-assistant/app/specialists.py), [`app/reviewer.py`](hr-assistant/app/reviewer.py), [ADR 0013](hr-assistant/doc/adr/0013-supervisor-and-specialists.md), [ADR 0014](hr-assistant/doc/adr/0014-deterministic-reviewer.md) | [produccion-preguntas.md](evidencia/produccion-preguntas.md) (`rule:both`, `llm:employees`), [gates/contract.txt](evidencia/gates/contract.txt) |
| 1. Reintentos con espera exponencial y modelo de respaldo | [`app/resilience.py`](hr-assistant/app/resilience.py), [ADR 0015](hr-assistant/doc/adr/0015-retries-and-model-fallback.md) | [gates/unit.txt](evidencia/gates/unit.txt) |
| 2. Seguridad: PII, inyección, caracteres de control, scopes por cliente, auditoría | [`app/pii.py`](hr-assistant/app/pii.py), [`app/guardrails.py`](hr-assistant/app/guardrails.py), [`app/screening.py`](hr-assistant/app/screening.py), [`app/security.py`](hr-assistant/app/security.py), [`doc/security.md`](hr-assistant/doc/security.md), [ADR 0016](hr-assistant/doc/adr/0016-pii-guardrails-and-scopes.md) | [produccion-preguntas.md](evidencia/produccion-preguntas.md) (PII en la 5; `/metrics` 200 con `monitor` y 403 con `smoke`), [metrics-prod.json](evidencia/metrics-prod.json) (`pii_detections`) |
| 3. Costos: despacho por regla, prompt por especialista, caché de respuestas | [`app/prompts.py`](hr-assistant/app/prompts.py), [`app/answer_cache.py`](hr-assistant/app/answer_cache.py), [`doc/cost-report.md`](hr-assistant/doc/cost-report.md), [ADR 0017](hr-assistant/doc/adr/0017-answer-cache.md) | [cost-report.md](evidencia/cost-report.md): 89.7 % de ahorro simulado y costo real por agente |
| 4. Observabilidad: árbol en LangSmith, `agent_run` por agente, `/metrics` por agente | [`app/tracing.py`](hr-assistant/app/tracing.py), [`app/observability.py`](hr-assistant/app/observability.py), [`app/request_hooks.py`](hr-assistant/app/request_hooks.py), [`doc/observability.md`](hr-assistant/doc/observability.md) | [metrics-prod.json](evidencia/metrics-prod.json) (`by_agent`, `p99`, `errors_by_type`), [capturas/](evidencia/capturas/) |
| 5. Despliegue: compose, prueba de carga, CI con `gitleaks` y `pip-audit`, `render.yaml` | [`docker-compose.yml`](hr-assistant/docker-compose.yml), [`scripts/load_test.py`](hr-assistant/scripts/load_test.py), [`.github/workflows/ci.yml`](hr-assistant/.github/workflows/ci.yml), [`render.yaml`](hr-assistant/render.yaml) | [load-test.md](evidencia/load-test.md) (local y Render, 0 respuestas 5xx), [gates/production.txt](evidencia/gates/production.txt) |
| 6. Arquitectura: diagramas multi-agente y ADR 0013 a 0017 | [`doc/architecture.md`](hr-assistant/doc/architecture.md), [`doc/adr/`](hr-assistant/doc/adr/) | [gates/qa.txt](evidencia/gates/qa.txt) |
| Proceso: la fábrica lo construyó con compuertas y humano en el lazo | [`spec/05-reto.md`](spec/05-reto.md), [`.claude/agents/`](.claude/agents/), [`verification/`](verification/) | [pipeline.md](evidencia/pipeline.md), [reporte-fabrica.md](evidencia/reporte-fabrica.md), [plan.md](evidencia/plan.md), [qa-review.md](evidencia/qa-review.md), [gates/](evidencia/gates/) |

Las capturas de LangSmith, Cloudflare, Render, Actions y la página, con lo que prueba cada una, están en
[`evidencia/capturas/`](evidencia/capturas/README.md).

**Riesgo abierto:** en la página, con historial, el modelo respondió dos veces sin herramientas y con datos
inventados, y el revisor no lo detectó, porque acepta los ids que aparecen en la pregunta. Ver
[produccion-preguntas.md](evidencia/produccion-preguntas.md#hallazgos).

URL pública: <https://hr-assistant-is2j.onrender.com>.

## Copia versionada del producto

`uv run python scripts/snapshot.py` copia `product/` a `hr-assistant/`, sin `.git`, `.env` ni cachés. Si encuentra
algo con forma de secreto, no copia nada.
