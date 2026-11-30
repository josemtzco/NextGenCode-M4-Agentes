# Plan del reto M4: HR Assistant multi-agente en producción

Base: el producto de las sesiones 1 a 4 en `product/`. Especificación: `spec/05-reto.md`. Los contratos 01 a 04
siguen en verde en cada paso. Orden de la fábrica: architect, aprobación de una persona, qa-unit (pruebas en
rojo), developer, costs, [security, deploy y qa-e2e en paralelo], observability, compuertas, qa-style.

## Módulos

Existentes (se amplían):

| Archivo | Responsabilidad |
| --- | --- |
| `app/main.py` | `create_app()`, middlewares (observabilidad, acceso), rutas y orquestación de `POST /ask` |
| `app/agent.py` | `Agent` con bucle con tope; recibe `tools=` y `name=`; devuelve también la salida de cada herramienta |
| `app/llm.py` | `Completion` (con el modelo que respondió), `FakeModel` con papeles y `FAKE_LATENCY_MS`, `GatewayModel` con prompt por papel |
| `app/router.py` | Elige `MODEL_SMALL` o `MODEL_LARGE` por regla (sesión 3, sin cambios) |
| `app/costs.py` | Ventana de historial y `PriceTable` (sin cambios) |
| `app/config.py` | Variables validadas; cada dueño agrega las suyas |
| `app/security.py` | `ApiKeys` con scopes (`ask`, `metrics`) y `RateLimiter` |
| `app/compliance.py` | Reglas de producción (sin cambios salvo que `security` agregue alguna) |
| `app/observability.py` | Reloj, log JSON y `Metrics` (agrega `p99`, `by_agent`, `errors_by_type`, caché y PII) |
| `app/tracing.py` | Trazador nulo o LangSmith; árbol `ask` > `supervisor` > especialistas > `llm`/herramientas |
| `app/directory.py` | Datos de solo lectura y `normalize_text` (sin cambios) |
| `app/errors.py` | `ConfigError` (sin cambios) |
| `app/static/index.html` | Página; agrega `data-testid="agents"` pintado con `textContent` |

Nuevos:

| Archivo | Dueño | Responsabilidad |
| --- | --- | --- |
| `app/specialists.py` | developer | `EmployeeAgent` y `DepartmentAgent`: un `Agent` con nombre y una sola herramienta |
| `app/supervisor.py` | developer | Regla de despacho, clasificación con `MODEL_SMALL`, paralelo con `ThreadPoolExecutor`, unión y totales |
| `app/reviewer.py` | developer | Revisor determinista: `empty`, `truncated`, `ungrounded_id` y mensaje seguro; deja un gancho para la salida de PII |
| `app/resilience.py` | developer | `ResilientModel`: reintentos con espera exponencial inyectada y modelo de respaldo, evento `fallback` |
| `app/prompts.py` | costs | Prompt de sistema por papel (`supervisor`, `employee_agent`, `department_agent`, `agent`) |
| `app/answer_cache.py` | costs | LRU con TTL y reloj inyectado; llave normalizada; `stats()` para `/metrics` |
| `app/pii.py` | security | Detección y redacción de los siete tipos, en el orden de la spec, con Luhn y control de CLABE |
| `app/guardrails.py` | security | Quitar caracteres `Cc`/`Cf` (salvo `\n` y `\t`) y heurística de inyección |

## Flujo de una pregunta

1. La página manda `POST /ask` con `X-API-Key`; el middleware de observabilidad asigna `request_id`.
2. Acceso: 401 (`auth_failed`), luego 403 si falta el scope `ask` (`forbidden`), luego 429 (`rate_limited`).
3. Validación de Pydantic y `check_limits` (422).
4. **Limpieza:** se quitan los caracteres `Cc` y `Cf` de la pregunta y del historial. Pregunta vacía: 422.
5. **PII de entrada:** se detecta en la pregunta y el historial. `redact` reemplaza por la etiqueta y sigue;
   `block` responde 422 sin llamar a ningún modelo. Evento `pii_detected` con `where: "input"`.
6. **Guardrail de inyección** sobre el texto limpio: `audit` sigue, `block` responde 422. Evento
   `guardrail_blocked`.
