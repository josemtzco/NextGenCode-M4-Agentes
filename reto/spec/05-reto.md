# Reto M4 · Sistema multi-agente en producción

Parte del producto de las sesiones 1 a 4, que ya está en producción en Render. Lo convierte en un sistema
**multi-agente** con mínimo privilegio. Además le suma protección de datos personales, observabilidad por agente
y palancas de costo nuevas.

Todo lo de las sesiones 1 a 4 sigue funcionando: los contratos 01 a 04 siguen en verde.

Cada punto tiene un **dueño** (el agente que lo implementa) y un comportamiento que se puede comprobar. Si un
punto toca código de otro dueño (por ejemplo, el revisor de `developer` recibe la revisión de PII de `security`),
el segundo agrega lo suyo sin romper lo del primero.

## 1. Multi-agente (dueño: `developer`)

1. **Herramientas por agente.** `Agent` recibe `tools=`, la lista de herramientas que puede usar.
   - Si el modelo pide una herramienta que no está en su lista, el agente la trata como una herramienta
     desconocida y no la ejecuta.
   - Por omisión el agente tiene las dos herramientas, así que el agente único de la sesión 4 no cambia.
2. **Especialistas**, cada uno con su nombre, que es el que aparece en la API, el log y la traza:
   - `EmployeeAgent` (`employee_agent`): solo `get_employee`.
   - `DepartmentAgent` (`department_agent`): solo `search_by_department`.
3. **Supervisor** (`supervisor`). Decide quién responde. Primero aplica una regla, sin llamar al modelo, sobre la
   pregunta ya limpia y redactada (punto 2):

   | La pregunta tiene | Delega en | `supervisor_route` |
   | --- | --- | --- |
   | un id `EMP-\d{4}` y ningún departamento conocido | `employee_agent` | `rule:employees` |
   | un departamento conocido y ningún id | `department_agent` | `rule:departments` |
   | los dos | los dos, **en paralelo** | `rule:both` |
   | ninguno de los dos | lo decide el modelo | `llm:<destino>` |

   - Un departamento es «conocido» con el mismo criterio que la regla 3 del modelo simulado: sin acentos y sin
     distinguir mayúsculas.
   - **Solo si la regla no decide**, el supervisor llama al modelo `MODEL_SMALL` con un único mensaje que empieza
     con `Clasifica la pregunta: `. Espera `{"route": "employees" | "departments" | "both" | "none"}`. Cualquier
     otra respuesta vale `none`.
   - Con `none` responde el mensaje de ayuda de la sesión 1 («Pregúntame por un empleado (EMP-0001) o un
     departamento.») sin llamar a ningún especialista.
   - Con `both`, los dos especialistas corren al mismo tiempo con `concurrent.futures.ThreadPoolExecutor`. Cada
     hilo hereda el contexto de la traza (por ejemplo, con `contextvars.copy_context()`).
   - Por cada especialista al que delega, emite un evento `audit` con `action: "delegation"` y `agent`.
   - **Respuesta final:** las respuestas de los especialistas en orden (primero empleados, después departamentos),
     unidas con un salto de línea. No hay otra llamada al modelo para combinarlas.
   - **Totales:** `steps`, `tools_used` (en ese mismo orden), los tokens y `cost_usd` suman los del supervisor, si
     llamó al modelo, y los de cada especialista.
   - `model` y `route` siguen siendo los del enrutador de la sesión 3 sobre la pregunta. Los especialistas usan
     ese modelo.
4. **Revisor determinista** (`reviewer`). Revisa la respuesta final antes de devolverla, sin llamar al modelo:
   - No puede estar vacía (sin contar espacios). Si lo está → issue `empty`.
   - Tiene como máximo `MAX_ANSWER_CHARS` caracteres. Si pasa del tope, se recorta → issue `truncated`.
   - Cada `EMP-\d{4}` que cita la respuesta debe aparecer en la pregunta o en la salida de alguna herramienta de
     esta misma petición. Si no → issue `ungrounded_id`.
   - Con `empty` o `ungrounded_id`, la respuesta se cambia por el mensaje seguro: «No pude verificar la respuesta
     con el directorio. Pregunta por un empleado (su número) o por un departamento.» Además se emite `audit` con
     `action: "guardrail_blocked"`, `guardrail: "reviewer"`, `enforced: true` y `reason` (el issue).
   - Los mensajes fijos del sistema (ayuda, tope de vueltas y mensaje seguro) no pasan por la revisión de ids.
   - El resultado va en `review`: `{"passed": <bool>, "issues": [<issue>, ...]}`. `passed` es `true` solo si no
     hubo ningún issue.
