# Observabilidad del HR Assistant

Este documento explica cómo responder, con datos, «¿qué pasó con la petición X?». Las fuentes
son tres: el log JSON (una línea por evento en la salida estándar), `GET /metrics` (contadores
en memoria de cada proceso) y, si están encendidas, las trazas de LangSmith.

Ninguna de las tres lleva una clave, el texto de la pregunta, el de la respuesta ni un dato
personal. El log y las métricas solo guardan conteos, nombres, tiempos y costos. Las trazas
mandan entradas y salidas solo si `HIDE_INPUTS` o `HIDE_OUTPUTS` valen `false` (en producción
valen `true`, y la regla de compliance lo exige).

## ¿Qué pasó con la petición X?

1. **Consigue el id.** La página muestra el `request_id` de cada respuesta y toda respuesta lo
   trae en el encabezado `X-Request-ID` (también en el cuerpo de `POST /ask` y de los `500` y
   `502`). Si el cliente mandó su propio `X-Request-ID`, es ese.
2. **Filtra el log por ese id.** En Render: *Logs* y busca el id. En local:

   ```bash
   uvicorn app.main:app --env-file .env | tee app.log
   grep '"request_id": "<id>"' app.log
   ```

   Todas las líneas de la petición llevan el mismo `request_id`, y la última es `request`.
3. **Lee los eventos en orden.**
   - Si hay un `audit` con `action` `auth_failed`, `forbidden` o `rate_limited`, la petición no
     llegó a los agentes: `request.status` es `401`, `403` o `429`.
   - `pii_detected` con `where: "input"` dice qué tipos de dato personal se redactaron (o, con
     `PII_MODE=block`, por qué hubo un `422`). `guardrail_blocked` con
     `guardrail: "prompt_injection"` dice si se sospechó inyección y si se bloqueó (`enforced`).
   - Si el único `agent_run` es el de `agent: "ask"` con `steps: 0` y `cost_usd: 0`, la respuesta
     salió de la caché de respuestas.
   - `audit` con `action: "delegation"` dice en qué especialistas delegó el supervisor, y cada
     `tool_call` qué herramienta usó cada agente y con qué argumento.
   - Cada `agent_run` dice cuánto tardó, cuántas vueltas dio, qué modelo usó y cuánto costó cada
     agente. Si un agente tiene `stopped: true`, se agotó su tope de vueltas; si tiene
     `error_type`, lanzó esa excepción.
   - `fallback` dice que un modelo no respondió después de sus reintentos y se pasó al otro.
   - `guardrail_blocked` con `guardrail: "reviewer"` dice que el revisor cambió la respuesta
     por el mensaje seguro, y `reason` por qué (`empty` o `ungrounded_id`).
   - `error` trae el tipo de excepción de un `500` o de un `502` (`ModelUnavailable`).
   - `request` cierra la petición con `status` y `latency_ms`.
4. **Abre la traza.** Con LangSmith encendido, filtra por el metadato `request_id` en el
   proyecto: el árbol muestra en qué nodo se fue el tiempo y cuál falló.
5. **Compara con el proceso.** `GET /metrics` (con una clave que tenga el scope `metrics`) dice
   si el caso es aislado o un patrón: `errors_by_type`, `by_agent` y los percentiles.

## Catálogo de eventos del log

Todas las líneas llevan `ts` (ISO 8601 en UTC, del reloj inyectado), `service`, `event` y
`request_id` (`null` solo en el `audit` de `startup`).

| `event` | Cuándo | Campos propios |
| --- | --- | --- |
| `request` | Al terminar cada petición | `method`, `path`, `status`, `latency_ms` y `client` (`null` en rutas públicas y en `401`) |
| `agent_run` (por agente) | Al terminar cada agente que participó: `supervisor`, `employee_agent`, `department_agent`, `reviewer`, o `agent` con `MULTI_AGENT=false` | `agent`, `steps`, `tools`, `input_tokens`, `output_tokens`, `cached_calls`, `cost_usd`, `latency_ms`, `stopped`, `model` (`null` si no llamó al modelo), `client` y, si falló, `error_type` |
| `agent_run` (resumen) | Al responder `200` en `POST /ask` | `agent: "ask"`, `question_chars`, `history_messages`, `steps`, `tools`, `input_tokens`, `output_tokens`, `stopped`, `model`, `route`, `cached_calls`, `cost_usd` y `client` |
| `audit` | Ver la tabla de acciones | `action` y `client`, más los de cada acción |
| `fallback` | Cuando un modelo agota sus reintentos y se pasa al otro | `agent`, `from_model`, `to_model`, `error_type` y `client` |
| `error` | En un `500` o un `502` | `error_type` (solo el tipo, nunca el mensaje) |

