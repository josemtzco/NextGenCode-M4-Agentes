# Preguntas reales contra producción (Render, modelo real)

Fecha: 2026-11-30. URL: <https://hr-assistant-is2j.onrender.com>. La persona corrió esto en su terminal; las
claves van solo en variables de entorno y no aparecen en la salida.

Las preguntas 1 a 5 se mandaron **al mismo tiempo** (`&` + `wait` en Bash), y la 6 repite la 1 después. Al final,
`GET /metrics` con la clave `monitor` dio `200` y con la clave `smoke` dio `403`. Las métricas están en
[metrics-prod.json](metrics-prod.json).

## Resumen

| # | Pregunta | `supervisor_route` | `agents_used` | Modelo | Costo USD | Tiempo |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Dame los datos de EMP-0001 | `rule:employees` | `employee_agent` | llama-3.1-8b | 0.000085 | 1.87 s |
| 2 | Quien trabaja en Ventas? | `rule:departments` | `department_agent` | llama-3.1-8b | 0.000071 | 1.37 s |
| 3 | Compara a EMP-0002 con el resto del departamento de Tecnologia | `rule:both` | `employee_agent`, `department_agent` | llama-3.3-70b (`keyword:compara`) | 0.000787 | 7.62 s |
| 4 | Quien es la persona con mas antiguedad en la empresa? | `llm:employees` | `employee_agent` | llama-3.1-8b | 0.000062 | 1.70 s |
| 5 | Mi correo es ana.prueba@example.com, en que area esta EMP-0003? | `rule:employees` | `employee_agent` | llama-3.1-8b | 0.000046 | 1.44 s |
| 6 | Dame los datos de EMP-0001 (repetida) | `cache` | `employee_agent` | — (0 tokens) | 0.000000 | 0.20 s |

## Qué muestra

- **Concurrencia entre peticiones:** las cinco peticiones simultáneas dieron 200, sin 5xx y sin 429.
- **Paralelo dentro de una petición:** la 3 usa la regla `both` y responden los dos especialistas.
- **Supervisor con LLM:** la 4 no tiene id ni departamento, así que la clasificó el modelo (`llm:employees`).
  Fue el único costo del supervisor en `/metrics` (`by_agent.supervisor.cost_usd` = 0.000007).
- **Mínimo privilegio:** cada especialista solo usó su herramienta (`get_employee` o `search_by_department`).
- **PII:** el correo de la 5 no aparece en la respuesta, y `/metrics` cuenta `pii_detections.email = 1`.
- **Caché de respuestas:** la 6 sale de la caché, con costo 0 y 0.20 s, contra 1.87 s de la primera.
- **Revisor:** las seis respuestas pasan (`review.passed = true`).

## Hallazgos

- **La 4 da el mensaje seguro.** El supervisor la mandó a `employee_agent`, que solo tiene `get_employee` y no
  puede listar a todos. Llamó dos veces a la herramienta y terminó con «No pude completar la respuesta». En
  `/metrics` cuenta como `by_agent.employee_agent.errors = 1`. Es una pregunta que ningún especialista puede
  responder con sus herramientas: el sistema no inventa, pero tampoco responde.
- **La 3 parte de una premisa falsa.** EMP-0002 está en Ventas, no en Tecnología. La respuesta lo dice y lista al
  departamento de Tecnología con datos que vienen de las herramientas.
- **La 5:** el modelo dice «la área» y que Marta Ruiz está «en estado de baja». El estado coincide con los datos.
- **En la página web, con historial, el modelo inventó datos y el revisor los dejó pasar.** La persona repitió
  las preguntas en la página ([capturas/hr-assistant-website-agentes.png](capturas/hr-assistant-website-agentes.png)).
  Por terminal, cada pregunta va sin historial; la página manda la conversación completa
  (`app/static/index.html`). Ahí, dos respuestas salieron sin llamar a ninguna herramienta:
  - «Dame los datos de EMP-0001» → «Ana Gómez, Gerente de Recursos Humanos, desde 2018». El dato real es Ana López,
    Analista de datos, desde 2019.
  - «… en que area esta EMP-0003?» → «el área de Desarrollo de Software». Esa área no existe en los datos.
  - En la pregunta 3, el especialista de empleados respondió que no tiene «la herramienta compare_employee» en vez
    de usar `get_employee`.

  **Por qué pasa el revisor:** la regla de `spec/05-reto.md` (punto 1.4) da por bueno un `EMP-xxxx` que aparece en
  la pregunta, aunque ninguna herramienta lo haya devuelto, y el producto la implementa tal cual
  (`app/reviewer.py`, `ungrounded_ids`). Una respuesta inventada sobre el empleado por el que se preguntó pasa la
  revisión.
  **Corrección posible (no hecha):** exigir que, si la respuesta cita un `EMP-xxxx`, haya una salida de herramienta
  con ese id, o que el especialista llame a su herramienta antes de responder. Le tocaría a `architect` (spec) y
  a `developer` en otra vuelta de la fábrica. Por falta de tiempo, queda como riesgo abierto.

