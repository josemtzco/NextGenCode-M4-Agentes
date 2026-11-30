# 0007. Enrutamiento por regla en código, con un agente por modelo

Estado: propuesto

## Contexto

La mayoría de las preguntas son simples (un empleado, un departamento) y no necesitan el modelo de 70B, que
cuesta unas 6 veces más. La spec pide que el modelo se elija con una regla en código, no con otro modelo, y que
el motivo se devuelva en `route`.

## Decisión

- `router.py` expone `route(question, config) -> Route(model, reason)`. Es una función pura, sin red. Revisa en
  orden `ROUTING=false`, el largo mayor que `ROUTER_MAX_CHARS` y las palabras clave (como subcadena sobre el
  texto en minúsculas y sin acentos). Si nada aplica, el motivo es `simple`.
- `create_app()` construye un `Agent` por modelo (`MODEL_SMALL` y `MODEL_LARGE`), cada uno con su modelo trazado.
  `/ask` elige el agente según `Route.model`. El agente no cambia: sigue recibiendo un solo modelo.
- La ventana de historial (`HISTORY_WINDOW`) se aplica en `/ask`, antes del agente y solo al historial del
  cliente.

## Consecuencias

- El enrutador se prueba sin servidor. El motivo queda en la respuesta y en el log `agent_run`.
- Una regla fija puede equivocarse. Si se equivoca hacia el modelo grande, solo cuesta más. Si se equivoca hacia
  el chico, `evaluate` lo detecta como baja de calidad.
- Para agregar un tercer modelo basta otra entrada en el diccionario de agentes y en la tabla de precios.
