# Reporte de costos: palancas, riesgos y medición

Este documento explica cada palanca de costo del HR Assistant: qué ahorra, qué arriesga y cómo se mide. **No
lleva cifras**: las reales las escribe `uv run python -m verification evaluate` en `output/cost-report.json`
(fuera de `product/`) cada vez que corre, junto con una tabla Markdown en `output/gates/evaluate.txt`.

## Cómo mide `verification evaluate`

Corre `verification/eval_set.json` contra el producto dos veces, con el modelo simulado (`MODEL_PROVIDER=fake`),
que cobra con el precio del nombre de cada modelo (`data/model_prices.json`):

| Configuración | Variables |
| --- | --- |
| `baseline` | `MULTI_AGENT=false`, `ROUTING=false`, `HISTORY_WINDOW=1000`, `ANSWER_CACHE_TTL_SECONDS=0` |
| `optimized` | La configuración por omisión, con `ANSWER_CACHE_TTL_SECONDS=300` |

Cada caso se pregunta una vez con un historial de relleno (una conversación larga) y dos veces sin historial
(preguntas sueltas que se repiten). Por cada configuración, el reporte guarda:

- `quality`: fracción de respuestas correctas según `must_include` o `any_of` del caso.
- `cost_usd` y `cost_per_request_usd`: la suma de `cost_usd` de cada respuesta y su promedio.
- `input_tokens`: la suma de tokens de entrada.
- `cache_hits`: cuántas respuestas llegaron con `supervisor_route: "cache"`.
- `savings_pct` y `passed`: la compuerta pasa solo si la calidad no baja y el costo sí baja.

`evaluate` mide las palancas **juntas**. Para ver el efecto de una sola, se compara el log de una corrida
(eventos `agent_run` con `agent: "ask"` y los campos de la respuesta) o se corre el producto con esa variable
cambiada; las secciones de abajo dicen qué campo mirar en cada caso.

## Palancas de la sesión 3

### 1. Enrutamiento por pregunta (`ROUTING`, `ROUTER_MAX_CHARS`)

- **Qué ahorra:** las preguntas cortas y simples van a `MODEL_SMALL`, que cuesta menos por token que
  `MODEL_LARGE`.
- **Qué arriesga:** una pregunta difícil que la regla no reconoce como tal puede recibir una respuesta peor del
  modelo chico. La regla es fija (largo y palabras como «compara» o «explica»), no entiende la intención.
- **Cómo se mide:** el campo `route` de la respuesta y del `agent_run` dice por qué se eligió el modelo
  (`simple`, `long_question`, `keyword:<palabra>` o `routing_disabled`); `model` dice cuál. La línea base apaga
  el enrutamiento; si la calidad de `optimized` baja, la palanca no se usa.

### 2. Ventana de historial (`HISTORY_WINDOW`)

- **Qué ahorra:** tokens de entrada. Al modelo solo van los últimos mensajes del historial, no la conversación
  entera.
- **Qué arriesga:** si la pregunta depende de algo dicho antes de la ventana («¿y su jefe?»), el modelo ya no lo
  ve.
- **Cómo se mide:** `input_tokens` del reporte, sobre todo en los casos con historial de relleno; la línea base
  usa `HISTORY_WINDOW=1000`, que equivale a no recortar.

### 3. Tope de salida (`MODEL_MAX_TOKENS`)

- **Qué ahorra:** pone un techo al costo de salida de cada llamada.
- **Qué arriesga:** una respuesta larga (un departamento con muchas personas) puede llegar cortada desde el
  modelo.
- **Cómo se mide:** con el modelo simulado no cambia nada, porque sus respuestas son cortas; con el modelo real
  se ve en `output_tokens` y en el issue `truncated` del revisor si la respuesta pasa de `MAX_ANSWER_CHARS`.

### 4. Caché de AI Gateway (`CACHE_TTL_SECONDS`)

- **Qué ahorra:** una llamada idéntica al modelo que el gateway ya vio sale de su caché y no se cobra.
- **Qué arriesga:** una respuesta vieja durante el TTL. Solo funciona con `MODEL_PROVIDER=gateway` y solo si el
  cuerpo de la llamada es idéntico, así que no ahorra los pasos del agente ni las herramientas.
