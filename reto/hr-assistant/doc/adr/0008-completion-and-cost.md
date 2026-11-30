# 0008. `complete` devuelve `Completion` y el costo se calcula fuera del agente

Estado: propuesto. Modifica el ADR 0002: reemplaza el tipo de retorno de `complete`. La interfaz sigue siendo
`complete(messages)`.

## Contexto

Para cobrar bien hay que saber, por cada llamada, cuántos tokens usó y si salió del caché de AI Gateway, porque
una llamada cacheada no cuesta. La tupla `(text, input_tokens, output_tokens)` no tiene dónde decir eso. Además,
los precios cambian y no deben estar en el código.

## Decisión

- `llm.py` define `Completion(text, input_tokens, output_tokens, cached)`, un `NamedTuple`. `FakeModel` y
  `GatewayModel` lo devuelven. `FakeModel` recibe un `name` y siempre responde `cached=False`.
- El agente suma en `AgentResult` los tokens totales, los tokens cobrables (los de llamadas no cacheadas) y
  `cached_calls`. No conoce precios ni nombres de modelo.
- `costs.py` carga `PRICES_PATH` en una `PriceTable` y calcula
  `cost_usd = (in * precio_in + out * precio_out) / 1_000_000` con el modelo que eligió el enrutador. `/ask` lo
  devuelve y `Metrics` lo acumula.

## Consecuencias

- Los dobles de prueba que devolvían tuplas de 3 se actualizan a `Completion`.
- El modelo simulado tiene costo según su nombre, así que las palancas se miden sin red ni cuota.
- Si un modelo configurado no tiene precio, la aplicación no arranca, en lugar de reportar costo 0.
