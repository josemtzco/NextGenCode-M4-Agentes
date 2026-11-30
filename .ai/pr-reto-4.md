# Reto M4: sistema multi-agente en producción, construido por una fábrica de agentes

El HR Assistant de la sesión 4 (un agente, en Render) pasa a ser un sistema multi-agente. Una fábrica de agentes
(`reto/`) lo construyó a partir de [`reto/spec/05-reto.md`](https://github.com/josemtzco/NextGenCode-M4-Agentes/blob/reto-4/reto/spec/05-reto.md).
La persona aprobó el plan y la publicación; no programó el producto.

- **Producto:** [`reto/hr-assistant/`](https://github.com/josemtzco/NextGenCode-M4-Agentes/tree/reto-4/reto/hr-assistant),
  una copia sin `.git` ni secretos del repo privado del que despliega Render. En este PR toda la carpeta aparece
  como nueva, porque la línea base de la sesión 4 entra en el commit de la fase 1. Lo que cambió la fábrica se ve
  en el commit de la fase 5: [`27a600b`](https://github.com/josemtzco/NextGenCode-M4-Agentes/commit/27a600b)
  (70 archivos en `reto/hr-assistant/`).
- **Producción:** <https://hr-assistant-is2j.onrender.com>
- **Guía y tabla requisito → código → evidencia:** [`reto/README.md`](https://github.com/josemtzco/NextGenCode-M4-Agentes/blob/reto-4/reto/README.md)
- **Evidencia:** [`reto/evidencia/`](https://github.com/josemtzco/NextGenCode-M4-Agentes/tree/reto-4/reto/evidencia)
  (las capturas y lo que prueba cada una están en `capturas/README.md`)
- **Reporte final:** [`reto/REPORTE.md`](https://github.com/josemtzco/NextGenCode-M4-Agentes/blob/reto-4/reto/REPORTE.md)
  y su PDF, [`reto/evidencia/reporte-reto-m4.pdf`](https://github.com/josemtzco/NextGenCode-M4-Agentes/blob/reto-4/reto/evidencia/reporte-reto-m4.pdf)
- **Video (5 min o menos):** <https://1drv.ms/v/c/fde642590cab8199/IQAPiWsIMcxQSpS8vSMgzfGlAQRW8WyCs-rW5RYlPSXzfc0?e=n4RCtB>
- **Guion del video:** [`reto/evidencia/guion-video.md`](https://github.com/josemtzco/NextGenCode-M4-Agentes/blob/reto-4/reto/evidencia/guion-video.md)

## Por requisito

### 1. Multi-agente
- Supervisor que primero decide por regla (`EMP-\d{4}` → empleados; departamento → departamentos; los dos → en
  paralelo). El LLM solo clasifica si la pregunta es ambigua.
- `EmployeeAgent` (solo `get_employee`) y `DepartmentAgent` (solo `search_by_department`).
- Revisor determinista, y reintentos con espera exponencial y modelo de respaldo.
- Evidencia en producción: `rule:both` con los dos especialistas solapados en LangSmith, `llm:employees` para la
  pregunta ambigua, y la página muestra los agentes de cada respuesta.
- Código: `app/supervisor.py`, `app/specialists.py`, `app/reviewer.py`, `app/resilience.py` y los ADR 0013 a 0015.

### 2. Seguridad
- PII mexicana (correo, teléfono, CURP, RFC, NSS, tarjeta con Luhn y CLABE) en la entrada y en la salida, con
  `PII_MODE=redact|block`.
- Guardrail de inyección, eliminación de caracteres de control y scopes por cliente (`/metrics` exige `metrics`).
- Evento `audit` unificado, sin valores sensibles.
- Evidencia en producción: el correo de la pregunta 5 no aparece en la respuesta, y `pii_detected` registra el
  tipo y la cantidad sin el valor. `/metrics` da 200 con la clave `monitor` y 403 con la de `smoke`.
- Documentos: `doc/security.md` y ADR 0016.

### 3. Costos
- Despacho por regla, un prompt corto por especialista y caché de respuestas en proceso (LRU + TTL, sin historial
  ni PII).
- Simulado (compuerta `evaluate`): **89.7 % menos** que la línea base de un solo agente, con la misma calidad.
- Real en Render: 0.000160 USD por petición. El supervisor costó 0.000007 USD en 6 preguntas, y la pregunta repetida
  salió de la caché con costo 0.
- Evidencia: `evidencia/cost-report.md`. Trade-offs: `doc/cost-report.md` y ADR 0017.

### 4. Observabilidad
- Árbol en LangSmith (`ask` → `supervisor` → especialista → `llm`/`tool` → `reviewer`) con `request_id`,
  `client`, `agent` y `cost_usd`.
- `agent_run` por agente.
- `/metrics` agrega `by_agent`, `errors_by_type`, `cost_per_request_usd`, `p99`, `answer_cache` y
  `pii_detections`.
- Evidencia: `evidencia/metrics-prod.json` y las capturas de LangSmith. Documento: `doc/observability.md`.

### 5. Despliegue
- `docker-compose.yml`, `scripts/load_test.py` y CI con `gitleaks` y `pip-audit` (en verde en `47d840f`).
  `render.yaml` lleva las variables nuevas.
- Carga contra Render: 50 peticiones, **0 respuestas 5xx**, p95 de 1778 ms. Los 429 vienen del límite por
  cliente.
- La prueba de humo `verification production` da OK.
- Evidencia: `evidencia/load-test.md` y `evidencia/gates/production.txt`.

### 6. Arquitectura
- `doc/architecture.md`, con los diagramas multi-agente, y los ADR 0013 a 0017.

## Proceso de la fábrica
- architect → aprobación humana → qa-unit (pruebas en rojo) → developer → costs → [security ∥ deploy ∥ qa-e2e] →
  observability → compuertas → qa-style → aprobación humana → publicar → prueba de humo.
- Compuertas en verde: `unit` (cobertura ≥ 80 %), `contract` (01 a 05), `qa`, `e2e`, `evaluate`, `load` y
  `production`. `qa-style`: APROBADO.
- Evidencia: `evidencia/pipeline.md`, `evidencia/reporte-fabrica.md` y `evidencia/gates/`.

## Riesgo abierto
En la página, con historial, el modelo respondió dos veces sin llamar a herramientas y con datos inventados. El
revisor no lo detectó, porque la regla 1.4 de la spec acepta un `EMP-xxxx` que aparezca en la pregunta. La
corrección propuesta es exigir una salida de herramienta para cada id citado. Detalle en
`evidencia/produccion-preguntas.md#hallazgos`.

Generated with [Claude Code](https://claude.com/claude-code)