- **Cómo se mide:** `cached_calls` en la respuesta y en el `agent_run`. `evaluate` usa el modelo simulado, así
  que esta palanca no aparece en su reporte; se comprueba contra el gateway real.

## Palancas del reto

### 5. Despacho por regla del supervisor

- **Qué ahorra:** la llamada de clasificación a `MODEL_SMALL`. El supervisor solo la hace si la pregunta no
  tiene ni un id `EMP-\d{4}` ni un departamento conocido.
- **Qué arriesga:** una pregunta que menciona un departamento de pasada («¿quién de Ventas me puede ayudar con
  mi nómina?») va a `department_agent` sin preguntarle al modelo. Las preguntas mixtas (id y departamento)
  corren **los dos** especialistas: son más llamadas que con un solo agente, aunque sean al modelo chico y en
  paralelo.
- **Cómo se mide:** `supervisor_route` de cada respuesta. Las que empiezan con `rule:` no llamaron al modelo
  para clasificar; las que empiezan con `llm:` sí. Aplicando la tabla de la regla a `verification/eval_set.json`,
  todos los casos tienen id o departamento salvo la pregunta del clima, que es la única que pasa por la
  clasificación. Para comprobarlo en una corrida, cuenta en las respuestas (o en el log) los `supervisor_route`
  por prefijo; el `agent_run` del `supervisor` lleva `model: null` cuando no llamó al modelo.

### 6. Un prompt de sistema por papel (`app/prompts.py`)

- **Qué ahorra:** tokens de entrada en cada llamada al modelo real. Cada especialista manda un prompt que solo
  describe su herramienta (`employee_agent` nunca menciona `search_by_department`, ni al revés) y el supervisor
  manda uno corto para clasificar. Los tres son más cortos que el prompt único de la sesión 3, que solo conserva
  el agente único (`MULTI_AGENT=false`). Además, un especialista no ve la herramienta que no puede usar, lo que
  también es mínimo privilegio.
- **Qué arriesga:** un prompt más corto da menos contexto; si el modelo real empieza a responder fuera del
  protocolo JSON, la calidad baja.
- **Cómo se mide:** `tests/test_prompts.py` comprueba que cada prompt es más corto que el de la sesión 3 y que
  solo describe su herramienta. El ahorro en tokens solo se ve con `MODEL_PROVIDER=gateway` (el modelo simulado
  no recibe prompt de sistema): `input_tokens` del `agent_run` de cada especialista contra el del agente único
  con la misma pregunta.

### 7. Caché de respuestas en el proceso (`ANSWER_CACHE_TTL_SECONDS`, `ANSWER_CACHE_SIZE`)

- **Qué ahorra:** la petición entera. Un acierto no llama a ningún modelo ni a ninguna herramienta: `steps`,
  tokens, `cached_calls` y `cost_usd` valen 0. Funciona con el modelo simulado y con el real.
- **Qué arriesga:**
  - Respuestas viejas: un cambio en `data/employees.json` tarda hasta el TTL en verse.
  - Datos de una persona servidos a otra: por eso solo entran preguntas **sin historial**, **sin datos
    personales en la entrada** y con `review.passed` en `true`, y la llave es solo la pregunta normalizada.
    La detección de PII la conecta `security` con el parámetro `input_had_pii`; además, la caché descarta por
    su cuenta cualquier pregunta con `@` o con 10 dígitos o más (`may_hold_personal_data`).
  - Memoria: la caché vive en el proceso y tiene un tope de `ANSWER_CACHE_SIZE` entradas (sale la menos usada).
    Cada réplica tiene la suya y se vacía al reiniciar.
- **Cómo se mide:** `cache_hits` del reporte (la línea base la tiene apagada) y `answer_cache` en `/metrics`
  (`hits`, `misses`, `size`, `hit_rate`). En cada respuesta, `supervisor_route: "cache"` marca un acierto.

## Cómo leer el resultado

- Si `passed` es `false` porque la calidad bajó, se apaga la última palanca que se cambió y se vuelve a medir.
- `savings_pct` depende del set de evaluación: con más preguntas repetidas la caché ahorra más, con más
  preguntas mixtas el despacho a dos especialistas cuesta más. Para producción, la referencia es
  `cost_per_request_usd` de `/metrics` sobre tráfico real, no el de `evaluate`.
