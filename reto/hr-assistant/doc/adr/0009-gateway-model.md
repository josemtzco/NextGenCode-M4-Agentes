# 0009. Modelo real por AI Gateway con `httpx` inyectable y fallo como 502

Estado: propuesto. Modifica el ADR 0002: agrega el proveedor `gateway` junto a `fake`.

## Contexto

El modelo real es Workers AI a través de AI Gateway, con un endpoint compatible con OpenAI. Necesita un token
secreto, puede fallar o tardar, y las pruebas no deben tocar la red ni gastar cuota. Los gateways nuevos de
Cloudflare exigen autenticación propia y no permiten apagarla: sin el encabezado `cf-aig-authorization` responden
`401` (`AiGatewayError 2009`), aunque el token de Workers AI sea válido.

## Decisión

- `GatewayModel(name, config, client)` usa un `httpx.Client` con tiempo límite. Las pruebas inyectan uno con
  `httpx.MockTransport`. Manda `{model, messages, max_tokens, temperature}`, el encabezado `Authorization: Bearer`
  y, si `CACHE_TTL_SECONDS > 0`, el encabezado `cf-aig-cache-ttl`. Lee `usage` y `cf-aig-cache-status`.
- Si `CF_AIG_TOKEN` tiene valor, cada llamada lleva además `cf-aig-authorization: Bearer {CF_AIG_TOKEN}` (gateway
  autenticado). Si está vacía, ese encabezado no se manda. Es opcional también con `gateway`: su ausencia no impide
  arrancar, porque los gateways sin autenticación siguen funcionando con solo `Authorization`.
- Antepone un prompt de sistema con el protocolo JSON y las herramientas. Si la respuesta no es JSON, intenta
  extraer el primer objeto y, si no hay, la toma como `answer`.
- Cualquier fallo (red, tiempo agotado, estado distinto de 2xx o cuerpo incompleto) lanza `ModelUnavailable`.
  `/ask` la convierte en `502 {"detail": "model unavailable", "request_id"}` y emite `error` con el tipo.
- Con `MODEL_PROVIDER=gateway`, faltar `CF_ACCOUNT_ID`, `CF_GATEWAY_ID` o `CF_API_TOKEN` impide arrancar.
- Los dos tokens (`CF_API_TOKEN` y `CF_AIG_TOKEN`) son secretos: viven en `Config` con `repr=False`, solo viajan en
  sus encabezados y nunca aparecen en el log, en los mensajes de `ModelUnavailable` o `ConfigError` ni en las
  trazas. Los errores nombran la variable o el estado HTTP, nunca el valor.

## Consecuencias

- El agente y la API no cambian al pasar de `fake` a `gateway`. Solo cambia `build_models`.
- Un fallo del proveedor se ve como 502 (no es culpa del producto) y no como 500. Un gateway autenticado sin
  `CF_AIG_TOKEN` (o con uno inválido) también se ve como 502: el producto arranca, pero cada llamada recibe 401.
  Para diagnosticarlo, el evento `error` registra el estado (`401`), no el token.
- Hay un segundo secreto que gestionar: va en `.env` y en los secretos del despliegue, nunca en `.env.example` con
  valor. Las pruebas unitarias deben comprobar que el encabezado aparece solo cuando hay valor, y que el token no
  sale en `repr(config)` ni en el texto de los errores.
- Tolerar respuestas sin JSON evita que el bucle se agote por formato, pero puede dejar pasar respuestas pobres.
  Eso lo mide `evaluate` con el modelo real cuando se corra contra el gateway.
