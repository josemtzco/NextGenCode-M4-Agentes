# HR Assistant

Asistente de Recursos Humanos que responde preguntas sobre empleados desde una página web.
Es una API FastAPI sin estado con un supervisor y dos especialistas (o, con `MULTI_AGENT=false`,
un solo agente), cada uno con un bucle con tope y herramientas de solo lectura (`get_employee` y
`search_by_department`) sobre `data/employees.json`. Puede usar un
modelo simulado y determinista (`MODEL_PROVIDER=fake`, por omisión) o el modelo real de
Cloudflare Workers AI a través de AI Gateway (`MODEL_PROVIDER=gateway`).

Cada petición se puede rastrear: lleva un `request_id`, deja eventos en un log JSON y suma a las
métricas del proceso. Opcionalmente, deja trazas en LangSmith. Cada respuesta dice qué modelo la
dio y cuánto costó.

## Cómo correrlo

Desde esta carpeta (`product/`):

```bash
pip install -r requirements.txt
cp .env.example .env   # ajusta las variables
uvicorn app.main:app --port 8000 --env-file .env
```

La aplicación lee la configuración solo de las variables de entorno (`os.environ`), no del
archivo `.env`. Es `--env-file .env` lo que hace que uvicorn cargue ese archivo en el entorno
antes de arrancar; sin esa opción, lo que pongas en `.env` no se aplica.

Pon al menos una entrada en `API_KEYS` dentro de `.env`, por ejemplo
`API_KEYS=local:mi-clave-local`. Sin `API_KEYS` el producto arranca en desarrollo, pero toda
pregunta a `/ask` y toda consulta a `/metrics` responden `401`.

Abre `http://127.0.0.1:8000/` para usar la página y escribe la clave (la parte después del
primer `:`, `mi-clave-local` en el ejemplo, sin los scopes) en el campo de clave. Para correr las pruebas (nunca salen a la
red: el modelo real se prueba con `httpx.MockTransport`):

```bash
pytest tests --cov=app
```

### Modelo real

Con `MODEL_PROVIDER=gateway` el producto llama a
`https://gateway.ai.cloudflare.com/v1/{CF_ACCOUNT_ID}/{CF_GATEWAY_ID}/workers-ai/v1/chat/completions`
con `Authorization: Bearer {CF_API_TOKEN}`. Las tres variables `CF_*` son obligatorias: si falta
alguna, la aplicación no arranca. El token es secreto: no aparece en el log, en los errores, en las
trazas ni en `repr` de la configuración. Si el gateway falla (red, tiempo agotado de 30 s, estado
distinto de 2xx o cuerpo sin `choices`/`usage`), `/ask` responde
`502 {"detail": "model unavailable", "request_id": ...}`.

Los gateways nuevos de Cloudflare son autenticados: exigen, además del token de la API, un token
del propio gateway. Ponlo en `CF_AIG_TOKEN` y cada llamada llevará también
`cf-aig-authorization: Bearer {CF_AIG_TOKEN}`. Es opcional (vacía, no se manda ese encabezado)
y secreta como `CF_API_TOKEN`: no aparece en el log, en los errores ni en `repr`.

## API

| Método y ruta | Clave | Qué hace |
| --- | --- | --- |
| `GET /` | No | La página web; pide la clave y muestra el `request_id` de cada respuesta |
| `GET /health` | No | `{"status": "ok", "pid": ...}` |
| `GET /docs` | No | Documentación OpenAPI |
| `POST /ask` | Sí, con scope `ask` | Cuerpo `{"question", "history"}`; responde `answer`, `steps`, `tools_used`, `input_tokens`, `output_tokens`, `request_id`, `model`, `route`, `cached_calls`, `cost_usd`, `agents_used`, `supervisor_route` y `review` |
| `GET /metrics` | Sí, con scope `metrics` | Métricas de este proceso: `pid`, `requests`, `error_rate`, `latency_ms` (`p50`, `p95`, `p99`), `tokens`, `cost_usd` acumulado, `slo`, `by_agent`, `errors_by_type`, `cost_per_request_usd`, `answer_cache` y `pii_detections` |

