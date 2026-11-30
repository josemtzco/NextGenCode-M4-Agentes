# 0013. Supervisor con despacho por regla y especialistas con una herramienta

Estado: propuesto. Modifica el ADR 0007: los modelos se arman por papel y los agentes se crean en cada petición.

## Contexto

El agente único tiene las dos herramientas aunque cada pregunta use una. Un modelo que puede llamar cualquier
herramienta amplía lo que un error o una inyección pueden hacer, y su prompt describe herramientas que no usa.
Hay preguntas que piden un empleado y un departamento a la vez, y responderlas en serie duplica la latencia.

## Decisión

- `Agent` recibe `tools=` y `name=`. Una herramienta fuera de la lista se trata como desconocida y no se ejecuta.
  Por omisión tiene las dos, así que el agente de la sesión 4 no cambia.
- `EmployeeAgent` (`employee_agent`) solo tiene `get_employee`; `DepartmentAgent` (`department_agent`), solo
  `search_by_department`.
- El `supervisor` decide con una regla en código sobre la pregunta limpia y redactada: id `EMP-\d{4}`,
  departamento conocido (sin acentos ni mayúsculas) o los dos. Solo si la regla no decide llama a `MODEL_SMALL`
  con `Clasifica la pregunta: `; una respuesta inválida vale `none` y responde el mensaje de ayuda.
- Con los dos, corren en paralelo con `ThreadPoolExecutor`; cada tarea se lanza con
  `contextvars.copy_context()` para heredar la traza. La respuesta une las dos, empleados primero, sin otra
  llamada al modelo. Pasos, herramientas, tokens y costo se suman.
- `MULTI_AGENT=false` conserva el agente único (`agents_used: ["agent"]`, `supervisor_route: "single"`).
- Ya no hay un `Agent` por modelo armado en `create_app()` (ADR 0007). `create_app()` arma un `_ModelPool` con un
  modelo por papel y por nombre (`build_role_models`), y el `Supervisor` o el `SingleAgentTeam` crea sus agentes
  en cada petición con el modelo que le da `RequestHooks.model_for(papel, Route.model)`.

## Alternativas

- Supervisor que siempre llama al modelo: más flexible, pero cuesta una llamada por pregunta y agrega latencia.
- Combinar las respuestas con otra llamada al modelo: texto más natural, pero más costo y otra fuente de datos
  inventados.
- `asyncio` en lugar de hilos: el agente y los modelos son síncronos; reescribirlos no compensa.

## Consecuencias

- Mínimo privilegio: cada especialista solo puede leer lo suyo, y con `gateway` su prompt describe solo su
  herramienta, así que es más corto (`doc/cost-report.md`).
- Una pregunta mixta cuesta dos corridas, pero tarda lo que la más lenta. `evaluate` mide si el total baja.
- Si un especialista falla con `ModelUnavailable`, falla la petición (`502`); no hay respuestas parciales.
- `model` y `route` siguen siendo los del enrutador de la sesión 3; los especialistas usan ese modelo.
- Crear los agentes por petición evita compartir estado entre hilos y peticiones; su costo es despreciable frente
  a la llamada al modelo.
