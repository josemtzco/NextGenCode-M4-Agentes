# Idea

## Problema
El HR Assistant de la sesión 4 ya está en producción (Render + Cloudflare AI Gateway + LangSmith), pero es un
**solo agente**. El reto M4 pide un sistema **multi-agente** en producción, con evidencia de observabilidad,
optimización de costos y seguridad empresarial.

## Para quién
- El profesor que evalúa el reto (lee el PR, el reporte y el video).
- La clase, si el PR lleva la etiqueta `Share-OK`.

## Alcance (qué SÍ entra)
- Supervisor + especialistas con mínimo privilegio + revisor determinista, y reintentos con modelo de respaldo.
- PII (detección y redacción), guardrail de inyección, scopes por cliente, auditoría unificada.
- Métricas por agente y por error, árbol de trazas en LangSmith, caché de respuestas y reporte de costos con
  línea base.
- docker-compose, prueba de carga, CI con secretos y `pip-audit`.
- Todo construido por la fábrica de agentes (`reto/`), publicado en `hr-assistant` (Render).
- Una copia versionada del producto en `reto/hr-assistant/`, el PR en el fork y el reporte final
  (`reto/REPORTE.md` + PDF).

## Fuera de alcance (qué NO entra)
- Cambiar de proveedor de nube o de modelo.
- Persistencia de métricas o auditoría fuera del proceso (siguen en memoria y en stdout).
- Grabar el video (lo graba la persona; se entrega un guion).

## Definición de terminado
- Las compuertas `unit, contract, qa, e2e, evaluate, load` dan 0, y `verification production <url>` da 0
  contra Render.
- PR abierto de `reto-4` a `main` en `josemtzco/NextGenCode-M4-Agentes`, con etiqueta `Share-OK`.
- `reto/REPORTE.md` y su PDF con cifras rastreables a `reto/evidencia/`.
