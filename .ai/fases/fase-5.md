# Fase 5 — Evidencias, copia final del producto y README del reto

## Qué se hizo
- `snapshot.py` deja fuera `load-report.json` (la salida de `load_test.py` contra Render), con una prueba nueva.
  Se corrió la copia final: `reto/hr-assistant/` ahora es el producto que dejó la fábrica (commit `47d840f` de
  `hr-assistant`).
- La persona regeneró la compuerta de producción (`[OK] production`), que había sobrescrito el verificador de la
  fase 4.
- La persona corrigió `API_KEYS` en Render. Antes tenía `monitor:<clave>` sin scope y un cliente llamado `metrics`
  con la misma clave que `smoke`. Ahora tiene `monitor:<clave>:metrics` con clave propia: `/metrics` da 200 con
  `monitor` y 403 con `smoke`.
- La persona mandó 6 preguntas reales a producción: 5 al mismo tiempo y una repetida. Después guardó `/metrics`.
- `reto/evidencia/`:
  - `cost-report.md`: la corrida simulada y la real (costo por agente).
  - `load-test.md`: la prueba de carga local y la de Render.
  - `produccion-preguntas.md`: las 6 preguntas y sus hallazgos.
  - Datos: `metrics-prod.json`, `cost-report-simulado.json`, `load-report-local.json` y
    `load-report-render.json`.
  - Copias de la fábrica: `pipeline.md`, `plan.md`, `qa-review.md` y `reporte-fabrica.md`.
  - `gates/`, con las 7 compuertas.
  - `capturas/README.md`, con las capturas sugeridas.
- `reto/README.md`: sección «Requisitos y evidencia», con una tabla requisito → dónde se cumple → evidencia.

## Archivos tocados
- `reto/scripts/snapshot.py`, `reto/tests/test_snapshot.py`
- `reto/hr-assistant/**` (copia final)
- `reto/evidencia/**` (nuevo)
- `reto/README.md`
- `.ai/02-plan.md`, `.ai/decisiones.md`, `.ai/fases/fase-5.md`, `.ai/verificacion/fase-4.md` (pendiente de commit
  desde la fase 4)

## Desviaciones del plan y por qué
- **«Corrida real con el gateway»:** no hay un `evaluate` real. La parte real sale de `/metrics` de Render después
  de 6 preguntas reales; la persona lo eligió. Está en `decisiones.md`.
- **`snapshot.py` cambió en esta fase:** agrega `load-report.json` a `SKIP_FILES`, para que el diff de la copia
  muestre solo código del reto. El reporte va a `evidencia/load-report-render.json`.
- **Agregados que el plan no pedía:** `produccion-preguntas.md` y `metrics-prod.json`. Son la evidencia del
  paralelo, la caché, la PII y los scopes en producción.

## Cómo probarlo a mano
1. `cd reto && uv run python scripts/snapshot.py` → `[OK] snapshot: 108 archivos`, sin cambios en git.
2. Abrir `reto/README.md` y seguir los enlaces de la tabla «Requisitos y evidencia».
3. Con `MONITOR_API_KEY`:
   `curl -s $URL/metrics -H "X-API-Key: $MONITOR_API_KEY"` → 200. Con `SMOKE_API_KEY` → 403.

## Comprobaciones ejecutadas (comando → resultado)
- `uv run python -m pytest tests/test_snapshot.py -q` → 8 passed.
- `uv run python -m pytest tests -q` → 84 passed.
- `uv run python scripts/snapshot.py` → `[OK] snapshot: 108 archivos en hr-assistant/`.
- `git diff HEAD --stat -- reto/hr-assistant` → 24 archivos modificados (1992+, 345-) y 46 nuevos; tras el commit, `git diff HEAD~1 --stat -- reto/hr-assistant` → 70 archivos, todos del
  reto: `app/`, `doc/`, ADR 0013 a 0017, `tests/`, `e2e/`, `docker-compose.yml`, `scripts/load_test.py`, CI y
  `render.yaml`. No entra `load-report.json`.
- `git grep -nE "(CF_API_TOKEN|LANGSMITH_API_KEY)=[^ $]+" -- reto/` → 3 coincidencias, todas de ejemplo
  (`lsv2-secret-value` en pruebas y `CF_API_TOKEN=` vacío). En `reto/evidencia` y `reto/README.md` no hay
  ninguna.
- Script de enlaces sobre `reto/README.md` y `reto/evidencia/**/*.md` → 64 enlaces locales, 0 rotos.
- Hechos por la persona en su terminal:
  - `verification production` → `[OK] production`.
  - 6 preguntas → todas 200.
  - `/metrics` → 200 con `monitor` y 403 con `smoke`.

## Pendientes descubiertos
- **`API_KEYS` acepta la misma clave en varios clientes sin avisar** (dueño: `security`). El producto se queda con
  el primer cliente que tenga la clave, así que el scope y el límite por cliente se aplican al cliente equivocado.
  Debería rechazar la configuración al arrancar. Así se vio en Render: `/metrics` daba 403.
- **Preguntas que ningún especialista puede responder** (dueño: `developer`/`architect`). Ejemplo: «¿quién tiene
  más antigüedad?». El supervisor las manda a `employee_agent`, que gasta tokens y termina con el mensaje seguro.
  Opciones: una herramienta de listado o una ruta `none` con respuesta directa.
- `hr-portal` y `smoke` deben tener claves distintas (por el cupo de 30 por minuto); hoy lo maneja la persona.
- `reto/product/load-report.json` sigue sin rastrear en `hr-assistant` y sin entrada en `.gitignore` (dueño:
  `deploy`).
- **Revisor sin grounding real para ids de la pregunta** (dueños: `architect` en la spec, `developer` en el
  producto). Lo encontramos en la página, con historial: dos respuestas sin herramientas y con datos inventados
  pasaron la revisión, porque `spec/05-reto.md` 1.4 acepta un `EMP-xxxx` que esté en la pregunta. La persona
  decidió reportarlo como riesgo abierto y no corregirlo, por tiempo.

## Corrección posterior a la verificación (capturas)
La verificación aprobó la fase, pero detectó que `capturas/image.png` (en el commit `4c7e1a7`) mostraba el correo de
la persona y la configuración vieja de `API_KEYS`. La persona la quitó y tomó 13 capturas nuevas. La corrección se
integró con `--amend` en el mismo commit de la fase (`4c7e1a7` → nuevo hash), que aún no se había subido, para que
`image.png` no quede en el historial que se publica en la fase 6. El reporte de verificación conserva el hash viejo.
Las tres originales sin recortar (`cloufdlare-gateway-logs.png`, `Render Deployment.png` y
`Render Environment.png`) quedan fuera de git: la persona las borra a mano. El orquestador las
revisó una por una:
- Recortó una copia de la de logs de Cloudflare (`cloudflare-gateway-logs.png`), sin la URL que mostraba el
  `account_id`.
- La persona recortó las que mostraban su correo y borró los duplicados.
- Ninguna muestra claves; los valores de Environment están ocultos.

Archivos tocados:
- `reto/evidencia/capturas/*`: las imágenes y `README.md`, con la tabla captura → qué muestra → requisito.
- `reto/evidencia/produccion-preguntas.md`: el hallazgo de las respuestas inventadas.
- `reto/README.md`: el enlace a las capturas y el riesgo abierto.