## Multi-agente

Con `MULTI_AGENT=true` (por omisión) responde un **supervisor** con dos especialistas de una
sola herramienta: `employee_agent` (`get_employee`) y `department_agent`
(`search_by_department`). Si el modelo pide una herramienta fuera de la lista de su agente, se
trata como desconocida y no se ejecuta.

- **Regla primero.** Un id `EMP-\d{4}` sin departamento va a `employee_agent`
  (`supervisor_route: "rule:employees"`); un departamento conocido sin id, a `department_agent`
  (`rule:departments`); los dos, a los dos en paralelo (`rule:both`). Solo si no hay ninguno, el
  supervisor llama a `MODEL_SMALL` con `Clasifica la pregunta: ` (`llm:<destino>`); con `none`
  responde el mensaje de ayuda sin especialistas.
- **Paralelo.** Los dos especialistas corren con `ThreadPoolExecutor` y heredan el contexto de la
  traza. La respuesta une las dos (empleados primero) con un salto de línea; pasos,
  herramientas, tokens y costo se suman. Cada delegación deja un `audit` con
  `action: "delegation"`.
- **Revisor determinista.** Antes de responder: vacía → `empty`; más de `MAX_ANSWER_CHARS` → se
  recorta (`truncated`); un `EMP-\d{4}` que no está en la pregunta ni en una herramienta →
  `ungrounded_id`. Con `empty` o `ungrounded_id` la respuesta se cambia por un mensaje seguro y
  queda un `audit` `guardrail_blocked`. El resultado va en `review: {"passed", "issues"}`.
- **Reintentos y respaldo.** Ante `ModelUnavailable` se reintenta hasta `MODEL_RETRIES` veces,
  esperando `RETRY_BACKOFF_MS * 2 ** (n - 1)` ms; después se pasa al otro modelo
  (`MODEL_SMALL` y `MODEL_LARGE`) con el evento `fallback`. Si los dos fallan, `502`. Cada llamada
  se cobra con el precio del modelo que respondió.
- **Agente único.** Con `MULTI_AGENT=false` responde el agente de la sesión 4 con las dos
  herramientas (`agents_used: ["agent"]`, `supervisor_route: "single"`). El revisor aplica igual.
- **La página** muestra en cada respuesta los agentes que participaron
  (`data-testid="agents"`).

## Acceso y límite de peticiones

- **Una clave por cliente.** Cada entrada de `API_KEYS` es `cliente:clave` o
  `cliente:clave:scopes`, separadas por comas (`web:<clave>,monitor:<clave>:metrics`). Desde el
  reto **la clave ya no puede llevar `:`**: si una clave tuya lo tiene, cámbiala antes de
  actualizar. Las rutas con clave exigen el encabezado `X-API-Key`; sin clave o con una inválida
  responden `401 {"detail": "invalid or missing API key"}` sin leer el cuerpo. Las claves se
  comparan con `hmac.compare_digest`.
- **Scopes.** Se separan con `+` y los únicos válidos son `ask` y `metrics`
  (`admin:<clave>:ask+metrics`). Sin scopes, la entrada vale `ask`. `POST /ask` exige `ask` y
  `GET /metrics` exige `metrics`; con una clave válida a la que le falta el scope, la respuesta es
  `403 {"detail": "forbidden"}`. Un scope vacío o desconocido impide arrancar. El orden de las
  revisiones es 401, después 403 y después 429.
- **La clave nunca se escribe**: ni en el log, ni en la traza, ni en un error, ni en `repr` de la
  configuración. El log y la traza llevan solo el nombre del cliente (`client`). Si `API_KEYS` está
  mal formada, el producto no arranca y el error dice qué entrada falla y su largo, nunca su valor.
- **Límite por cliente.** Más de `RATE_LIMIT_PER_MINUTE` peticiones en 60 segundos dan
  `429 {"detail": "rate limit exceeded"}` con `Retry-After` (segundos que faltan). Las rechazadas no
  cuentan. `/metrics` gasta el mismo cupo, así que un monitor debe tener su propia entrada en
  `API_KEYS`. El límite es por proceso, como las métricas.
