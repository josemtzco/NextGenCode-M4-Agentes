# 0002. Interfaz de modelo `complete(messages)` con proveedores intercambiables

Estado: propuesto; modificado por 0008, 0009 y 0013

## Contexto

El producto debe poder cambiar de proveedor de modelo sin tocar el agente. Las pruebas necesitan respuestas
deterministas, sin red ni costo, y en producción se usa un modelo real.

## Decisión

- `llm.py` define la interfaz `LanguageModel` con un único método `complete(messages)`. Devuelve un `Completion`
  con el texto de la respuesta (un objeto JSON según el protocolo), los tokens de entrada y salida y si salió del
  caché (tipo de retorno definido en 0008).
- Hay dos implementaciones, elegidas con `MODEL_PROVIDER`: `FakeModel` (`fake`, por omisión, reglas fijas sin
  red) y `GatewayModel` (`gateway`, Workers AI por AI Gateway, definido en 0009). Cualquier otro valor impide
  arrancar con `ConfigError`.
- `build_models(config, departments)` devuelve un diccionario con un modelo por nombre: uno para `MODEL_SMALL` y
  otro para `MODEL_LARGE`, ambos del proveedor configurado. Desde el ADR 0013, `build_role_models` lo repite
  para cada papel y `create_app()` lo entrega a `_ModelPool`; los agentes se crean en cada petición (ver 0007).

## Consecuencias

- El agente depende solo de la interfaz; agregar un proveedor es una nueva clase y una rama en `build_models`.
- Las pruebas del agente pueden usar modelos guionizados para forzar JSON inválido o el tope, y `create_app()`
  acepta un modelo inyectado que atiende a todos los papeles y a los dos nombres.
- El conteo de tokens de `FakeModel` es aproximado (palabras); su costo se calcula con el precio del modelo cuyo
  nombre lleva, pero no estima el costo real. Con `gateway` los tokens salen de `usage`.