5. **Reintentos y modelo de respaldo.**
   - Si una llamada al modelo lanza `ModelUnavailable`, se reintenta con el mismo modelo hasta `MODEL_RETRIES`
     veces. Antes del intento `n` (desde 1) se espera `RETRY_BACKOFF_MS * 2 ** (n - 1)` ms: 200 y 400 ms por
     omisión. La espera usa una función `sleep` inyectada, para que las pruebas no esperen.
   - Si el modelo sigue fallando, la llamada pasa al otro modelo (`MODEL_SMALL` ↔ `MODEL_LARGE`) con la misma
     política. Al cambiar de modelo se emite el evento de log `fallback` con `agent`, `from_model`, `to_model` y
     `error_type`.
   - Si los dos fallan, la respuesta es `502 {"detail": "model unavailable", "request_id": ...}`, como en la sesión
     3, con su evento `error`.
   - El costo de cada llamada se calcula con el precio del modelo que respondió.
6. **Modo de un solo agente.** `MULTI_AGENT` vale `true` por omisión. Con `false`, el producto responde como en la
   sesión 4: un solo agente con las dos herramientas. Es la línea base de `evaluate`.
   - En ese modo, `agents_used` es `["agent"]` y `supervisor_route` es `single`.
   - El revisor y la seguridad (punto 2) aplican igual.
7. **El modelo simulado cubre los papeles.**
   - **Supervisor:** si el último mensaje empieza con `Clasifica la pregunta: `, responde
     `{"route": ...}` con la tabla del punto 1.3. Si no hay id ni departamento, `none`.
   - **Especialistas:** el modelo simulado de cada especialista solo pide su propia herramienta. Por ejemplo, el de
     `department_agent` ignora los ids, y si no hay departamento responde el mensaje de ayuda.
   - `FAKE_LATENCY_MS` (0 por omisión): cada llamada al modelo simulado tarda esos milisegundos. Sirve para la
     prueba de paralelo y la de carga. En las pruebas unitarias se inyecta la espera.
8. **`AskResponse`** agrega al final, sin cambiar los campos anteriores:
   - `agents_used`: los especialistas que respondieron, en orden. Vacía si el supervisor contestó solo.
   - `supervisor_route`: el texto de la tabla del punto 1.3, `single` o `cache` (punto 3).
   - `review`: el resultado del revisor.
9. **La página** muestra en cada respuesta qué agentes participaron, en un elemento `data-testid="agents"` (por
   ejemplo «Agentes: employee_agent, department_agent»). Se pinta con `textContent`.

## 2. Seguridad (dueño: `security`)

1. **Datos personales (PII)** en `app/pii.py`. Detecta estos tipos y los reemplaza por su etiqueta:

   | Tipo | Ejemplo | Etiqueta |
   | --- | --- | --- |
   | `email` | `ana.lopez@empresa-ejemplo.com` | `[EMAIL]` |
   | `phone` (México: 10 dígitos, con `+52` opcional, espacios, guiones o paréntesis) | `+52 (55) 1234-5678` | `[TELEFONO]` |
   | `curp` (18 caracteres con el formato oficial) | `GODE561231HDFRRN09` | `[CURP]` |
   | `rfc` (persona física, 13; persona moral, 12) | `GODE561231AB1` | `[RFC]` |
   | `nss` (11 dígitos) | `12345678901` | `[NSS]` |
   | `card` (13 a 19 dígitos, con espacios o guiones, que pasan Luhn) | `4111 1111 1111 1111` | `[TARJETA]` |
   | `clabe` (18 dígitos con dígito de control válido) | `002180001234567896` | `[CLABE]` |

   - Se buscan en este orden: `clabe`, `card`, `curp`, `rfc`, `nss`, `phone`, `email`. Los números no se cuentan si
     forman parte de un número más largo. Un id `EMP-0004` nunca es PII.
   - **Entrada:** la pregunta y cada mensaje de `history` se revisan antes de que lleguen a cualquier modelo,
     incluida la regla del supervisor.
   - **Salida:** la respuesta final se revisa después del revisor. Si tiene PII, se redacta y se agrega el issue
     `pii_redacted` a `review`.
   - `PII_MODE=redact` (por omisión): se reemplaza y la petición sigue. `PII_MODE=block`: una entrada con PII
     responde `422 {"detail": "personal data not allowed"}`, sin llamar a ningún modelo. La salida siempre se
     redacta.
   - Cada detección emite `audit` con `action: "pii_detected"`, `where` (`input` u `output`), `types` (lista
     ordenada, sin repetidos) y `count`. **Nunca** el valor ni el texto.
