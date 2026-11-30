# Verificación de la fase 5
**Veredicto:** APROBADA

Los tres criterios del plan se cumplen. Encontré dos problemas menores de higiene y uno de documentación: una captura con un correo personal y un archivo nuevo que el log no menciona. Ninguno rompe un criterio.

## Criterios de aceptación
| Criterio | Estado | Evidencia |
|----------|--------|-----------|
| `git diff HEAD~1 --stat -- reto/hr-assistant` muestra solo cambios del reto | ✅ | `git diff b29a8a1 4c7e1a7 --stat -- reto/hr-assistant` da 70 archivos (6105+, 345-). Todos son del reto: `app/` (supervisor, specialists, reviewer, pii, guardrails, screening, resilience, answer_cache, prompts, request_hooks…), `doc/` (ADR 0013 a 0017, security, observability, cost-report), `tests/` y `features/`, `docker-compose.yml`, `scripts/load_test.py`, `ci.yml`, `render.yaml`, `.env.example`. No entran `load-report.json`, `.git` ni cachés. |
| `git grep -nE "(CF_API_TOKEN\|LANGSMITH_API_KEY)=[^ $]+" reto/` sin nada fuera de ejemplos | ✅ | Hay 3 coincidencias, todas de ejemplo: `reto/hr-assistant/tests/test_config.py:82` (`lsv2-secret-value`), `reto/tests/test_snapshot.py:10` (`CF_API_TOKEN=` vacío) y `reto/tests/test_snapshot.py:69`. Busqué también patrones `sk-`, `lsv2_pt/sk_`, `ghp_` y `AKIA` en el commit: 0 resultados. `metrics-prod.json` y `produccion-preguntas.md` no contienen claves. |
| Cada archivo enlazado desde `reto/README.md` existe | ✅ | Con un script propio revisé los enlaces Markdown locales de `reto/README.md` y de `reto/evidencia/**/*.md`: 64 enlaces, 0 rotos. Esto coincide con lo que dice el log. |

Comprobaciones adicionales:
- **Tests:** `cd reto && uv run python -m pytest tests -q` da `84 passed in 0.49s`.
- **Snapshot:** `uv run python scripts/snapshot.py` da `[OK] snapshot: 108 archivos en hr-assistant/`, y después `git status --short` sale vacío. La copia final coincide con lo versionado.
- **Commit del producto:** `git -C reto/product log --oneline -1` da `47d840f HR assistant built by the agent factory`, el mismo que cita el log.
- **Compuertas:** cada archivo de `reto/evidencia/gates/*.txt` es idéntico a su par en `reto/output/gates/` (`diff -q` no muestra diferencias). `production.txt` contiene los tres `[OK]` y `[OK] production`. No corrí la compuerta `production`.
- **Cifras de evidencia:** las de `evidencia/cost-report.md` (tokens 2925/861, `cost_usd` 0.001121, `cost_per_request` 0.000160, `by_agent`, caché 1 acierto y 5 fallos) coinciden con `evidencia/metrics-prod.json`. Lo que dice `load-test.md` sobre Render («0 respuestas 5xx») coincide con `load-report-render.json` (`server_errors: 0`, `200: 28`, `429: 22`).

## Fuera de alcance detectado
- Nada relevante. Los añadidos `produccion-preguntas.md`, `metrics-prod.json` y el cambio en `snapshot.py` están declarados en el log y registrados en `.ai/decisiones.md` (entrada del 2026-11-30).
- `.ai/verificacion/fase-4.md` entra en este commit aunque es de la fase 4. El log lo declara («pendiente de commit desde la fase 4»).

## Problemas de higiene
- **`reto/evidencia/capturas/image.png` deja ver un dato personal.** En la barra lateral del navegador aparece el correo personal de la cuenta en la pestaña «AI Gateway | …@gmail.com's Account | Cloudflare», además del nombre del workspace de Render. No contiene claves, pero el archivo va a un fork público. Conviene recortarla o volver a tomarla antes del PR (fase 6).
- **Nombre de archivo:** `image.png` no sigue ninguno de los nombres sugeridos en `reto/evidencia/capturas/README.md`, y ese README no la menciona.
- **`print(...)`:** los nuevos están en `reto/hr-assistant/scripts/load_test.py` y son la salida normal de un CLI, no depuración.
- No hay TODO, FIXME ni `breakpoint` nuevos en el diff.

## Discrepancias con el log de la fase
- **Archivo no mencionado:** el log no menciona `reto/evidencia/capturas/image.png`. Dice que `capturas/` solo tiene `README.md` con las capturas sugeridas, y que las capturas son pendiente de la persona. Sin embargo, el commit ya incluye una (los logs de Render con el `request_id` `c7804de9…`).
- **Cliente `metrics` en la captura:** muestra peticiones `/ask` hechas con el cliente `"metrics"`, es decir, con la configuración de `API_KEYS` anterior a la corrección que describe el log. No contradice el log, pero la captura no refleja el estado final.
- **Error sin explicar:** en `metrics-prod.json`, `employee_agent` tiene `errors: 1` mientras `error_rate` es 0.0. `cost-report.md` copia la cifra sin explicarla; parece ser la pregunta 4, la que termina en el mensaje seguro. No es falso, pero conviene aclararlo para la fase 7, que exige que cada cifra sea rastreable.
- El resto del log se sostiene: 84 tests, 108 archivos en el snapshot, 70 archivos en el diff, 3 coincidencias de ejemplo y 64 enlaces sin roturas.

## Pruebas manuales recomendadas
- **Correo en la captura:** revisar `D:/agentic-course/NextGenCode-M4-Agentes/reto/evidencia/capturas/image.png` y decidir si se recorta antes de publicar el PR. Conviene renombrarla según `capturas/README.md` o anotarla allí.
- **Scopes de `/metrics` en producción:** no se pueden comprobar desde aquí. Con las claves en la terminal: `curl -s -o /dev/null -w "%{http_code}" https://hr-assistant-is2j.onrender.com/metrics -H "X-API-Key: $MONITOR_API_KEY"` debe dar 200, y con `$SMOKE_API_KEY` debe dar 403.
- **Enlaces en GitHub:** abrir `reto/README.md` después del push y seguir los enlaces de la tabla «Requisitos y evidencia».
- **Capturas pendientes:** `render-live.png`, `actions-ci.png`, `langsmith-arbol.png` y `pagina-agentes.png` siguen pendientes de la persona.

Archivos relevantes:
- `D:/agentic-course/NextGenCode-M4-Agentes/.ai/02-plan.md`
- `D:/agentic-course/NextGenCode-M4-Agentes/.ai/fases/fase-5.md`
- `D:/agentic-course/NextGenCode-M4-Agentes/reto/README.md`
- `D:/agentic-course/NextGenCode-M4-Agentes/reto/evidencia/`
- `D:/agentic-course/NextGenCode-M4-Agentes/reto/evidencia/capturas/image.png`
- `D:/agentic-course/NextGenCode-M4-Agentes/reto/scripts/snapshot.py`
- `D:/agentic-course/NextGenCode-M4-Agentes/reto/tests/test_snapshot.py`
