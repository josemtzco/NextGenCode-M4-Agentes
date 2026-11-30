# Prueba de carga

Las dos corridas usan `scripts/load_test.py` del producto (httpx + asyncio). La clave va solo por variable de
entorno y nunca queda en los reportes.

## 1. Local, con el modelo simulado (compuerta `load`)

Comando: `uv run python -m verification load`, desde `reto/`. Levanta el producto con `MODEL_PROVIDER=fake` y
manda dos ráfagas. Salida completa: [gates/load.txt](gates/load.txt). Reporte:
[load-report-local.json](load-report-local.json).

| Ráfaga | Peticiones | 200 | 429 | 5xx | Errores de red | p50 ms | p95 ms | Máx. ms | Peticiones/s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Normal | 100 | 100 | 0 | 0 | 0 | 46.8 | 76.8 | 85.5 | 180.7 |
| Abuso | 40 | 20 | 20 | 0 | 0 | 9.9 | 45.5 | 47.5 | 444.0 |

- Criterio: la ráfaga normal no da 5xx ni 429 y su p95 queda bajo el SLO de 2000 ms; la de abuso da 429 sin 5xx.
- Resultado: `passed: true` y `problems: []`.

## 2. Producción en Render, con el modelo real

Comando, desde `reto/product/` y con la clave en `LOAD_API_KEY`:
`uv run python scripts/load_test.py https://hr-assistant-is2j.onrender.com`. Lo corrió la persona en su terminal.
Reporte: [load-report-render.json](load-report-render.json) (en el producto es `load-report.json`; `snapshot.py`
lo deja fuera de la copia `hr-assistant/`).

| Peticiones | Concurrencia | 200 | 429 | 5xx | Errores de red | p50 ms | p95 ms | Máx. ms | Peticiones/s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 50 | 5 | 28 | 22 | 0 | 0 | 98.8 | 1777.9 | 3139.8 | 15.5 |

- Criterio de la fase 4: 0 respuestas 5xx. Se cumple.
- Los 429 son esperados: las 50 peticiones usan la misma clave y el límite es de 30 por minuto por cliente.
- El p95 está bajo 2000 ms, pero cerca. Las respuestas que van al modelo real (Workers AI a través del AI
  Gateway) tardan segundos; las que el límite corta en 429 o que salen de la caché tardan milisegundos, y eso
  baja el p50.

## Prueba de humo en producción

Comando, desde `reto/` y con la clave en `SMOKE_API_KEY`:
`uv run python -m verification production https://hr-assistant-is2j.onrender.com`. Salida:
[gates/production.txt](gates/production.txt).
