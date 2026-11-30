# 0003. Un solo agente con bucle con tope y protocolo JSON

Estado: propuesto

## Contexto

El agente decide entre pedir una herramienta o responder. Sin límite, un modelo que siempre pide herramientas
o devuelve JSON inválido dejaría la petición colgada o con costo ilimitado.

## Decisión

Un solo agente con dos herramientas de solo lectura (`get_employee`, `search_by_department`). El bucle corre a
lo sumo `AGENT_MAX_STEPS` vueltas (por omisión 3, validado mayor que cero al arrancar). Cada vuelta cuenta
aunque la respuesta del modelo sea inválida; en ese caso, o si la herramienta no existe, el error se devuelve
al modelo como `Resultado de la herramienta: ...` en lugar de lanzar una excepción. Al llegar al tope sin
respuesta se devuelve exactamente `No pude completar la respuesta. Intenta con una pregunta más concreta.`

## Consecuencias

- Latencia y costo acotados por petición.
- Una pregunta que necesite muchas herramientas puede quedarse sin respuesta; se mitiga subiendo el tope.
- Agregar herramientas solo requiere registrarlas en el agente y el directorio.
