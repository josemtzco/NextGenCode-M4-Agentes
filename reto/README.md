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

## Copia versionada del producto

`uv run python scripts/snapshot.py` copia `product/` a `hr-assistant/`, sin `.git`, `.env` ni cachés. Si encuentra
algo con forma de secreto, no copia nada.
