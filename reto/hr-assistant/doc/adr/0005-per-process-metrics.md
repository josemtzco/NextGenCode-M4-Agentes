# 0005. Métricas en memoria por proceso

Estado: propuesto

## Contexto

Se pide `GET /metrics` con conteo, tasa de error, p50/p95 de latencia, tokens y cumplimiento del SLO, sin
agregar base de datos ni librerías. La API es sin estado (ADR 0001).

## Decisión

- `observability.py` tiene una clase `Metrics` en memoria, una por aplicación, creada en `create_app()` e
  inyectable en pruebas. Protegida con un `threading.Lock` porque FastAPI corre las rutas síncronas en hilos.
- Cuenta todas las peticiones; `error_rate` = respuestas 5xx / peticiones (0.0 si no hay peticiones).
- Guarda las últimas 1000 latencias (`collections.deque(maxlen=1000)`); p50 y p95 por rango más cercano sobre
  esa ventana (0 si está vacía). Los tokens se acumulan desde cada `agent_run`.
- `slo.met` es `p95 < SLO_P95_MS`. La respuesta incluye `pid` para saber de qué copia vienen los números.

## Consecuencias

- No rompe "sin estado": las métricas son de operación, no de negocio; perderlas al reiniciar es aceptable.
- Cada copia reporta solo lo suyo; para el total se suman por `pid` o se usan los logs JSON.
- Memoria acotada por la ventana; el p95 refleja tráfico reciente, no todo el historial.
