# 0010. Clave por cliente y límite de peticiones en un middleware que falla cerrado

Estado: propuesto. Complementa el ADR 0004 (el log gana el campo `client`) y el ADR 0005 (el límite también es
por proceso).

## Contexto

`/ask` y `/metrics` deben pedir `X-API-Key` y limitar las peticiones por cliente. Una clave no puede aparecer en
el log, en la traza ni en un error. Si la autenticación fuera una dependencia de FastAPI, un cuerpo inválido
podría responder 422 antes que 401, y se leería el cuerpo de alguien sin clave.

## Decisión

- `security.py` tiene `parse_api_keys` -> `ApiKeys` y `RateLimiter`. La comparación usa `hmac.compare_digest`
  contra todas las claves. Los errores de formato dicen la posición y el largo de la entrada, nunca su valor.
- Un middleware de acceso protege solo `/ask` y `/metrics`. Primero autentica y responde 401 con texto fijo.
  Después aplica el límite y responde 429 con `Retry-After`. Por último guarda `request.state.client`. Se
  registra dentro del middleware de observabilidad, así 401 y 429 quedan en el log y llevan `X-Request-ID`.
- El límite es una ventana deslizante de 60 s por cliente, medida con el `Clock` inyectado
  (`monotonic_ms`). Las peticiones rechazadas no cuentan. `Retry-After` se redondea hacia arriba, con mínimo 1.
- Falla cerrado: con `API_KEYS` vacía, toda petición protegida da 401.
- `client` va en `request`, `agent_run`, `audit` y en los metadatos de la traza. La clave no va en ninguno.

## Consecuencias

- Las pruebas de sesiones anteriores tienen que mandar una clave (`conftest`).
- El límite vive en memoria de cada proceso: con N copias, el límite real es N veces mayor. Para que sea global
  haría falta un almacén compartido, como Redis. No se agrega ahora porque Render free corre una sola copia.
- La memoria está acotada: solo cuentan los clientes autenticados, con `RATE_LIMIT_PER_MINUTE` marcas cada uno.