Acciones de `audit`:

| `action` | Campos propios |
| --- | --- |
| `startup` | `environment`, `model_provider`, `multi_agent`, `pii_mode`, `injection_mode` y `clients` (cuántos) |
| `auth_failed` | `reason` (`missing` o `invalid`) y `path` |
| `forbidden` | `path` y `scope` (el que faltó) |
| `rate_limited` | `retry_after` |
| `tool_call` | `tool`, `args` y `agent` |
| `delegation` | `agent` |
| `pii_detected` | `where` (`input` u `output`), `types` y `count` |
| `guardrail_blocked` | `guardrail` (`prompt_injection` o `reviewer`), `enforced` y `reason` |

La suma de `cost_usd` de los `agent_run` por agente es el `cost_usd` del resumen `ask`: el
costo de cada llamada se calcula con el precio del modelo que respondió.

## Catálogo de métricas

`GET /metrics` exige el scope `metrics`. Las métricas son de **este proceso**: viven en memoria,
se reinician al reiniciar y cada réplica tiene las suyas. Los percentiles se calculan por rango
más cercano sobre las últimas 1000 latencias.

| Campo | Qué es |
| --- | --- |
| `pid` | Id del proceso que contesta |
| `requests` | Peticiones atendidas (todas las rutas) |
| `error_rate` | Fracción de respuestas `5xx` |
| `latency_ms` | `p50`, `p95` y `p99` de las peticiones, en milisegundos |
| `tokens` | `input` y `output` acumulados |
| `cost_usd` | Costo acumulado en USD |
| `slo` | `p95_ms_target` (`SLO_P95_MS`) y `met` (`true` si el p95 está por debajo) |
| `by_agent` | Por agente: `runs`, `errors`, `cost_usd` y `latency_ms` (`p50`, `p95`) |
| `errors_by_type` | Conteo de `auth_failed`, `forbidden`, `rate_limited`, `validation`, `guardrail_blocked`, `model_fallback`, `model_unavailable` e `internal`; siempre trae las ocho llaves |
| `cost_per_request_usd` | `cost_usd` entre las respuestas `200` de `POST /ask` (0 si no hay) |
| `answer_cache` | `hits`, `misses`, `size` (entradas guardadas) y `hit_rate` de la caché de respuestas |
| `pii_detections` | Detecciones de datos personales por tipo, de entrada y de salida, por ejemplo `{"email": 2}` |

Cómo se cuenta `errors_by_type`:

| Tipo | Se cuenta cuando |
| --- | --- |
| `auth_failed` | La respuesta es `401` |
| `forbidden` | La respuesta es `403` |
| `rate_limited` | La respuesta es `429` |
| `validation` | La respuesta es `422` por el cuerpo, los topes, la pregunta vacía o la PII con `PII_MODE=block` |
| `guardrail_blocked` | El guardrail de inyección responde `422` (`INJECTION_MODE=block`) o el revisor cambia la respuesta por el mensaje seguro (la respuesta sigue siendo `200`) |
| `model_fallback` | Un modelo agota sus reintentos y se pasa al de respaldo (cada evento `fallback`) |
| `model_unavailable` | La respuesta es `502` |
| `internal` | La respuesta es `500` |

En `by_agent`, `errors` cuenta las corridas de ese agente que lanzaron una excepción o
agotaron su tope de vueltas (`stopped: true`). `by_agent` solo trae los agentes que ya
corrieron en este proceso; el resumen `ask` no aparece ahí.

## Árbol de trazas