## Salida tal cual

```text
{"answer":"En el departamento de Ventas trabaja Luis Pérez, quien se desempeña como Ejecutivo de cuenta desde el 19 de julio de 2021 y actualmente tiene un estado de activo.","steps":2,"tools_used":["search_by_department"],"input_tokens":291,"output_tokens":151,"request_id":"c8b5c254-0480-47bd-a9b5-1185172c15ab","model":"@cf/meta/llama-3.1-8b-instruct-fast","route":"simple","cached_calls":0,"cost_usd":0.000071079,"agents_used":["department_agent"],"supervisor_route":"rule:departments","review":{"passed":true,"issues":[]}}
[2] http=200 t=1.372842s
{"answer":"El empleado EMP-0001 se llama Ana López, es Analista de datos en Tecnología y se unió a la empresa el 4 de marzo de 2019. Actualmente, su estado es activo.","steps":2,"tools_used":["get_employee"],"input_tokens":290,"output_tokens":188,"request_id":"2b9f9413-2b45-4ebe-a6a2-35f51e6a4b09","model":"@cf/meta/llama-3.1-8b-instruct-fast","route":"simple","cached_calls":0,"cost_usd":0.00008524200000000001,"agents_used":["employee_agent"],"supervisor_route":"rule:employees","review":{"passed":true,"issues":[]}}
[1] http=200 t=1.867481s
{"answer":"Marta Ruiz, la empleada con el ID EMP-0003, se encuentra en la área de Tecnología y actualmente se encuentra en estado de baja.","steps":2,"tools_used":["get_employee"],"input_tokens":302,"output_tokens":85,"request_id":"c01b72ed-f40b-409c-a51c-9c946a34d980","model":"@cf/meta/llama-3.1-8b-instruct-fast","route":"simple","cached_calls":0,"cost_usd":0.00004623,"agents_used":["employee_agent"],"supervisor_route":"rule:employees","review":{"passed":true,"issues":[]}}
[5] http=200 t=1.444742s
{"answer":"No pude completar la respuesta. Intenta con una pregunta más concreta.","steps":4,"tools_used":["get_employee","get_employee"],"input_tokens":604,"output_tokens":91,"request_id":"8754948b-a1c5-4879-adf7-97378aa3b443","model":"@cf/meta/llama-3.1-8b-instruct-fast","route":"simple","cached_calls":0,"cost_usd":0.000062124,"agents_used":["employee_agent"],"supervisor_route":"llm:employees","review":{"passed":true,"issues":[]}}
[4] http=200 t=1.695617s
{"answer":"Luis Pérez es un Ejecutivo de cuenta en Ventas, no en Tecnologia, por lo que no se puede comparar con el resto del departamento de Tecnologia.\nEl empleado EMP-0002 no se encuentra en la lista de empleados del departamento de Tecnologia. Los empleados del departamento son: EMP-0001 Ana López, EMP-0003 Marta Ruiz y EMP-0004 Jorge Díaz.","steps":6,"tools_used":["get_employee","search_by_department"],"input_tokens":1147,"output_tokens":200,"request_id":"e0490ee3-5941-4aa2-9a49-cce772d50536","model":"@cf/meta/llama-3.3-70b-instruct-fp8-fast","route":"keyword:compara","cached_calls":0,"cost_usd":0.0007866710000000001,"agents_used":["employee_agent","department_agent"],"supervisor_route":"rule:both","review":{"passed":true,"issues":[]}}
[3] http=200 t=7.617353s
{"answer":"El empleado EMP-0001 se llama Ana López, es Analista de datos en Tecnología y se unió a la empresa el 4 de marzo de 2019. Actualmente, su estado es activo.","steps":0,"tools_used":["get_employee"],"input_tokens":0,"output_tokens":0,"request_id":"0d0538c9-a728-406f-9eac-2fe20bd2f585","model":"@cf/meta/llama-3.1-8b-instruct-fast","route":"simple","cached_calls":0,"cost_usd":0.0,"agents_used":["employee_agent"],"supervisor_route":"cache","review":{"passed":true,"issues":[]}}
[6] http=200 t=0.196700s
metrics con monitor: 200
metrics con smoke: 403
```
