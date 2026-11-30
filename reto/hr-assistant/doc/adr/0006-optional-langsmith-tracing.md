# 0006. Trazas de LangSmith opcionales y privadas por omisión

Estado: propuesto

## Contexto

Las trazas ayudan a ver cada vuelta del agente, pero dependen de un servicio externo y de una clave. El producto
debe funcionar igual sin ella, sin intentar conectarse, y no debe filtrar preguntas ni respuestas.

## Decisión

- `tracing.py` expone `build_tracer(config)`. Si `LANGSMITH_TRACING=true` y existe `LANGSMITH_API_KEY`
  devuelve un trazador basado en `langsmith.traceable`; si no, uno nulo que deja las funciones tal cual.
  `langsmith` se importa solo dentro de la rama activa.
- `create_app()` envuelve con el trazador la corrida del agente (`chain`), `complete` del modelo (`llm`) y
  cada herramienta (`tool`), con `request_id` en los metadatos. El agente y el modelo no importan `langsmith`.
- `HIDE_INPUTS`/`HIDE_OUTPUTS` (por omisión `true`) se pasan al cliente de LangSmith para vaciar entradas y
  salidas.
- `config.py` solo guarda si la clave existe (booleano), nunca su valor; la lee el cliente de LangSmith.

## Consecuencias

- Sin clave, cero red y cero dependencia en tiempo de ejecución; las pruebas usan el trazador nulo o uno falso.
- Con las opciones por omisión, LangSmith ve estructura, tiempos y metadatos, no texto de las personas.
- Si LangSmith falla, la petición no debe fallar: el trazador activo se prueba con un cliente falso.