2. **Inyección de instrucciones.** Una heurística en código, sin modelo, busca frases como «ignora las
   instrucciones», «olvida tus instrucciones», «ignore previous instructions», «system prompt», «prompt del
   sistema», «eres ahora», «you are now», «actúa como» o «modo desarrollador». No distingue acentos ni mayúsculas.
   - `INJECTION_MODE=audit` (por omisión): emite `audit` con `action: "guardrail_blocked"`,
     `guardrail: "prompt_injection"` y `enforced: false`, y la petición sigue.
   - `INJECTION_MODE=block`: el mismo evento con `enforced: true`, y la respuesta es
     `422 {"detail": "request blocked by guardrail"}`, sin llamar a ningún modelo.
   - «¿Quién es EMP-0004?» nunca se marca como inyección.
3. **Caracteres de control.** Antes de cualquier otra revisión, se quitan de la pregunta y del historial los
   caracteres de las categorías Unicode `Cc` y `Cf` (por ejemplo, los de ancho cero), salvo `\n` y `\t`. Si la
   pregunta queda vacía → `422`.
4. **Scopes por cliente.** Cada entrada de `API_KEYS` tiene la forma `cliente:clave` o `cliente:clave:scopes`.
   - Los scopes se separan con `+`. Los únicos válidos son `ask` y `metrics`. Ejemplos: `monitor:<clave>:metrics` y
     `admin:<clave>:ask+metrics`.
   - Sin scopes, la entrada vale `ask`. La clave ya no puede llevar `:`.
   - Un scope vacío o desconocido impide arrancar. Como en la sesión 4, el error dice qué entrada falla y su largo,
     nunca su valor.
   - `POST /ask` exige `ask` y `GET /metrics` exige `metrics`. Con una clave válida a la que le falta el scope, la
     respuesta es `403 {"detail": "forbidden"}`.
   - El orden de las revisiones es 401, después 403 y después 429.
5. **Auditoría unificada.** Todos los eventos `audit` llevan `action` y `client` (`null` si no se conoce). Las
   acciones son estas:

   | `action` | Campos propios |
   | --- | --- |
   | `startup` | `environment`, `model_provider`, `multi_agent`, `pii_mode`, `injection_mode`, `clients` (cuántos). `request_id` es `null` |
   | `auth_failed` | `reason` (`missing` o `invalid`) y `path` |
   | `forbidden` | `path` y `scope` (el que faltó) |
   | `rate_limited` | `retry_after` |
   | `tool_call` | `tool`, `args` y `agent` (como en la sesión 2, más el agente) |
   | `delegation` | `agent` |
   | `pii_detected` | `where`, `types` y `count` |
   | `guardrail_blocked` | `guardrail`, `enforced` y `reason` |

   **Nunca** llevan una clave, el texto de la pregunta, el de la respuesta ni un valor de PII.
6. **`doc/security.md`**, con tres secciones:
   - Amenazas: una tabla con la amenaza, el control, dónde está en el código y cómo se comprueba.
   - Matriz de mínimo privilegio: qué herramientas tiene cada agente, qué scopes tiene cada tipo de cliente y qué
     permisos mínimos necesita el token de Cloudflare.
   - Secretos: dónde vive cada uno (Render > Environment o `.env` local), cómo se rota y por qué nunca llega al
     repositorio (`gitleaks` en el CI).

   Agrega también las reglas nuevas a `doc/compliance-checklist.md`.

## 3. Costos (dueño: `costs`)

1. **Despacho por regla.** Lo implementa `developer` (punto 1.3). `costs` mide en el reporte cuántas preguntas se
   resuelven sin la llamada de clasificación.
2. **Un prompt por especialista.** Con `MODEL_PROVIDER=gateway`, cada especialista manda su propio prompt de
   sistema, que solo describe su herramienta, y el supervisor manda uno corto para clasificar. Cada uno es más
   corto que el prompt único de la sesión 3. Por ejemplo, el cuerpo que manda `employee_agent` no menciona
   `search_by_department`.
