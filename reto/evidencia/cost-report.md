# Reporte de costos

Dos mediciones: la **simulada** (compuerta `evaluate`, repetible y sin gastar) y una **real** en producción, con
Workers AI a través del AI Gateway de Cloudflare. Las palancas, qué ahorran y qué arriesgan están en
[`hr-assistant/doc/cost-report.md`](../hr-assistant/doc/cost-report.md).

## 1. Simulada: línea base contra la configuración optimizada

Comando: `uv run python -m verification evaluate`, desde `reto/`. Corre `verification/eval_set.json` con el modelo
simulado, que cobra con el precio de cada modelo (`data/model_prices.json`). Cada caso se pregunta una vez con
historial de relleno y dos veces sin historial. Archivos: [cost-report-simulado.json](cost-report-simulado.json) y
[gates/evaluate.txt](gates/evaluate.txt).

| Configuración | Variables | Calidad | Costo USD | Costo por petición USD | Tokens de entrada | Aciertos de caché |
| --- | --- | --- | --- | --- | --- | --- |
| Línea base | `MULTI_AGENT=false`, `ROUTING=false`, `HISTORY_WINDOW=1000`, sin caché | 100 % | 0.001790 | 0.00007459 | 2142 | 0 |
| Optimizada | Valores por omisión + `ANSWER_CACHE_TTL_SECONDS=300` | 100 % | 0.000184 | 0.00000768 | 1282 | 8 |

- Ahorro: **89.7 %**, con la misma calidad (`passed: true`).
- Peticiones: 24 en cada configuración.
- De dónde sale el ahorro:
  - Ventana de historial: los tokens de entrada bajan de 2142 a 1282.
  - Caché de respuestas: 8 de 24 respuestas no llaman al modelo.
  - Despacho por regla: el supervisor no gasta tokens cuando hay id o departamento.
  - Un prompt corto por especialista.

## 2. Real: producción en Render (2026-11-30)

Fuente: [metrics-prod.json](metrics-prod.json), leído con la clave `monitor` después de las preguntas de
[produccion-preguntas.md](produccion-preguntas.md). Las métricas son del proceso desde su último arranque.

| Métrica | Valor |
| --- | --- |
| Respuestas cobradas | 7: las 6 de `produccion-preguntas.md` y una petición anterior del mismo proceso (0.000069 USD) |
| `cost_usd` total | 0.001121 |
| `cost_per_request_usd` | 0.000160 |
| Tokens de entrada / salida | 2925 / 861 |
| `answer_cache` | 1 acierto, 5 fallos (`hit_rate` 0.17) |
| `error_rate` | 0.0, sin `model_fallback` ni `model_unavailable` |
| Latencia p50 / p95 / p99 | 0.97 / 1560.85 / 7363.35 ms (SLO p95 de 2000 ms: cumplido) |

Costo por agente (`by_agent`):

| Agente | Corridas | Errores | Costo USD | Latencia p50 ms | Latencia p95 ms |
| --- | --- | --- | --- | --- | --- |
| `supervisor` | 6 | 0 | 0.000007 | 1492.3 | 7358.3 |
| `employee_agent` | 5 | 1 | 0.000624 | 1520.1 | 7356.2 |
| `department_agent` | 2 | 0 | 0.000489 | 1114.5 | 2705.9 |
| `reviewer` | 6 | 0 | 0.000000 | 0.07 | 0.19 |

La latencia del supervisor incluye la de los especialistas que espera.

## 3. Qué se aprende de comparar las dos

- **La regla del supervisor casi no cuesta.** En 6 preguntas el supervisor gastó 0.000007 USD: solo la pregunta
  ambigua (la 4) llamó al modelo. Las otras cinco las despachó la regla o la caché, sin tokens.
- **El revisor determinista cuesta 0** y tarda menos de 1 ms.
- **La caché de respuestas se nota en dinero y en tiempo.** La pregunta repetida costó 0 en vez de 0.000085 USD y
  tardó 0.20 s en vez de 1.87 s.
- **El costo real lo domina el modelo grande.** La pregunta 3 («Compara…») fue a llama-3.3-70b por la palabra
  `compara` y costó 0.000787 USD, el **70 %** del total del proceso. Las preguntas simples con llama-3.1-8b
  costaron entre 0.000046 y 0.000085 USD.
- **El costo real por petición (0.000160 USD) es mayor que el simulado de la línea base (0.000075 USD).** Las
  muestras no son comparables. La simulada usa el precio de cada modelo con respuestas cortas y fijas. La real tiene
  pocas peticiones, una cara (70b, 6 pasos) y solo una repetida, así que la caché casi no aporta. La simulación
  sirve para comparar configuraciones; la real, para ver qué agente y qué modelo gastan.
- **Riesgo visto en la real:** una pregunta que ningún especialista puede responder con sus herramientas (la 4)
  gasta tokens y termina con el mensaje seguro. Ver «Hallazgos» en
  [produccion-preguntas.md](produccion-preguntas.md).