- **La página** guarda la clave en `sessionStorage` (se borra al cerrar la pestaña) y la manda en
  `X-API-Key`. Con `401` muestra «Clave inválida»; con `429`, «Demasiadas preguntas; espera N
  segundos».

## Seguridad

Antes de la caché y de cualquier modelo (incluida la regla del supervisor), la pregunta y cada
mensaje del historial pasan por tres revisiones en código, sin modelo:

1. **Caracteres de control.** Se quitan los de las categorías Unicode `Cc` y `Cf` (por ejemplo,
   los de ancho cero), salvo `\n` y `\t`. Si la pregunta queda vacía: `422`.
2. **Datos personales (PII).** Se detectan correo, teléfono de México, CURP, RFC, NSS, tarjeta
   (con Luhn) y CLABE (con su dígito de control), y se reemplazan por su etiqueta (`[EMAIL]`,
   `[TELEFONO]`, `[CURP]`, `[RFC]`, `[NSS]`, `[TARJETA]`, `[CLABE]`). Un id `EMP-0004` nunca es
   PII. Con `PII_MODE=redact` (por omisión) la petición sigue; con `PII_MODE=block`, una entrada
   con PII responde `422 {"detail": "personal data not allowed"}`. Una pregunta con PII nunca se
   guarda en la caché de respuestas.
3. **Inyección de instrucciones.** Una heurística busca frases como «ignora las instrucciones»,
   «you are now» o «modo desarrollador», sin distinguir acentos ni mayúsculas. Con
   `INJECTION_MODE=audit` (por omisión) solo se audita; con `block`, la respuesta es
   `422 {"detail": "request blocked by guardrail"}`.

La respuesta final se redacta siempre, después del revisor; si tenía PII, `review` lleva el issue
`pii_redacted`.

**Auditoría.** Todos los eventos `audit` llevan `action` y `client` (`null` si no se conoce):
`startup`, `auth_failed`, `forbidden`, `rate_limited`, `tool_call`, `delegation`, `pii_detected`
(`where`, `types` y `count`) y `guardrail_blocked` (`guardrail`, `enforced` y `reason`). Nunca
llevan una clave, el texto de la pregunta, el de la respuesta ni un valor de PII. Las amenazas, la
matriz de mínimo privilegio y el manejo de secretos están en `doc/security.md`.

## Compliance en producción

Con `ENVIRONMENT=production` el producto **se niega a arrancar** si `MODEL_PROVIDER=fake`, si
`API_KEYS` está vacía o tiene una clave de menos de 16 caracteres, o si las trazas están encendidas
y `HIDE_INPUTS` o `HIDE_OUTPUTS` no valen `true`. Un `ENVIRONMENT` distinto de `development` o
`production` también impide arrancar. Las reglas, dónde están en el código y qué prueba las
comprueba están en `doc/compliance-checklist.md`.

## Costos

Cada palanca se mide con `verification evaluate` (si baja la calidad, no se usa). Las cuatro de
la sesión 3:

1. **Enrutamiento** (`ROUTING`): una regla en código elige `MODEL_LARGE` si el enrutamiento está
   apagado (`route="routing_disabled"`), si la pregunta pasa de `ROUTER_MAX_CHARS` caracteres
   (`long_question`) o si contiene compara, resume, explica, por qué, analiza o todos, sin
   importar mayúsculas ni acentos (`keyword:<palabra>`). Si no, usa `MODEL_SMALL` (`simple`).
2. **Ventana de historial** (`HISTORY_WINDOW`): al modelo solo van los últimos mensajes del
   historial del cliente. La pregunta actual y los mensajes de las herramientas nunca se recortan.
3. **Tope de salida** (`MODEL_MAX_TOKENS`): se manda como `max_tokens` en cada llamada.
4. **Caché de AI Gateway** (`CACHE_TTL_SECONDS`): con un valor mayor que 0 se manda el
   encabezado `cf-aig-cache-ttl`. Si el gateway responde `cf-aig-cache-status: HIT`, la llamada
   cuenta en `cached_calls` y no cuesta.

