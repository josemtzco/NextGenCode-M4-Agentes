# Reporte de la fábrica: hr-assistant (reto M4)

## Estado: LISTA

- URL pública: <https://hr-assistant-is2j.onrender.com>
- Repositorio: `hr-assistant` (commit `47d840f` en `main`)
- Aprobaciones de la persona: plan (primera vuelta, 0 rechazos) y publicación (`output/approved.txt`)

## Correcciones, vueltas de QA y triage

| Bucle | Usado | Tope |
| --- | --- | --- |
| Rechazos del plan | 0 | 2 |
| Correcciones en compuertas | 1 (`qa`: 5 avisos de pylint en `tests/`, corrigió `qa-unit`) | 2 |
| Vueltas de `qa-style` | 2 (CAMBIOS con 4 hallazgos, luego APROBADO) | 2 |
| Ciclos de triage | 0 | 2 |

## Evaluate

| Configuración | Calidad | Costo USD | Costo por petición USD | Tokens de entrada | Aciertos de caché |
| --- | --- | --- | --- | --- | --- |
| baseline | 100% | 0.001790 | 0.00007459 | 2142 | 0 |
| optimized | 100% | 0.000184 | 0.00000768 | 1282 | 8 |

Ahorro: 89.7 %

## Load (local, modelo simulado)

- Ráfaga normal: 100 peticiones, 100 OK, 0 respuestas 429, 0 respuestas 5xx; p50 de 47.9 ms y p95 de 76.5 ms.
- Ráfaga de abuso: 40 peticiones, 20 OK, 20 respuestas 429, 0 respuestas 5xx; p50 de 8.0 ms y p95 de 43.9 ms.
- Carga contra Render (la corrió la persona; `product/load-report.json`): 50 peticiones con concurrencia
  de 5, 28 OK, 22 respuestas 429, 0 respuestas 5xx y 0 errores de red. Latencia: p50 de 98.8 ms, p95 de
  1777.9 ms y máximo de 3139.8 ms; 15.5 peticiones por segundo. Los 429 vienen del límite de 30 por minuto
  por cliente.

## Bitácora

1. Inicio: `product/app/` existe; `output/activity.jsonl` vacío.
2. Plan: `architect` escribió `output/plan.md`, `doc/architecture.md` y los ADR 0013 a 0017.
3. Aprobación del plan: la persona respondió «si» en la primera vuelta.
4. Pruebas primero: `qa-unit` agregó 40 pruebas; `unit` en rojo (40 fallan y 160 pasan), como se esperaba.
5. Multi-agente: `developer` implementó el punto 1 (supervisor, especialistas, revisor, reintentos y respaldo).
6. Costos: `costs` implementó el punto 3 (prompt por papel, caché de respuestas y `doc/cost-report.md`).
7. En paralelo:
   - `security` implementó el punto 2 (PII, guardrails, scopes y auditoría).
   - `deploy` preparó el punto 5 (compose, `load_test.py`, `secrets` y `pip-audit` en el CI, `render.yaml`).
   - `qa-e2e` agregó 2 pruebas de punta a punta, 8 en total.
8. Observabilidad: `observability` implementó el punto 4 (árbol de trazas, `agent_run` por agente y `/metrics`).
9. Compuertas, primera pasada: `unit` y `contract` OK; `qa` FAIL. Corrección 1 a cargo de `qa-unit`.
10. Compuertas, segunda pasada: las seis en OK.
11. `qa-style`, primera vuelta: CAMBIOS con 4 hallazgos.
    - `architect`: ADR 0007 y 0012 desactualizados.
    - `security`: referencias de `doc/security.md` y una nota vieja del checklist.
    - `observability`: referencias de `doc/observability.md`.
    - `qa-unit`: 13 pruebas de configuración nueva.
    - El archivo `app/_metrics_tail.tmp` lo borró la persona, porque ningún agente podía borrarlo.
12. Compuertas, tercera pasada: las seis en OK, con `unit` en 213 pruebas.
13. `qa-style`, segunda vuelta: APROBADO.
14. Aprobación para publicar: la persona respondió «si» y se escribió `output/approved.txt`.
15. Publicación: `scripts/publish.py hr-assistant` dio OK y el push a `main` salió bien.
16. Prueba de humo: la persona la corrió en su terminal con `SMOKE_API_KEY`, porque la variable no llega al shell del orquestador. Los tres chequeos pasaron.

## Pendientes y observaciones

- `docker compose up` no se probó en local; la imagen la construye el trabajo `docker` del CI.
- Sugerencias de `deploy`:
  - fijar las versiones de `requirements.txt`;
  - separar las dependencias de desarrollo en `requirements-dev.txt`.
- `costs` dejó en la caché una barrera propia contra PII (`may_hold_personal_data`) como segunda defensa, además de la detección de `security`.

## Enlaces

- Pipeline: [output/pipeline.md](pipeline.md)
- Salidas de las compuertas: [output/gates/](gates/)
- Revisión de QA: [output/qa-review.md](qa-review.md)
- Plan: [output/plan.md](plan.md)
