# 0004. Id por petición y log JSON sin texto de las personas

Estado: propuesto

## Contexto

Hay que poder responder "qué pasó con la petición X" corriendo varias copias sin estado. Los logs se mezclan
entre procesos y las preguntas pueden traer datos personales de empleados.

## Decisión

- Un middleware ASGI en `main.py` asigna el `request_id` (el de `X-Request-ID` si llega, si no un UUID4), lo
  guarda en `request.state`, lo devuelve en el encabezado de toda respuesta (incluidas 422 y 500) y emite el
  evento `request` con `method`, `path`, `status` y `latency_ms`.
- El mismo middleware atrapa cualquier excepción: emite `error` solo con el tipo (`type(exc).__name__`) y
  responde `500 {"detail": "internal error", "request_id": ...}`.
- `observability.py` tiene un `JsonLogger` que escribe una línea JSON por evento en `stdout` con `ts`
  (ISO 8601 UTC), `service`, `event` y `request_id`. La hora y la latencia salen de un `Clock` inyectado.
- El agente no conoce el logger: recibe un callback `on_tool_call(tool, args)` que `main.py` conecta al evento
  `audit`. `agent_run` registra solo conteos (`question_chars`, `history_messages`, `steps`, `tools`, tokens,
  `stopped`), nunca la pregunta ni la respuesta.

## Consecuencias

- Una persona busca el `request_id` en los logs de todas las copias y ve la historia completa de la petición.
- Pruebas deterministas: se inyectan un reloj fijo y un flujo en memoria y se compara el JSON exacto.
- `audit` sí lleva `args` (ids de empleado, departamentos): es el rastro que pide la auditoría, no texto libre.