Desde el reto hay tres palancas más:

5. **Despacho por regla**: el supervisor decide con una regla en código (id `EMP-\d{4}`,
   departamento conocido o los dos) y solo llama a `MODEL_SMALL` para clasificar si la regla no
   decide (`supervisor_route` empieza con `rule:` o con `llm:`).
6. **Un prompt por papel** (`app/prompts.py`): con `MODEL_PROVIDER=gateway`, cada especialista
   manda un prompt de sistema que solo describe su herramienta, y el supervisor uno corto para
   clasificar. Todos son más cortos que el prompt único de la sesión 3, que sigue usando el agente
   único (`MULTI_AGENT=false`).
7. **Caché de respuestas** (`ANSWER_CACHE_TTL_SECONDS`, `ANSWER_CACHE_SIZE`): LRU con TTL en la
   memoria del proceso. La llave es la pregunta sin espacios a los lados, con los espacios
   colapsados y sin distinguir mayúsculas. Solo guarda preguntas sin historial y sin datos
   personales cuya revisión pasó (`review.passed`); una petición rechazada nunca entra. Un
   acierto no llama a ningún modelo: repite `answer`, `tools_used`, `model`, `route`,
   `agents_used` y `review`, con `steps`, tokens, `cached_calls` y `cost_usd` en 0 y
   `supervisor_route: "cache"`. Cada réplica tiene su propia caché y se vacía al reiniciar.

Qué ahorra, qué arriesga y cómo se mide cada palanca está en `doc/cost-report.md`; las cifras
reales las escribe `verification evaluate` en `output/cost-report.json`.

`cost_usd` se calcula con los precios de `PRICES_PATH` (USD por millón de tokens) y el modelo que
respondió cada llamada. Con `MODEL_PROVIDER=fake` hay dos modelos simulados que se llaman como
`MODEL_SMALL` y `MODEL_LARGE`: responden igual, pero cuestan según el precio de su nombre, así
que las palancas se miden sin red ni cuota. Los precios cambian: revisa
`data/model_prices.json` contra la página de precios de Workers AI antes de usarlos.

## Observabilidad

- **Id por petición**: si el cliente manda `X-Request-ID` (hasta 128 caracteres imprimibles), se
  usa ese; si no, se genera un UUID. Toda respuesta lo devuelve en el encabezado `X-Request-ID`.
- **Log JSON** en la salida estándar, una línea por evento, con `ts`, `service`, `event` y
  `request_id`. `request`, `agent_run` y `audit` llevan además `client` (`null` en rutas públicas
  y en `401`). Eventos: `request`, `agent_run`, `audit`, `fallback` y `error` (solo el tipo de
  error). Ninguno lleva la pregunta, la respuesta, una clave ni un dato personal.
- **Un `agent_run` por agente**: cada agente que participó (`supervisor`, cada especialista y
  `reviewer`, o `agent` en el modo de un solo agente) deja uno con `agent`, `steps`, `tools`,
  tokens, `cost_usd`, `latency_ms`, `stopped`, `client` y `model` (`null` si no llamó al
  modelo). El resumen de la petición es el `agent_run` con `agent: "ask"`, con los campos de la
  sesión 3 (`question_chars`, `history_messages`, `model`, `route`, `cached_calls`, `cost_usd`).
- **Errores**: un fallo interno responde `500 {"detail": "internal error", "request_id": ...}`;
  un fallo del modelo real, `502 {"detail": "model unavailable", "request_id": ...}`.
- **Métricas**: en memoria y por proceso; `slo.met` es `true` si el p95 está por debajo de
  `SLO_P95_MS`. Desde el reto, `/metrics` agrega `latency_ms.p99`, `by_agent` (corridas,
  errores, costo y p50/p95 de cada agente), `errors_by_type` (siempre con sus ocho llaves),
  `cost_per_request_usd`, `answer_cache` y `pii_detections` (conteo por tipo, nunca valores).