7. **Caché:** solo si no hay historial ni PII de entrada; un acierto devuelve la respuesta guardada con
   `supervisor_route: "cache"`, ceros en pasos, tokens y costo, y termina aquí.
8. **Enrutador** de la sesión 3: `model` y `route` sobre la pregunta; ventana de historial.
9. **Supervisor** (si `MULTI_AGENT=true`): regla sobre la pregunta ya limpia y redactada; si no decide, una
   llamada a `MODEL_SMALL` con `Clasifica la pregunta: `. Evento `delegation` por cada especialista. Con
   `MULTI_AGENT=false`, un solo `Agent` con las dos herramientas (`supervisor_route: "single"`).
10. **Especialistas:** uno, o los dos en paralelo con `ThreadPoolExecutor` y `contextvars.copy_context()`. Cada
    llamada al modelo pasa por `ResilientModel` (reintentos y respaldo). Respuestas unidas con salto de línea,
    empleados primero.
11. **Revisor** sobre la respuesta final, con las salidas de herramientas de la petición.
12. **PII de salida:** se redacta; si hubo, issue `pii_redacted` en `review`.
13. **Respuesta:** se guarda en la caché si cumple (sin historial, sin PII, `review.passed`), se emiten los
    `agent_run` por agente y el resumen con `agent: "ask"`, y se devuelve `AskResponse` con `agents_used`,
    `supervisor_route` y `review`. La página pinta los agentes en `data-testid="agents"`.

## Dueños

Orden y archivos. Un agente no empieza hasta que termina el anterior, salvo el paso en paralelo.

1. **developer:** `app/agent.py`, `app/llm.py`, `app/specialists.py`, `app/supervisor.py`, `app/reviewer.py`,
   `app/resilience.py`, `app/main.py`, `app/config.py`, `app/static/index.html`, `.env.example`, `README.md`.
   Deja dos ganchos: `build_models(..., role=...)` para que `costs` elija el prompt, y un parámetro del revisor
   o de `/ask` para la revisión de PII de salida que agrega `security`.
2. **costs:** `app/prompts.py`, `app/answer_cache.py`, `app/llm.py` (prompt por papel en `GatewayModel`),
   `app/main.py` (caché antes del supervisor), `app/config.py`, `.env.example`, `README.md`,
   `doc/cost-report.md`. Deja el parámetro `input_had_pii` (falso por omisión) para que `security` lo conecte.
3. **En paralelo, sin archivos en común salvo `README.md`:**
   - **security:** `app/pii.py`, `app/guardrails.py`, `app/security.py`, `app/main.py`, `app/reviewer.py` (solo
     el gancho de salida), `app/config.py`, `app/compliance.py`, `.env.example`, `doc/security.md`,
     `doc/compliance-checklist.md` y la tabla de variables de `README.md`.
   - **deploy:** `docker-compose.yml`, `scripts/load_test.py`, `.github/workflows/ci.yml`, `render.yaml`,
     `Dockerfile`, `.dockerignore` y una sección nueva al final de `README.md`.
   - **qa-e2e:** solo `e2e/`.

   Regla para `README.md`: los dos usan Edit (nunca Write completo), releen el archivo justo antes y tocan solo
   su sección: `security` la tabla de variables y una sección «Seguridad»; `deploy` la sección «Docker Compose y
   prueba de carga».
4. **observability:** `app/observability.py`, `app/tracing.py`, `app/main.py`, `app/supervisor.py` y
   `app/specialists.py` (solo envolturas de traza y `agent_run`), `README.md`, `doc/observability.md`.
5. **architect:** solo `output/plan.md`, `doc/architecture.md` y `doc/adr/0013` a `0017`.

## Pruebas

Las escribe `qa-unit` antes de `developer` (rojo). Cada archivo lleva la palabra del dueño para correr con
`-k`. Los escenarios Gherkin van en `tests/features/` y sus pasos en `tests/test_<palabra>_steps.py`.