Cada `POST /ask` que pasa los guardrails de entrada es un árbol en LangSmith:

```text
ask                                  (raíz; metadatos: request_id, client, agent, cost_usd)
  supervisor                         (agent, cost_usd)
    employee_agent                   (agent, cost_usd)
      llm                            (agent: employee_agent)
      get_employee                   (agent: employee_agent)
    department_agent                 (agent, cost_usd)
      llm                            (agent: department_agent)
      search_by_department           (agent: department_agent)
  reviewer                           (agent, cost_usd: 0)
```

- `request_id` y `client` (el nombre del cliente, nunca su clave) llegan a todos los nodos por
  `tracer.context(request_id, client)` (que usa `langsmith.tracing_context`); `agent` lo pone cada nodo al crearse con `tracer.wrap(..., metadata=...)`.
- `cost_usd` se agrega al terminar cada agente y la raíz, porque antes no se conoce.
- Con `rule:both`, `employee_agent` y `department_agent` son hermanos bajo `supervisor` aunque
  corren en hilos distintos: cada hilo arranca con `contextvars.copy_context()` y hereda el nodo
  padre.
- Si el supervisor clasifica con el modelo (`llm:<destino>`), su propio nodo `llm` cuelga de
  `supervisor`. Con `MULTI_AGENT=false`, el nodo `agent` toma el lugar de `supervisor` y de los
  especialistas.
- Un acierto de la caché de respuestas deja solo la raíz `ask`, con `cost_usd: 0`.
- Los rechazos `401`, `403`, `429` y `422` no abren ningún nodo: se ven en el log.

El código está en:

- `app/tracing.py`: `NullTracer`, `LangSmithTracer` (con `wrap`, `context` y `annotate`) y
  `TracedModel`, que abre cada nodo `llm`.
- `app/supervisor.py`: `traced_agent`, que abre el nodo de cada agente, y el reparto en
  paralelo con `contextvars.copy_context()`.
- `app/request_hooks.py`: `RequestHooks.observe`, que mide cada agente, y
  `RequestHooks.agent_finished`, que emite su `agent_run`, lo suma a `by_agent` y anota
  `cost_usd` en el nodo.
- `app/agent.py`: `Agent`, que abre el nodo de cada herramienta.
- `app/main.py`: la ruta `ask` (raíz `ask` y `tracer.context`), `reviewer_node` (nodo
  `reviewer`) y `_record_run`, que emite el resumen `agent_run` con `agent: "ask"`.

## Cómo encender LangSmith en Render

1. Crea una clave en LangSmith (*Settings* > *API Keys*). Es un secreto: no la escribas en el
   repositorio ni en `render.yaml`.
2. En Render > *Environment* del servicio `hr-assistant`, agrega `LANGSMITH_API_KEY` con esa
   clave y `LANGSMITH_TRACING=true`. Opcionalmente, `LANGSMITH_PROJECT` con el nombre del
   proyecto donde quieres ver las trazas.
3. Deja `HIDE_INPUTS=true` y `HIDE_OUTPUTS=true` (ya vienen en `render.yaml`): con
   `ENVIRONMENT=production` el producto se niega a arrancar si las trazas están encendidas y
   alguna vale `false`.
4. Guarda: Render reinicia el servicio. Haz una pregunta desde la página y busca su
   `request_id` en los metadatos de las trazas del proyecto.
5. Para apagarlas, cambia `LANGSMITH_TRACING` a `false`. Sin la clave, el producto no intenta
   conectarse a LangSmith y responde igual.

## Cómo se comprueba

- `uv run python -m verification unit -k "agent_metrics or trace_tree"`: `agent_run` por
  agente, `model: null` cuando no se llamó al modelo, `p99`, las ocho llaves de
  `errors_by_type`, `cost_per_request_usd`, `pii_detections`, la forma del árbol con un trazador
  falso (especialistas en paralelo bajo `supervisor`), los metadatos de cada nodo y `HIDE_*`.
- `uv run python -m verification contract`: el contrato 05 pide `by_agent`, `p99`,
  `cost_per_request_usd` y los diccionarios de errores, caché y PII en `/metrics`.
