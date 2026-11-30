# 0017. Caché de respuestas en el proceso, LRU con TTL

Estado: propuesto.

## Contexto

El personal de RH repite preguntas sueltas («¿Quién es EMP-0004?»). La caché del gateway (sesión 3) ahorra
llamadas idénticas al modelo, pero no los pasos del agente ni las herramientas, y no funciona con el modelo
simulado. Guardar respuestas no debe volver a la API con estado entre clientes ni guardar datos personales.

## Decisión

- `answer_cache.py`: LRU con TTL, en memoria del proceso. `ANSWER_CACHE_TTL_SECONDS` (0: apagada) y
  `ANSWER_CACHE_SIZE` (256). El TTL usa el reloj inyectado y el acceso va con un `threading.Lock`.
- Llave: la pregunta sin espacios a los lados, con espacios colapsados y sin distinguir mayúsculas.
- Se busca después de la limpieza, la PII y el guardrail, y antes del supervisor. Solo se guardan preguntas sin
  historial y sin PII de entrada, con `review.passed` en `true`. Un 422, 403 o 429 nunca entra.
- Un acierto no llama al modelo: repite `answer`, `tools_used`, `model`, `route`, `agents_used` y `review`;
  `steps`, tokens, `cached_calls` y `cost_usd` valen 0, `supervisor_route` vale `cache` y el `request_id` es el
  nuevo. `/metrics` expone `hits`, `misses`, `size` y `hit_rate`.

## Alternativas

- Redis u otra caché compartida: aciertos entre réplicas, pero otro servicio que pagar y asegurar.
- Llave semántica con embeddings: más aciertos, pero cuesta una llamada y puede devolver la respuesta de otra
  pregunta.
- Solo la caché del gateway: no ahorra herramientas ni pasos y no se mide con el modelo simulado.

## Consecuencias

- Cada réplica tiene su caché; al reiniciar se vacía. Es aceptable: es una optimización, no un dato.
- Un cambio en `data/employees.json` puede tardar hasta el TTL en verse (300 s en producción).
- Las respuestas guardadas son las mismas para todos los clientes; solo entran preguntas sin datos personales.
- El ahorro real lo mide `verification evaluate` y lo explica `doc/cost-report.md`, que es de `costs`.