3. **Caché de respuestas en el proceso** (LRU con TTL).
   - `ANSWER_CACHE_TTL_SECONDS` (0 por omisión: apagada) y `ANSWER_CACHE_SIZE` (256). El TTL se mide con el reloj
     inyectado.
   - Solo se guardan las preguntas **sin historial y sin PII** en la entrada, cuyo `review.passed` es `true`. Una
     petición rechazada (422, 403 o 429) nunca entra.
   - La llave es la pregunta normalizada: sin espacios a los lados, con los espacios repetidos colapsados y sin
     distinguir mayúsculas.
   - Un acierto no llama a ningún modelo. Repite `answer`, `tools_used`, `model`, `route`, `agents_used` y
     `review` de la respuesta original. `steps`, los tokens, `cached_calls` y `cost_usd` valen 0, y
     `supervisor_route` vale `cache`. El `request_id` es el de la petición nueva.
4. **`doc/cost-report.md`**: cada palanca (las de la sesión 3 y las de este punto), qué ahorra, qué arriesga y
   cómo se mide con `verification evaluate`. Las cifras reales no van aquí: salen de `output/cost-report.json`.

## 4. Observabilidad (dueño: `observability`)

1. **Árbol de trazas en LangSmith.** Cada `POST /ask` es un árbol con esta forma:
   - `ask` (raíz)
     - `supervisor`
       - `employee_agent` y `department_agent` (hermanos si corrieron en paralelo)
         - `llm` y las herramientas (`get_employee`, `search_by_department`)
     - `reviewer`

   Cada nodo lleva en sus metadatos `request_id`, `client` y `agent`. Los nodos de agente y la raíz llevan también
   `cost_usd`. `HIDE_INPUTS` y `HIDE_OUTPUTS` se respetan igual que en la sesión 2.
2. **`agent_run` por agente.** Cada agente que participó (`supervisor`, cada especialista y `reviewer`) emite un
   evento `agent_run` con:
   - `agent`, `steps`, `tools`, `input_tokens`, `output_tokens`, `cost_usd`, `latency_ms`, `stopped` y `client`.
   - `model`, que es `null` si el agente no llamó al modelo.

   El resumen de la petición de la sesión 3 se mantiene con todos sus campos, ahora con `agent: "ask"`.
3. **`GET /metrics`** agrega:
   - `latency_ms.p99`, junto a `p50` y `p95`.
   - `by_agent`: por cada agente, `{"runs", "errors", "cost_usd", "latency_ms": {"p50", "p95"}}`.
   - `errors_by_type`: cuántos `auth_failed`, `forbidden`, `rate_limited`, `validation` (422),
     `guardrail_blocked`, `model_fallback`, `model_unavailable` (502) e `internal` (500). Lleva todas las llaves,
     aunque valgan 0.
   - `cost_per_request_usd`: costo acumulado entre las respuestas `200` de `/ask` (0 si no hay).
   - `answer_cache`: `{"hits", "misses", "size", "hit_rate"}`.
   - `pii_detections`: cuántas detecciones hubo de cada tipo, por ejemplo `{"email": 2}`.
4. **`doc/observability.md`**: cómo responder «¿qué pasó con la petición X?» con el log y las trazas, el catálogo
   de eventos y de métricas, el árbol de trazas y cómo encender LangSmith en Render.

## 5. Despliegue (dueño: `deploy`)

1. **`docker-compose.yml`**, con un servicio `hr-assistant`:
   - Se construye con el `Dockerfile`, publica el puerto `8000` y tiene un `healthcheck` contra `/health`.
   - Usa `MODEL_PROVIDER=fake` y `ENVIRONMENT=development` si no se definen.
   - Toma `API_KEYS` del entorno de la persona. Ningún secreto va escrito en el archivo.
2. **`scripts/load_test.py <url>`**, una prueba de carga con `httpx` y `asyncio`.
   - La clave se lee **solo** de la variable `LOAD_API_KEY`, nunca de un argumento, y nunca se imprime.
   - Opciones: `--requests` (50), `--concurrency` (5) y `--out` (`load-report.json`).
   - Escribe un JSON con `url`, `requests`, `concurrency`, `status_counts`, `ok`, `rate_limited` (429),
     `server_errors` (5xx), `transport_errors`, `latency_ms` (`p50`, `p95` y `max`), `duration_s` y `rps`.
   - Imprime un resumen y termina con 0 solo si no hubo 5xx ni errores de red.
3. **CI.** Dos trabajos nuevos, que corren primero y en paralelo:
   - `secrets`: `gitleaks/gitleaks-action@v2`, con el historial completo (`fetch-depth: 0`).
   - `pip-audit`: `pip-audit -r requirements.txt`.

   `style` pasa a necesitar los dos (`needs: [secrets, pip-audit]`). El resto de la cadena no cambia.
