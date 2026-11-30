# Reporte final · Reto M4: sistema multi-agente en producción

Cada cifra de este reporte sale de un archivo de [`evidencia/`](evidencia/), citado junto a ella. Lo que todavía
depende de la persona está marcado con **PENDIENTE**.

## 1. Datos de la entrega

| Dato | Valor |
| --- | --- |
| Autor | Jose Martinez (`josemtzco`) |
| Fecha | 2026-11-30 |
| Repositorio del curso (fork) | <https://github.com/josemtzco/NextGenCode-M4-Agentes>, rama `reto-4` |
| Pull request | <https://github.com/josemtzco/NextGenCode-M4-Agentes/pull/2> (etiqueta `Share-OK`) |
| Producto versionado | [`hr-assistant/`](hr-assistant/), copia sin `.git` ni secretos del repo privado `hr-assistant` (commit `47d840f`) |
| Cambios de la fábrica sobre la sesión 4 | Commit [`27a600b`](https://github.com/josemtzco/NextGenCode-M4-Agentes/commit/27a600b) (fase 5) |
| Producción | <https://hr-assistant-is2j.onrender.com> (Render, plan free) |
| Especificación | [`spec/05-reto.md`](spec/05-reto.md) |
| Guía y tabla requisito → código → evidencia | [`README.md`](README.md) |
| Video (5 min o menos) | **PENDIENTE**: lo graba la persona con el guion de [`evidencia/guion-video.md`](evidencia/guion-video.md) |
| PDF de este reporte | [`evidencia/reporte-reto-m4.pdf`](evidencia/reporte-reto-m4.pdf) |

## 2. Resumen

El HR Assistant de la sesión 4 respondía con un solo agente. Ahora es un sistema multi-agente: un supervisor que
decide primero por regla, dos especialistas con una sola herramienta cada uno (en paralelo cuando hacen falta los
dos) y un revisor determinista. Lo construyó la fábrica de agentes de esta carpeta a partir de
`spec/05-reto.md`. La persona aprobó el plan y la publicación, pero no escribió código del producto.

Resultados medidos:

- **Compuertas en verde:** `unit` (213 pruebas, cobertura de 98.63 %), `contract` (35 pruebas), `qa` (pylint
  10.00/10), `e2e` (8 pruebas), `evaluate`, `load` y `production`. Fuente: [`evidencia/gates/`](evidencia/gates/).
- **Costos:** la configuración optimizada cuesta **89.7 %** menos que la línea base de un solo agente, con la
  misma calidad (100 %) en la medición simulada. Fuente: [`evidencia/cost-report.md`](evidencia/cost-report.md).
- **Producción:** 6 preguntas reales (5 simultáneas) dieron 200. La carga contra Render (50 peticiones,
  concurrencia de 5) dio **0 respuestas 5xx** y un p95 de 1777.9 ms, bajo el SLO de 2000 ms. Fuentes:
  [`evidencia/produccion-preguntas.md`](evidencia/produccion-preguntas.md) y
  [`evidencia/load-test.md`](evidencia/load-test.md).
- **Hallazgo principal:** en la página web, con historial, el modelo inventó datos dos veces sin llamar a
  herramientas, y el revisor no lo detectó. Queda como riesgo abierto (sección 10).

## 3. Arquitectura y despliegue

Diagramas completos en [`hr-assistant/doc/architecture.md`](hr-assistant/doc/architecture.md). Decisiones en los
ADR 0013 a 0017 de [`hr-assistant/doc/adr/`](hr-assistant/doc/adr/).

Flujo de una petición a `POST /ask`:

1. **Acceso:** clave por cliente con scope (`401`, `403` o `429`).
2. **Limpieza de la entrada:** quita los caracteres de control, revisa la inyección y la PII de entrada
   (`redact` o `block`).
3. **Caché de respuestas:** solo para preguntas sin historial y sin PII.
4. **Supervisor** (`app/supervisor.py`):
   - Hay un `EMP-\d{4}`: delega en `employee_agent`.
   - Hay un departamento conocido: delega en `department_agent`.
   - Hay los dos: delega en ambos al mismo tiempo, con `ThreadPoolExecutor`.
   - No hay ninguno: el modelo pequeño clasifica la pregunta.
5. **Especialistas** (`app/specialists.py`): `employee_agent` solo tiene `get_employee`; `department_agent`, solo
   `search_by_department`.
6. **Resiliencia** (`app/resilience.py`): dos reintentos con espera exponencial y después el otro modelo. Si los
   dos fallan, `502` y el evento `fallback`.
7. **Revisor determinista** (`app/reviewer.py`): rechaza una respuesta vacía, una demasiado larga o una con un
   `EMP-xxxx` que no venga de la pregunta ni de una herramienta. Si la rechaza, la cambia por el mensaje seguro.
8. **PII de salida:** siempre se redacta. La respuesta lleva `agents_used`, `supervisor_route` y `review`.

| ADR | Decisión |
| --- | --- |
| [0013](hr-assistant/doc/adr/0013-supervisor-and-specialists.md) | Supervisor por regla y especialistas con mínimo privilegio |
| [0014](hr-assistant/doc/adr/0014-deterministic-reviewer.md) | Revisor determinista, sin modelo |
| [0015](hr-assistant/doc/adr/0015-retries-and-model-fallback.md) | Reintentos y modelo de respaldo |
| [0016](hr-assistant/doc/adr/0016-pii-guardrails-and-scopes.md) | PII, guardrails y scopes |
| [0017](hr-assistant/doc/adr/0017-answer-cache.md) | Caché de respuestas |

**Despliegue:**

- **CI** (`.github/workflows/ci.yml`): `secrets` (gitleaks) y `pip-audit` corren primero y en paralelo; después
  `style`, `unit`, `e2e` y `docker`. Render despliega solo si el CI pasa. Captura de la corrida de `47d840f` en
  verde: [`github-actions-ci.png`](evidencia/capturas/github-actions-ci.png).
- **Render** (`render.yaml`): corre con `ENVIRONMENT=production`, `MULTI_AGENT=true` e `INJECTION_MODE=block`.
  Los secretos se escriben solo en el panel de Render
  ([`render-environment.png`](evidencia/capturas/render-environment.png), con los valores ocultos).
- **Modelos:** Workers AI a través del AI Gateway de Cloudflare, con llama-3.1-8b como modelo pequeño y
  llama-3.3-70b como grande.
- **Local:** `docker compose up` levanta el mismo contenedor con el modelo simulado.

![El servicio en Live en Render](evidencia/capturas/render-live.png)

## 4. Observabilidad

Detalle en [`hr-assistant/doc/observability.md`](hr-assistant/doc/observability.md).

- **Árbol de trazas en LangSmith:** `ask` → `supervisor` → especialista → `llm` y `tool` → `reviewer`, con
  `request_id`, `client`, `agent` y `cost_usd` en los metadatos. En la pregunta 3 los dos especialistas aparecen
  solapados en el tiempo ([`langsmith-arbol-paralelo.png`](evidencia/capturas/langsmith-arbol-paralelo.png)).
  En la pregunta 4 el supervisor hace una llamada `llm` de 0.21 s para clasificar
  ([`langsmith-supervisor-llm.png`](evidencia/capturas/langsmith-supervisor-llm.png); la cifra está en
  [`capturas/README.md`](evidencia/capturas/README.md)).
- **Un evento `agent_run` por agente** y eventos `audit` por cliente en los logs de Render
  ([`render-logs-agentes.png`](evidencia/capturas/render-logs-agentes.png)).
- **`GET /metrics` en producción** (exige el scope `metrics`). Valores de
  [`evidencia/metrics-prod.json`](evidencia/metrics-prod.json):

| Campo | Valor en producción |
| --- | --- |
| `requests` | 48 |
| `error_rate` | 0.0 |
| `latency_ms` p50 / p95 / p99 | 0.97 / 1560.85 / 7363.35 ms |
| `slo` | p95 objetivo de 2000 ms, `met: true` |
| `errors_by_type` | las ocho llaves en 0 |
| `cost_per_request_usd` | 0.000160 |
| `answer_cache` | 1 acierto, 5 fallos, `hit_rate` de 0.17 |
| `pii_detections` | `{"email": 1}` |

`by_agent` (mismo archivo):

| Agente | Corridas | Errores | Costo USD | p50 ms | p95 ms |
| --- | --- | --- | --- | --- | --- |
| `supervisor` | 6 | 0 | 0.000007 | 1492.3 | 7358.3 |
| `employee_agent` | 5 | 1 | 0.000624 | 1520.1 | 7356.2 |
| `department_agent` | 2 | 0 | 0.000489 | 1114.5 | 2705.9 |
| `reviewer` | 6 | 0 | 0.000000 | 0.07 | 0.19 |

El error de `employee_agent` es la pregunta 4: agotó sus vueltas sin poder responder (sección 7).

![Árbol de trazas de la pregunta 3 en LangSmith](evidencia/capturas/langsmith-arbol-paralelo.png)

## 5. Optimización de costos

Fuente: [`evidencia/cost-report.md`](evidencia/cost-report.md). Palancas y trade-offs en
[`hr-assistant/doc/cost-report.md`](hr-assistant/doc/cost-report.md).

**Simulada** (compuerta `evaluate`, 24 peticiones por configuración, salida en
[`gates/evaluate.txt`](evidencia/gates/evaluate.txt)):

| Configuración | Calidad | Costo USD | Costo por petición USD | Tokens de entrada | Aciertos de caché |
| --- | --- | --- | --- | --- | --- |
| Línea base (un agente, sin ruteo, historial de 1000, sin caché) | 100 % | 0.001790 | 0.00007459 | 2142 | 0 |
| Optimizada | 100 % | 0.000184 | 0.00000768 | 1282 | 8 |

Ahorro: **89.7 %**, sin bajar la calidad. De dónde sale:

- **Despacho por regla:** el supervisor no gasta tokens cuando la pregunta trae un id o un departamento.
- **Un prompt corto por especialista.**
- **Ventana de historial:** los tokens de entrada bajan de 2142 a 1282.
- **Caché de respuestas:** 8 de 24 peticiones no llaman al modelo.

**Real** (Render, el modelo real y el AI Gateway; [`metrics-prod.json`](evidencia/metrics-prod.json)):

- **Costo total del proceso:** 0.001121 USD en 7 respuestas cobradas.
- **El supervisor costó 0.000007 USD.** Solo la pregunta ambigua llamó al modelo.
- **El revisor cuesta 0** y tarda menos de 1 ms (p95 de 0.19 ms).
- **La pregunta repetida salió de la caché:** costó 0 en vez de 0.000085 USD y tardó 0.20 s en vez de 1.87 s
  ([`produccion-preguntas.md`](evidencia/produccion-preguntas.md)).
- **La pregunta «Compara…» fue al modelo de 70b** y costó 0.000787 USD, el 70 % del total.

El costo real por petición (0.000160 USD) supera al simulado porque las muestras no son comparables: en la
corrida real hubo pocas peticiones, una de ellas cara, y solo una se repitió. La simulación sirve para comparar
configuraciones; la corrida real, para ver qué agente y qué modelo gastan. Las capturas del AI Gateway muestran
el ruteo entre el modelo chico y el grande
([`cloudflare-gateway-logs.png`](evidencia/capturas/cloudflare-gateway-logs.png) y
[`cloudflare-gateway-analytics.png`](evidencia/capturas/cloudflare-gateway-analytics.png)).

## 6. Seguridad

Detalle en [`hr-assistant/doc/security.md`](hr-assistant/doc/security.md): amenazas, matriz de mínimo privilegio y
secretos.

| Control | Cómo funciona | Evidencia en producción |
| --- | --- | --- |
| PII | Busca correo, teléfono MX, CURP, RFC, NSS, tarjeta (Luhn) y CLABE en la entrada (antes de cualquier modelo) y en la salida. `PII_MODE=redact` o `block` (`422`) | El correo de la pregunta 5 no aparece en la respuesta. `pii_detections.email = 1` ([`metrics-prod.json`](evidencia/metrics-prod.json)). La auditoría registra `pii_detected` con el tipo y el conteo, **sin el valor** ([`render-logs-pii-detected.png`](evidencia/capturas/render-logs-pii-detected.png)) |
| Inyección | Heurística en código; en producción va en modo `block` | El evento `startup` dice `injection_mode: "block"` ([`render-logs-pii-detected.png`](evidencia/capturas/render-logs-pii-detected.png)) |
| Caracteres de control | Quita los de las categorías `Cc` y `Cf` antes de cualquier otra revisión | Pruebas unitarias ([`gates/unit.txt`](evidencia/gates/unit.txt)) |
| Scopes por cliente | `cliente:clave[:scope]`. `/ask` exige `ask` y `/metrics` exige `metrics` | `/metrics` dio `200` con la clave `monitor` y `403` con la clave `smoke` ([`produccion-preguntas.md`](evidencia/produccion-preguntas.md)) |
| Mínimo privilegio | Cada especialista tiene una sola herramienta | Cada especialista usó solo la suya en las 6 preguntas (mismo archivo) |
| Auditoría unificada | `audit` con `action` y `client`, sin claves ni texto | [`render-logs-agentes.png`](evidencia/capturas/render-logs-agentes.png) (`delegation`) |
| Secretos | Solo en el panel de Render; `gitleaks` y `pip-audit` en el CI | [`github-actions-ci.png`](evidencia/capturas/github-actions-ci.png) («No leaks detected») y [`render-environment.png`](evidencia/capturas/render-environment.png) |
| Prueba de humo | Sin clave da `401` y con clave da `200` | [`gates/production.txt`](evidencia/gates/production.txt) |

## 7. Evidencia en producción

Fuente: [`evidencia/produccion-preguntas.md`](evidencia/produccion-preguntas.md). Las preguntas 1 a 5 se mandaron
al mismo tiempo; la 6 repite la 1.

| # | Pregunta | `supervisor_route` | Agentes | Modelo | Costo USD | Tiempo |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Dame los datos de EMP-0001 | `rule:employees` | `employee_agent` | llama-3.1-8b | 0.000085 | 1.87 s |
| 2 | Quien trabaja en Ventas? | `rule:departments` | `department_agent` | llama-3.1-8b | 0.000071 | 1.37 s |
| 3 | Compara a EMP-0002 con el resto del departamento de Tecnologia | `rule:both` | los dos | llama-3.3-70b | 0.000787 | 7.62 s |
| 4 | Quien es la persona con mas antiguedad en la empresa? | `llm:employees` | `employee_agent` | llama-3.1-8b | 0.000062 | 1.70 s |
| 5 | Mi correo es …, en que area esta EMP-0003? | `rule:employees` | `employee_agent` | llama-3.1-8b | 0.000046 | 1.44 s |
| 6 | Dame los datos de EMP-0001 (repetida) | `cache` | `employee_agent` | ninguno (0 tokens) | 0.000000 | 0.20 s |

**Carga** ([`evidencia/load-test.md`](evidencia/load-test.md)):

| Corrida | Peticiones | 200 | 429 | 5xx | p50 ms | p95 ms |
| --- | --- | --- | --- | --- | --- | --- |
| Local, ráfaga normal (modelo simulado) | 100 | 100 | 0 | 0 | 46.8 | 76.8 |
| Local, ráfaga de abuso | 40 | 20 | 20 | 0 | 9.9 | 45.5 |
| Render, concurrencia de 5 (modelo real) | 50 | 28 | 22 | 0 | 98.8 | 1777.9 |

En Render, los 429 son esperados: las 50 peticiones usan la misma clave, y el límite es de 30 por minuto por
cliente.

**Hallazgos reales:**

1. **El modelo inventa datos en la página web con historial, y el revisor no lo detecta.** Dos respuestas salieron
   sin llamar a ninguna herramienta:
   - EMP-0001 apareció como «Ana Gómez, Gerente de Recursos Humanos». En los datos es Ana López, Analista de
     datos.
   - EMP-0003 apareció en «Desarrollo de Software», un área que no existe en los datos.

   El revisor las dejó pasar porque la regla de la spec (punto 1.4) acepta un id que aparezca en la pregunta.
   Evidencia: [`hr-assistant-website-agentes.png`](evidencia/capturas/hr-assistant-website-agentes.png).
2. **Una pregunta que ningún especialista puede responder termina en el mensaje seguro.** La pregunta 4 («¿quién
   tiene más antigüedad?») fue a `employee_agent`, que no puede listar a todos los empleados. Llamó dos veces a su
   herramienta, terminó con «No pude completar la respuesta» y cuenta como `errors = 1`. El sistema no inventa,
   pero tampoco responde.
3. **La pregunta 3 parte de una premisa falsa:** EMP-0002 está en Ventas, no en Tecnología. La respuesta lo
   corrige con datos que vienen de las herramientas.

![La página muestra los agentes de cada respuesta, y también el hallazgo 1](evidencia/capturas/hr-assistant-website-agentes.png)

## 8. Proceso de la fábrica

Fuentes: [`evidencia/reporte-fabrica.md`](evidencia/reporte-fabrica.md),
[`evidencia/pipeline.md`](evidencia/pipeline.md), [`evidencia/plan.md`](evidencia/plan.md) y
[`evidencia/qa-review.md`](evidencia/qa-review.md).

Orden: `architect` → aprobación de la persona → `qa-unit` (pruebas en rojo) → `developer` → `costs` →
[`security` ∥ `deploy` ∥ `qa-e2e`] → `observability` → compuertas → `qa-style` → aprobación para publicar →
`publish.py` → Render → prueba de humo.

- **Pruebas primero:** `qa-unit` agregó 40 pruebas. `unit` quedó en rojo, como se esperaba (40 fallan y 160
  pasan).
- **32 pasos registrados** que suman 13 703 s, unos 228 minutos (suma de la tabla de `pipeline.md`). La revisión
  de `qa-style` fue la más larga: 6855 s en la primera vuelta.

| Bucle | Usado | Tope |
| --- | --- | --- |
| Rechazos del plan | 0 | 2 |
| Correcciones en compuertas | 1 (`qa`: 5 avisos de pylint en `tests/`, los corrigió `qa-unit`) | 2 |
| Vueltas de `qa-style` | 2 (CAMBIOS con 4 hallazgos, luego APROBADO) | 2 |
| Ciclos de triage | 0 | 2 |

Compuertas (salida final en [`evidencia/gates/`](evidencia/gates/)):

| Compuerta | Qué decide | Resultado |
| --- | --- | --- |
| `unit` | Pruebas del producto con cobertura mínima de 80 % | `[OK]`: 213 pasan, cobertura de 98.63 % |
| `contract` | Contratos 01 a 05 contra el producto corriendo | `[OK]`: 35 pasan |
| `qa` | pylint, emojis y documentos | `[OK]`: 10.00/10 |
| `e2e` | Playwright contra la página | `[OK]`: 8 pasan |
| `evaluate` | Línea base contra optimizada: sin regresión de calidad y con menor costo | `[OK]`: 89.7 % de ahorro |
| `load` | Ráfaga normal sin 5xx ni 429; ráfaga de abuso con 429 y sin 5xx | `[OK]` |
| `production` | Prueba de humo contra Render | `[OK]`: `/health` 200, sin clave 401, con clave 200 |

Dos notas para leer la evidencia:

- **El último paso de `pipeline.md` («verify production», 775 s) aparece como fallido.** Dentro de la fábrica, la
  variable `SMOKE_API_KEY` no llega al shell del orquestador. La persona corrió la prueba de humo en su terminal y
  pasó (`gates/production.txt`; bitácora, punto 16, de `reporte-fabrica.md`).
- **`reporte-fabrica.md` da para la carga local un p50 de 47.9 ms y un p95 de 76.5 ms;** la compuerta guardada
  (`gates/load.txt`) da 46.8 ms y 76.8 ms. Son corridas distintas. Este reporte usa la de la compuerta.

## 9. Correspondencia con los criterios del reto

No hay una rúbrica oficial. Los criterios salen del enunciado del reto («un sistema multi-agente en producción,
con evidencia de observabilidad, optimización de costos y seguridad empresarial») y de los 6 puntos de
`spec/05-reto.md`.

| Criterio | Dónde se cumple | Evidencia | Estado |
| --- | --- | --- | --- |
| Sistema multi-agente: supervisor, especialistas con mínimo privilegio, paralelo, revisor, reintentos y respaldo (spec 1) | `app/supervisor.py`, `app/specialists.py`, `app/reviewer.py`, `app/resilience.py` | Secciones 3 y 7; `gates/contract.txt`; `langsmith-arbol-paralelo.png` | Cumplido, con el riesgo 1 de la sección 10 |
| En producción | Render, `render.yaml`, CI | `gates/production.txt`, `render-live.png`, `github-actions-ci.png`, `load-test.md` | Cumplido |
| Observabilidad (spec 4) | `app/tracing.py`, `app/observability.py`, `doc/observability.md` | Sección 4; `metrics-prod.json`; capturas de LangSmith | Cumplido |
| Optimización de costos (spec 3) | `app/prompts.py`, `app/answer_cache.py`, `doc/cost-report.md` | Sección 5; `cost-report.md`; `gates/evaluate.txt` | Cumplido: 89.7 % en la simulada |
| Seguridad empresarial (spec 2) | `app/pii.py`, `app/guardrails.py`, `app/security.py`, `doc/security.md` | Sección 6; `render-logs-pii-detected.png`; 403 sin scope | Cumplido |
| Despliegue y operación (spec 5) | `docker-compose.yml`, `scripts/load_test.py`, `ci.yml`, `render.yaml` | `load-test.md`, `github-actions-ci.png` | Cumplido; `docker compose up` no se probó en local |
| Arquitectura documentada (spec 6) | `doc/architecture.md`, ADR 0013 a 0017 | `gates/qa.txt` | Cumplido |
| Construido por la fábrica, con humano en el lazo | `spec/`, `.claude/agents/`, `hooks/`, `verification/` | Sección 8; `pipeline.md`; `reporte-fabrica.md` | Cumplido |
| Entrega: PR con `Share-OK`, reporte y video | PR #2 del fork | Este reporte y su PDF | PR y reporte listos; video **PENDIENTE** |

## 10. Riesgos abiertos

1. **El revisor acepta ids que aparecen en la pregunta.** Con historial, el modelo puede responder sin
   herramientas e inventar datos del empleado por el que se preguntó (sección 7, hallazgo 1). Corrección posible,
   no hecha: exigir una salida de herramienta por cada `EMP-xxxx` citado, o que el especialista llame a su
   herramienta antes de responder. Les tocaría a `architect` (spec) y a `developer` en otra vuelta de la fábrica.
2. **Preguntas sin especialista capaz.** Una pregunta sobre toda la plantilla (hallazgo 2) gasta tokens y termina
   en el mensaje seguro. Haría falta una herramienta de listado o un especialista más.
3. **Todo es por proceso:** métricas, caché y límite de peticiones viven en memoria. Se reinician con el servicio
   y no se comparten entre réplicas.
4. **El p95 en Render está cerca del SLO:** 1777.9 ms contra 2000 ms en la carga. Las preguntas al modelo de 70b
   tardan más de 7 s. Render free además duerme el servicio, y la primera petición tarda.
5. **Límites de los guardrails:** la heurística de inyección es una lista de frases, y la PII solo busca formatos
   mexicanos. Ambos límites están documentados en `doc/security.md`.
6. **Pendientes de `deploy`:**
   - `docker compose up` no se probó en local; la imagen solo la construye el CI.
   - `requirements.txt` no fija versiones.
7. **PENDIENTE (persona):** grabar el video y agregar su enlace a este reporte y al PR.