- **Trazas**: con `LANGSMITH_TRACING=true` y `LANGSMITH_API_KEY` en el entorno, cada `POST /ask`
  es un árbol en LangSmith: `ask` > `supervisor` > especialistas (hermanos si corren en
  paralelo) > `llm` y herramientas, y `reviewer` bajo `ask`. Cada nodo lleva `request_id`,
  `client` y `agent` en sus metadatos; `ask` y los agentes, también `cost_usd`. Sin la clave, no
  se intenta ninguna conexión.

Cómo responder «¿qué pasó con la petición X?», el catálogo de eventos y de métricas y cómo
encender LangSmith en Render están en `doc/observability.md`.

## Variables de entorno

Todas están en `.env.example`, sin valores secretos.

| Variable | Por omisión | Para qué |
| --- | --- | --- |
| `MODEL_PROVIDER` | `fake` | Qué modelo usar: `fake` o `gateway` |
| `AGENT_MAX_STEPS` | `3` | Tope de vueltas del bucle del agente |
| `MAX_QUESTION_CHARS` | `2000` | Largo máximo de la pregunta |
| `EMPLOYEES_PATH` | `data/employees.json` | Archivo de empleados |
| `SERVICE_NAME` | `hr-assistant` | Campo `service` del log |
| `SLO_P95_MS` | `2000` | Meta de latencia p95 en milisegundos |
| `LANGSMITH_TRACING` | `false` | Enciende las trazas (`true` o `false`) |
| `LANGSMITH_API_KEY` | (sin valor) | Clave de LangSmith; se lee del entorno y nunca se escribe en el log |
| `HIDE_INPUTS` | `true` | No mandar a LangSmith las entradas (preguntas) |
| `HIDE_OUTPUTS` | `true` | No mandar a LangSmith las salidas (respuestas) |
| `CF_ACCOUNT_ID` | (sin valor) | Cuenta de Cloudflare |
| `CF_GATEWAY_ID` | `default` | Id del AI Gateway |
| `CF_API_TOKEN` | (sin valor) | Token de Cloudflare; secreto |
| `CF_AIG_TOKEN` | (sin valor) | Token del gateway autenticado (los gateways nuevos lo exigen); secreto y opcional |
| `MODEL_SMALL` | `@cf/meta/llama-3.1-8b-instruct-fast` | Modelo barato |
| `MODEL_LARGE` | `@cf/meta/llama-3.3-70b-instruct-fp8-fast` | Modelo capaz |
| `ROUTING` | `true` | Enrutamiento por pregunta |
| `ROUTER_MAX_CHARS` | `80` | Preguntas más largas van al modelo capaz |
| `HISTORY_WINDOW` | `6` | Mensajes de historial que se mandan (0: ninguno) |
| `MODEL_MAX_TOKENS` | `300` | Tope de tokens de salida |
| `MODEL_TEMPERATURE` | `0` | Con 0 las evaluaciones son repetibles |
| `CACHE_TTL_SECONDS` | `0` | Caché del gateway (0: apagada) |
| `PRICES_PATH` | `data/model_prices.json` | Precios por modelo |
| `MAX_HISTORY_MESSAGES` | `100` | Mensajes máximos en `history` (si se pasa: 422) |
| `MAX_MESSAGE_CHARS` | `4000` | Largo máximo de cada mensaje de `history` (si se pasa: 422) |
| `ENVIRONMENT` | `development` | Con `production` se aplican las reglas de compliance |
| `API_KEYS` | (sin valor) | Clientes, claves y scopes, `cliente:clave[:scopes],...` (scopes `ask` y `metrics`, unidos con `+`; sin scopes vale `ask`); secreto |
| `RATE_LIMIT_PER_MINUTE` | `30` | Peticiones por cliente por minuto (si se pasa: 429) |
| `MULTI_AGENT` | `true` | Supervisor y especialistas; con `false`, el agente único de la sesión 4 |
| `MODEL_RETRIES` | `2` | Reintentos por modelo antes de pasar al de respaldo (de 0 a 5) |
| `RETRY_BACKOFF_MS` | `200` | Espera base de los reintentos, que se duplica en cada uno |
| `MAX_ANSWER_CHARS` | `1500` | Tope de largo de la respuesta (revisor) |
| `FAKE_LATENCY_MS` | `0` | Latencia de cada llamada del modelo simulado |
| `ANSWER_CACHE_TTL_SECONDS` | `0` | Caché de respuestas en el proceso (0: apagada) |
| `ANSWER_CACHE_SIZE` | `256` | Respuestas que guarda la caché (mayor que 0) |
| `PII_MODE` | `redact` | Datos personales en la entrada: `redact` (se reemplazan y sigue) o `block` (422) |
| `INJECTION_MODE` | `audit` | Inyección de instrucciones: `audit` (se audita y sigue) o `block` (422) |

