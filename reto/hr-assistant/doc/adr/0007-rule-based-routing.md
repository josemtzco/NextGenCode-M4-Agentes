# 0007. Enrutamiento por regla en código; modelos por papel y agentes por petición

Estado: propuesto; modificado por 0013 (modelos por papel y agentes por petición) y 0015 (reintentos y respaldo)

## Contexto

La mayoría de las preguntas son simples (un empleado, un departamento) y no necesitan el modelo de 70B, que
cuesta unas 6 veces más. La spec pide que el modelo se elija con una regla en código, no con otro modelo, y que
el motivo se devuelva en `route`.

## Decisión

- `router.py` expone `route(question, config) -> Route(model, reason)`. Es una función pura, sin red. Revisa en
  orden `ROUTING=false`, el largo mayor que `ROUTER_MAX_CHARS` y las palabras clave (como subcadena sobre el
  texto en minúsculas y sin acentos). Si nada aplica, el motivo es `simple`.
- `Route.model` es el modelo principal de la petición. La decisión original era que `create_app()` construyera un
  `Agent` por modelo y que `/ask` eligiera uno; el ADR 0013 la reemplaza:
  - `create_app()` arma un `_ModelPool` (`app/main.py`) con un modelo por papel (`agent`, `supervisor`,
    `employee_agent`, `department_agent`) y por nombre (`MODEL_SMALL` y `MODEL_LARGE`), con
    `build_role_models` de `app/llm.py`.
  - En cada petición, el `Supervisor` o el `SingleAgentTeam` (`app/supervisor.py`) crea sus agentes y pide a
    `RequestHooks.model_for(papel, Route.model)` el modelo de cada uno. `_ModelPool.build` lo envuelve en
    `ResilientModel` (ADR 0015) y en `TracedModel`. El agente no cambia: sigue recibiendo un solo modelo.
- La ventana de historial (`HISTORY_WINDOW`) se aplica en `/ask`, antes del equipo y solo al historial del
  cliente.

## Consecuencias

- El enrutador se prueba sin servidor. El motivo queda en la respuesta y en el log `agent_run`.
- Una regla fija puede equivocarse. Si se equivoca hacia el modelo grande, solo cuesta más. Si se equivoca hacia
  el chico, `evaluate` lo detecta como baja de calidad.
- Para agregar un tercer modelo basta otra entrada por papel en `build_role_models` y otra en la tabla de
  precios; la regla de respaldo de `_ModelPool.build` también tendría que elegir entre más de dos.
