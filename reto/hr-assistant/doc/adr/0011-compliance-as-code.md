# 0011. Compliance como código: producción se niega a arrancar

Estado: propuesto. Extiende la validación de `config.py` (ADR 0001: un valor inválido impide arrancar).

## Contexto

Las reglas de producción son tres: ni modelo simulado, ni claves débiles o ausentes, ni trazas con texto
visible. Si dependen de que alguien revise a mano, tarde o temprano se publica algo que las rompe. Además, un
`ENVIRONMENT` mal escrito no debe saltarse las reglas sin que nadie lo note.

## Decisión

- `ENVIRONMENT` acepta solo `development` o `production`. Cualquier otro valor lanza `ConfigError`.
- `compliance.py` define `check_compliance(config)`, que devuelve la lista de violaciones. Con `production`,
  `load_config` llama a `enforce_compliance`, que lanza `ConfigError` con todas las violaciones juntas.
- Las tres reglas: `MODEL_PROVIDER` no es `fake`; `API_KEYS` no está vacía y cada clave tiene 16 caracteres o
  más; si `LANGSMITH_TRACING=true`, entonces `HIDE_INPUTS` y `HIDE_OUTPUTS` son `true`.
- Los mensajes nombran la regla y, si hace falta, el cliente y el largo. Nunca la clave.
- `doc/compliance-checklist.md` tiene una tabla: regla, dónde está en el código y prueba que la comprueba.

## Consecuencias

- Un despliegue mal configurado se ve como un fallo de arranque en Render, no como un servicio inseguro en vivo.
- La regla y su prueba viven en el repositorio: cambiar la política es un cambio revisable.
- En desarrollo y en CI se puede seguir usando `fake` y claves cortas.