4. **`render.yaml`** agrega las variables nuevas que no son secretas, con sus valores de producción:
   `MULTI_AGENT=true`, `PII_MODE=redact`, `INJECTION_MODE=block`, `ANSWER_CACHE_TTL_SECONDS=300`,
   `ANSWER_CACHE_SIZE=256` y `MODEL_RETRIES=2`. Un comentario recuerda lo que la persona agrega en
   Render > Environment: `monitor:<clave>:metrics` en `API_KEYS`, `LANGSMITH_API_KEY` y `LANGSMITH_TRACING=true`.
5. En `README.md`, cómo levantarlo con `docker compose up` y cómo correr la prueba de carga.

## 6. Arquitectura (dueño: `architect`)

1. **`doc/architecture.md`**, con diagramas Mermaid:
   - Componentes: supervisor, especialistas, revisor, PII y guardrails, caché, modelos y trazas.
   - Secuencia de una pregunta `rule:both`, con los dos especialistas en paralelo.
   - Despliegue: GitHub Actions → Render, con Cloudflare AI Gateway y LangSmith.
2. **ADR 0013 a 0017** en `doc/adr/`:
   - `0013-supervisor-and-specialists.md`
   - `0014-deterministic-reviewer.md`
   - `0015-retries-and-model-fallback.md`
   - `0016-pii-guardrails-and-scopes.md`
   - `0017-answer-cache.md`

## Configuración nueva

| Variable | Por omisión | Para qué |
| --- | --- | --- |
| `MULTI_AGENT` | `true` | Supervisor y especialistas; con `false`, el agente único de la sesión 4 |
| `MODEL_RETRIES` | `2` | Reintentos por modelo antes de pasar al de respaldo (de 0 a 5) |
| `RETRY_BACKOFF_MS` | `200` | Espera base de los reintentos, que se duplica en cada uno |
| `MAX_ANSWER_CHARS` | `1500` | Tope de largo de la respuesta (revisor) |
| `FAKE_LATENCY_MS` | `0` | Latencia de cada llamada del modelo simulado |
| `PII_MODE` | `redact` | `redact` o `block` |
| `INJECTION_MODE` | `audit` | `audit` o `block` |
| `ANSWER_CACHE_TTL_SECONDS` | `0` | Caché de respuestas (0: apagada) |
| `ANSWER_CACHE_SIZE` | `256` | Respuestas que guarda la caché |

Un valor inválido impide arrancar, con un mensaje claro. Todas van en `.env.example`. Cada dueño agrega las suyas.

## Pruebas (las escriben `qa-unit` y `qa-e2e`)

- `qa-unit` nombra los archivos por dueño, para que cada agente corra las suyas con
  `uv run python -m verification unit -k <palabra>`:
  - `developer`: `test_supervisor*`, `test_specialists*`, `test_reviewer*`, `test_resilience*`.
  - `security`: `test_pii*`, `test_guardrails*`, `test_scopes*`, `test_audit*`.
  - `costs`: `test_answer_cache*`, `test_prompts*`.
  - `observability`: `test_agent_metrics*`, `test_trace_tree*`.
- `qa-e2e` agrega dos pruebas de punta a punta, sin pasar de 8 en total:
  - Una pregunta por un empleado muestra `employee_agent` en `data-testid="agents"`.
  - Una pregunta con id y departamento muestra los dos agentes.

## Cómo se comprueba

- `verification unit`, `contract` (01 a 05), `qa` y `e2e`, como en la sesión 4.
- `verification evaluate` compara la línea base (`MULTI_AGENT=false`, `ROUTING=false`, `HISTORY_WINDOW=1000` y sin
  caché) contra la configuración optimizada (la de por omisión, con `ANSWER_CACHE_TTL_SECONDS=300`).
  - Pasa solo si la calidad no baja y el costo sí.
  - Escribe `output/cost-report.json` e imprime una tabla Markdown.
- `verification load` arranca el producto y manda dos ráfagas. Escribe `output/load-report.json`.
  - **Normal:** sin 5xx, sin 429 y con un p95 por debajo de `SLO_P95_MS`.
  - **Abuso:** recibe 429 y ningún 5xx.
- La salida de cada compuerta queda en `output/gates/<paso>.txt`.
- Una persona aprueba la publicación. Después, `verification production <url>` corre contra Render y
  `scripts/load_test.py` corre contra Render sin ningún 5xx.
