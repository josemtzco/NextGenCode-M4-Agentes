# 0015. Reintentos con espera exponencial y modelo de respaldo

Estado: propuesto.

## Contexto

Workers AI puede fallar por momentos (tiempo agotado, 5xx). En la sesión 3 cualquier fallo devolvía `502`. Con un
supervisor y dos especialistas por petición, hay más llamadas y más probabilidad de que una falle.

## Decisión

- `resilience.py` envuelve cada modelo en un `ResilientModel` con la misma interfaz `complete(messages)`.
- Ante `ModelUnavailable` reintenta con el mismo modelo hasta `MODEL_RETRIES` veces (0 a 5). Antes del intento
  `n` espera `RETRY_BACKOFF_MS * 2 ** (n - 1)` ms (200 y 400 por omisión) con una función `sleep` inyectada.
- Si sigue fallando pasa al otro modelo (`MODEL_SMALL` y `MODEL_LARGE`) con la misma política y emite el evento
  `fallback` con `agent`, `from_model`, `to_model` y `error_type`.
- Si los dos fallan, `ModelUnavailable` sube y `/ask` responde `502 {"detail": "model unavailable"}` como antes.
- `Completion` lleva el modelo que respondió y el costo se calcula por llamada con ese precio.

## Alternativas

- Reintentar sin espera: satura al proveedor justo cuando falla.
- Solo respaldo, sin reintentos: un fallo pasajero sube al modelo caro sin necesidad.
- Circuit breaker compartido: útil con mucho tráfico, pero agrega estado entre peticiones en una API sin estado.

## Consecuencias

- Menos `502` visibles; a cambio, una petición con fallos puede tardar hasta unos segundos más y romper el SLO.
- Un respaldo de `MODEL_SMALL` a `MODEL_LARGE` cuesta más; el evento `fallback` y la métrica `model_fallback`
  lo hacen visible.
- Las pruebas no esperan: `sleep` y el reloj se inyectan.