Un valor inválido (por ejemplo `AGENT_MAX_STEPS=0`, `HISTORY_WINDOW=-1`,
`MODEL_TEMPERATURE=hot`, un `PRICES_PATH` que no existe, un `MODEL_SMALL` sin precio,
`ENVIRONMENT=prod` o `RATE_LIMIT_PER_MINUTE=0`) impide arrancar, con un mensaje que nombra la
variable.

## Contenedor y publicación

### Imagen Docker

El `Dockerfile` parte de `python:3.12-slim`, instala `requirements.txt`, corre como un usuario
sin privilegios (`appuser`, uid 10001) y arranca uvicorn en `0.0.0.0` con el puerto de `PORT`
(8000 si no está definida). `.dockerignore` deja fuera de la imagen `.env`, las pruebas
(`tests/`, `e2e/`), `scripts/`, `.github/`, `render.yaml` y las cachés: ningún secreto entra en
la imagen. Desde `product/`:

```bash
docker build -t hr-assistant .
docker run --rm -p 8000:8000 --env-file .env hr-assistant
```

La configuración se pasa al correr el contenedor (`--env-file` o `-e`), nunca al construirlo.

### Docker Compose

`docker-compose.yml` define el servicio `hr-assistant`: construye la imagen con el
`Dockerfile`, publica el puerto `8000` y comprueba la salud contra `/health` cada 10
segundos. Si no se definen, usa `MODEL_PROVIDER=fake` y `ENVIRONMENT=development`, así que
corre sin red ni cuota. `API_KEYS` se toma del entorno de quien lo levanta (o del `.env` de
esta carpeta, que Compose lee y git ignora); el archivo no tiene ningún secreto. Desde
`product/`:

```bash
export API_KEYS=local:mi-clave-local   # o ponla en .env
docker compose up --build
```

Abre `http://127.0.0.1:8000/` y escribe `mi-clave-local` en el campo de clave.
`docker compose ps` muestra el servicio como `healthy` cuando `/health` responde. Para
detenerlo, `Ctrl+C` y después `docker compose down`. Con `MODEL_PROVIDER=gateway`, las
variables `CF_*` también se toman del entorno.

### Prueba de carga

`scripts/load_test.py` manda preguntas a `POST /ask` en paralelo con `httpx` y `asyncio`. La
clave se lee solo de la variable `LOAD_API_KEY` (nunca de un argumento) y nunca se imprime ni
se escribe en el reporte:

```bash
LOAD_API_KEY=mi-clave-local python scripts/load_test.py http://127.0.0.1:8000
LOAD_API_KEY=<clave> python scripts/load_test.py https://<servicio>.onrender.com \
  --requests 50 --concurrency 5 --out load-report.json
```

| Opción | Por omisión | Para qué |
| --- | --- | --- |
| `--requests` | `50` | Peticiones que se mandan |
| `--concurrency` | `5` | Peticiones en vuelo al mismo tiempo |
| `--out` | `load-report.json` | Archivo del reporte JSON |

El reporte lleva `url`, `requests`, `concurrency`, `status_counts`, `ok`, `rate_limited`
(429), `server_errors` (5xx), `transport_errors`, `latency_ms` (`p50`, `p95` y `max`),
`duration_s` y `rps`. El script imprime un resumen y termina con 0 solo si no hubo 5xx ni
errores de red; un 429 no es una falla, es el límite protegiendo al servicio. Para medir
sin 429, usa una clave cuyo cliente tenga cupo: el límite es de `RATE_LIMIT_PER_MINUTE`
peticiones por minuto por cliente (30 por omisión), así que contra Render 50 peticiones de
un mismo cliente dan algunos 429. Termina con 2 si falta `LOAD_API_KEY` o la URL no empieza
con `http://` o `https://`.

