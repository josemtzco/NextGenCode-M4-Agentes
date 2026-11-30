# HR Assistant

Asistente de Recursos Humanos que responde preguntas sobre empleados desde una página web.
Es una API FastAPI sin estado con un solo agente, un bucle con tope y dos herramientas de solo
lectura (`get_employee` y `search_by_department`) sobre `data/employees.json`. Puede usar un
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

Abre `http://127.0.0.1:8000/` para usar la página y escribe la clave (la parte después de `:`,
`mi-clave-local` en el ejemplo) en el campo de clave. Para correr las pruebas (nunca salen a la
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
| `POST /ask` | Sí | Cuerpo `{"question", "history"}`; responde `answer`, `steps`, `tools_used`, `input_tokens`, `output_tokens`, `request_id`, `model`, `route`, `cached_calls` y `cost_usd` |
| `GET /metrics` | Sí | Métricas de este proceso: `pid`, `requests`, `error_rate`, `latency_ms` (`p50`, `p95`), `tokens`, `cost_usd` acumulado y `slo` |

## Acceso y límite de peticiones

- **Una clave por cliente.** `API_KEYS` tiene la forma `cliente:clave,cliente2:clave2` (se parte
  en el primer `:`, así la clave puede contener `:`). Las rutas con clave exigen el encabezado
  `X-API-Key`; sin clave o con una inválida responden `401 {"detail": "invalid or missing API key"}`
  sin leer el cuerpo. Las claves se comparan con `hmac.compare_digest`.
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

## Compliance en producción

Con `ENVIRONMENT=production` el producto **se niega a arrancar** si `MODEL_PROVIDER=fake`, si
`API_KEYS` está vacía o tiene una clave de menos de 16 caracteres, o si las trazas están encendidas
y `HIDE_INPUTS` o `HIDE_OUTPUTS` no valen `true`. Un `ENVIRONMENT` distinto de `development` o
`production` también impide arrancar. Las reglas, dónde están en el código y qué prueba las
comprueba están en `doc/compliance-checklist.md`.

## Costos

Cuatro palancas, cada una medida con `verification evaluate` (si baja la calidad, no se usa):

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

`cost_usd` se calcula con los precios de `PRICES_PATH` (USD por millón de tokens) y el modelo que
eligió el enrutador. Con `MODEL_PROVIDER=fake` hay dos modelos simulados que se llaman como
`MODEL_SMALL` y `MODEL_LARGE`: responden igual, pero cuestan según el precio de su nombre, así
que las palancas se miden sin red ni cuota. Los precios cambian: revisa
`data/model_prices.json` contra la página de precios de Workers AI antes de usarlos.

## Observabilidad

- **Id por petición**: si el cliente manda `X-Request-ID` (hasta 128 caracteres imprimibles), se
  usa ese; si no, se genera un UUID. Toda respuesta lo devuelve en el encabezado `X-Request-ID`.
- **Log JSON** en la salida estándar, una línea por evento, con `ts`, `service`, `event` y
  `request_id`. `request`, `agent_run` y `audit` llevan además `client` (`null` en rutas públicas
  y en `401`). Eventos: `request`, `agent_run` (solo conteos, modelo, motivo, llamadas
  cacheadas y costo; nunca la pregunta ni la respuesta), `audit` (una por herramienta llamada) y
  `error` (solo el tipo de error).
- **Errores**: un fallo interno responde `500 {"detail": "internal error", "request_id": ...}`;
  un fallo del modelo real, `502 {"detail": "model unavailable", "request_id": ...}`.
- **Métricas**: en memoria y por proceso; `slo.met` es `true` si el p95 está por debajo de
  `SLO_P95_MS`.
- **Trazas**: con `LANGSMITH_TRACING=true` y `LANGSMITH_API_KEY` en el entorno, la corrida del
  agente, cada llamada al modelo y cada herramienta quedan en LangSmith con el `request_id` y el
  `client` en sus metadatos. Sin la clave, no se intenta ninguna conexión.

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
| `API_KEYS` | (sin valor) | Clientes y claves, `cliente:clave,cliente2:clave2`; secreto |
| `RATE_LIMIT_PER_MINUTE` | `30` | Peticiones por cliente por minuto (si se pasa: 429) |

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

### Integración continua

`.github/workflows/ci.yml` corre en cada `push` y `pull_request` con cuatro trabajos
encadenados. Si uno falla, los siguientes no corren:

1. **style**: `pylint` sobre `app` y `tests` con 88 columnas y nota mínima 10.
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
   `HIDE_OUTPUTS=true`, de modo que se aplican las reglas de compliance en producción.
3. Al crear el Blueprint, Render pide el valor de los secretos marcados con `sync: false`:
   `API_KEYS`, `CF_ACCOUNT_ID` y `CF_API_TOKEN`. Se cargan en Render > Environment y nunca se
   escriben en el repositorio. En producción cada clave de `API_KEYS` debe tener 16 caracteres o
   más.
4. `CF_AIG_TOKEN` (si el gateway es autenticado) y `LANGSMITH_API_KEY` (si se encienden las
   trazas) no están en `render.yaml`: si hacen falta, se agregan a mano en Render > Environment.
   Lo mismo vale para `CF_GATEWAY_ID` si tu gateway no se llama `default`.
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

La arquitectura está en `doc/architecture.md`, las decisiones en `doc/adr/` y las reglas de
producción en `doc/compliance-checklist.md`.