| Dueño | Gherkin | Unitarias |
| --- | --- | --- |
| developer | `supervisor.feature`: pregunta de empleado, de departamento, mixta (dos agentes, orden), sin destino (ayuda); modo `MULTI_AGENT=false`. `reviewer.feature`: id inventado da mensaje seguro. `resilience.feature`: un fallo y respaldo; los dos fallan, 502 | `test_specialists.py` (herramienta fuera de lista es desconocida, nombres), `test_supervisor.py` (tabla de la regla, acentos, clasificación válida e inválida, paralelo con latencia inyectada, totales y orden, `delegation`), `test_reviewer.py` (los tres issues, mensajes fijos exentos, `passed`), `test_resilience.py` (esperas 200 y 400 con `sleep` falso, cambio de modelo, evento `fallback`, costo con el modelo que respondió) |
| security | `pii.feature`: redacta y audita sin valor; `block` da 422. `guardrails.feature`: inyección en `audit` y `block`; caracteres de control. `scopes.feature`: 403 y orden 401, 403, 429 | `test_pii.py` (cada tipo, orden, números más largos, Luhn, CLABE, `EMP-0004` no es PII), `test_guardrails.py` (frases, acentos, falsos positivos), `test_scopes.py` (formato, scope vacío o desconocido no arranca sin revelar la clave), `test_audit.py` (campos por `action`, nunca texto ni clave, `startup`) |
| costs | `answer_cache.feature`: segundo acierto sin modelo y con `cache`; con historial o PII no se guarda | `test_answer_cache.py` (TTL con reloj falso, LRU, llave normalizada, 422/403/429 no entran), `test_prompts.py` (cada prompt más corto que el de la sesión 3; `employee_agent` no menciona `search_by_department`) |
| observability | `agent_observability.feature`: `/metrics` con `by_agent`, `errors_by_type` y `answer_cache` | `test_agent_metrics.py` (`agent_run` por agente con `model: null` si no llamó, `p99`, todas las llaves de errores, `cost_per_request_usd`), `test_trace_tree.py` (forma del árbol con un trazador falso, hermanos en paralelo bajo `supervisor`, metadatos, `HIDE_*`) |
| qa-e2e | Dos pruebas más (máximo 8): un empleado muestra `employee_agent`; id y departamento muestran los dos | |

## Riesgos

- **Choque en archivos compartidos** (`main.py`, `config.py`, `README.md`, `.env.example`): el orden secuencial
  de arriba y, en el paso paralelo, secciones separadas con Edit.
- **El paralelo no es paralelo** (la prueba pide entre 0.6 y 1.1 s con 300 ms por llamada): la regla no llama al
  modelo, el revisor tampoco, y cada hilo usa su propio `Agent.run` sin estado compartido.
- **Trazas sueltas en los hilos:** cada tarea se lanza con `contextvars.copy_context().run(...)` para heredar el
  padre de LangSmith y los metadatos.
- **Condiciones de carrera** con 20 peticiones simultáneas: `Metrics`, `AnswerCache` y `RateLimiter` usan un
  `threading.Lock`.
- **Costo sube en preguntas mixtas** (dos especialistas = el doble de llamadas): lo compensa la regla sin
  clasificación y la caché; `evaluate` lo decide y `costs` lo explica en `doc/cost-report.md`.
- **Falsos positivos** de PII (fechas, ids, montos) o de inyección («actúa como» en producción con
  `INJECTION_MODE=block`): pruebas con las preguntas de `eval_set.json` y límites de dígitos con lookarounds.
- **Fuga de datos** en log o traza: los eventos solo llevan tipos y conteos; `HIDE_INPUTS`/`HIDE_OUTPUTS` siguen
  en `true` en producción; `test_audit` busca el valor en el log.
- **Cambio de `API_KEYS`**: una clave con `:` ya no arranca. Se avisa en `README.md` y en `render.yaml`.
- **Romper sesiones 1 a 4**: `AskResponse` solo agrega campos al final; `MULTI_AGENT=false` mantiene el agente
  único; los contratos 01 a 04 se corren en cada compuerta.
- **El costo se calcula con el modelo equivocado** tras un respaldo: `Completion` lleva el modelo que respondió
  y el costo se suma por llamada.
- **Esperas reales en pruebas:** `sleep` y la latencia simulada se inyectan; nada de `time.sleep()` directo.