### Integración continua

`.github/workflows/ci.yml` corre en cada `push` y `pull_request`. Primero corren en
paralelo dos trabajos de seguridad; después, cuatro trabajos encadenados. Si uno falla, los
siguientes no corren:

- **secrets**: `gitleaks` revisa todo el historial de git (`fetch-depth: 0`) en busca de
  claves o tokens escritos por error.
- **pip-audit**: `pip-audit -r requirements.txt` busca vulnerabilidades conocidas en las
  dependencias.

1. **style** (necesita `secrets` y `pip-audit`): `pylint` sobre `app` y `tests` con 88
   columnas y nota mínima 10.
2. **unit**: `pytest tests` con cobertura de 80 % o más.
3. **e2e**: arranca el producto con `MODEL_PROVIDER=fake` y una clave de ejemplo que solo sirve
   en CI, espera a que `/health` responda y corre las pruebas de Playwright de `e2e/` con
   Chromium.
4. **docker**: construye la imagen con `docker build`.

### Publicación en Render

1. En Render, crea un **Blueprint** apuntando al repositorio. Render lee `render.yaml`: un
   servicio web `hr-assistant`, `runtime: docker`, plan `free`, comprobación de salud en
   `/health`.
2. `render.yaml` fija `ENVIRONMENT=production`, `MODEL_PROVIDER=gateway`, `HIDE_INPUTS=true` y
   `HIDE_OUTPUTS=true`, de modo que se aplican las reglas de compliance en producción. Fija
   también los valores de producción del reto: `MULTI_AGENT=true`, `PII_MODE=redact`,
   `INJECTION_MODE=block`, `ANSWER_CACHE_TTL_SECONDS=300`, `ANSWER_CACHE_SIZE=256` y
   `MODEL_RETRIES=2`.
3. Al crear el Blueprint, Render pide el valor de los secretos marcados con `sync: false`:
   `API_KEYS`, `CF_ACCOUNT_ID` y `CF_API_TOKEN`. Se cargan en Render > Environment y nunca se
   escriben en el repositorio. En producción cada clave de `API_KEYS` debe tener 16 caracteres o
   más.
4. `CF_AIG_TOKEN` (si el gateway es autenticado) y `LANGSMITH_API_KEY` (si se encienden las
   trazas) no están en `render.yaml`: si hacen falta, se agregan a mano en Render > Environment.
   Lo mismo vale para `CF_GATEWAY_ID` si tu gateway no se llama `default`. Para encender
   las trazas se agregan `LANGSMITH_API_KEY` y `LANGSMITH_TRACING=true`. Para un monitor de
   métricas se suma a `API_KEYS` una entrada `monitor:<clave>:metrics`, con su propia clave y
   su propio cupo.
5. `autoDeployTrigger: checksPass`: Render publica solo cuando el pipeline de CI pasa entero.

### Prueba de humo

Tras publicar, `scripts/smoke.py` comprueba tres cosas: `GET /health` da `200`, `POST /ask` sin
clave da `401` y `POST /ask` con clave da `200`. La clave se lee solo de la variable
`SMOKE_API_KEY`, nunca de un argumento, y el script nunca la imprime:

```bash
SMOKE_API_KEY=<clave> python scripts/smoke.py https://<servicio>.onrender.com
```

Imprime `[OK]` o `[FAIL]` por comprobación y termina con código 0 si todo pasa, 1 si algo falla o
no se pudo conectar, y 2 si el uso es incorrecto. Espera hasta 90 segundos por petición porque
Render tarda en despertar un servicio dormido.

## Documentación

La arquitectura está en `doc/architecture.md`, las decisiones en `doc/adr/`, las amenazas, el
mínimo privilegio y los secretos en `doc/security.md`, las reglas de producción y de seguridad
en `doc/compliance-checklist.md`, y el log, las métricas y las trazas en
`doc/observability.md`.
