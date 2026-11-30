# Verificación — Fase 4
**Veredicto:** APROBADA (sin ningún criterio en ❌; quedan dos en ⚠️ que la persona debe confirmar a mano)

**Aviso importante (efecto colateral mío):** corrí `uv run python -m verification production https://hr-assistant-is2j.onrender.com` sin `SMOKE_API_KEY`. La compuerta falló por falta de clave (exit=2) y **sobrescribió `D:/agentic-course/NextGenCode-M4-Agentes/reto/output/gates/production.txt`**, que ahora dice `Uso: SMOKE_API_KEY=<clave> ...` / `[FAIL] production` (mtime 06:39 local). `output/` no está versionado, así que git no lo recupera. Antes de sobrescribirlo leí el contenido original (06:19 local, 12:19Z):
```
  [OK] GET /health -> 200 (esperado 200)
  [OK] POST /ask sin clave -> 401 (esperado 401)
  [OK] POST /ask con clave -> 200 (esperado 200)
[OK] production
```
Para regenerarlo, la persona debe volver a correr la compuerta con su clave (`SMOKE_API_KEY`), sobre todo antes de que la fase 5 copie `gates/` a `reto/evidencia/`. No se toca a mano.

## Criterios de aceptación
| Criterio | Estado | Evidencia |
|----------|--------|-----------|
| Etapas del CI de `hr-assistant` en verde, incluidas `secrets` y `pip-audit` | ✅ | `gh run list --repo josemtzco/hr-assistant --limit 3`: `46415057942 completed success` (12:04:14Z). `gh run view 46415057942`: ✓ secrets, ✓ pip-audit, ✓ style, ✓ unit, ✓ e2e, ✓ docker. `headSha` = `47d840f563…`, igual a `HEAD` y a `origin/main` de `reto/product` después de `git fetch`. |
| `uv run python -m verification production <url>` da 0 | ⚠️ | No se puede reproducir desde aquí porque `SMOKE_API_KEY` está vacía. Mi corrida da `[FAIL] production` exit=2, solo por falta de clave. La evidencia indirecta es consistente: el gate original decía `[OK] production`; la corrida del orquestador a las 12:18:21Z falló (`output/activity.jsonl`, `ok: false`), y el gate de las 12:19Z no tiene entrada en la bitácora, así que lo escribió un proceso de fuera de Claude, probablemente la persona. Reproduje las partes que no piden clave: `curl /health` → `200`, `POST /ask` sin clave → `401`. |
| `scripts/load_test.py` contra Render: 0 respuestas 5xx, resultado en `output/production.txt` | ✅ (con matiz) | `reto/product/load-report.json` (12:25:52Z, sin entrada en la bitácora, así que lo generó el script fuera de Claude) dice `url: https://hr-assistant-is2j.onrender.com`, `server_errors: 0`, `transport_errors: 0`, `{"200": 28, "429": 22}`, p50 98.8 y p95 1777.9. `reto/output/production.txt` repite esas mismas cifras. Matiz: `production.txt` no es salida de un comando, sino un archivo que el orquestador escribió con la herramienta Write (`activity.jsonl`, 12:28:00Z, `Write output\production.txt`). Es una transcripción fiel, pero manual. |
| Entregable: Render con `monitor:<clave>:metrics`, `LANGSMITH_API_KEY` y `LANGSMITH_TRACING=true` | ⚠️ | No se puede comprobar desde aquí. `GET /metrics` sin clave da `401`, lo cual es coherente pero no demuestra el scope. Solo lo afirma la persona. |

## Fuera de alcance detectado
- Ninguno en el código. `git diff --stat 5e168f9..b29a8a1` toca solo `.ai/02-plan.md`, `.ai/decisiones.md`, `.ai/fases/fase-4.md` y `.ai/verificacion/fase-3.md`. El commit no toca `reto/product/`.
- Lo que hay es un desorden de proceso, ya declarado: el trabajo de la fase 4 (push, deploy, humo y carga) se hizo antes de abrir la fase, al cerrar `/factory`. Está registrado en `.ai/decisiones.md` (entrada "aceptar la publicación hecha al final de la fábrica").

## Problemas de higiene
- No hay secretos en el diff de la fase. `git diff 5e168f9..b29a8a1 | grep -niE "sk-|lsv2_|api_key=|token=|TODO|console\.log"` solo encuentra frases de `.ai/verificacion/fase-3.md` que hablan de que *no* hay TODO ni console.log.
- `reto/product/load-report.json` está sin rastrear en `hr-assistant` (`git status --short` → `?? load-report.json`), y `reto/product/.gitignore` no lo ignora (grep exit=1). Un `git add -A` lo subiría. El log lo anota como pendiente del agente `deploy`; lo confirmo.
- Aviso de CI: `gitleaks/gitleaks-action@v2` corre forzado en Node 24. No es un fallo.

## Discrepancias con el log de la fase
- El log dice que el orquestador comprobó el CI con `gh` (es cierto, lo reproduje). En cambio, `reto/output/production.txt` dice "confirmado por la persona en Actions". La discrepancia es menor y el resultado es el mismo.
- El log no menciona que `output/production.txt` lo redactó el orquestador con Write y no salió de un comando. Las cifras coinciden con `product/load-report.json`, así que no hay datos inventados, pero la evidencia "de primera mano" es `load-report.json`.
- El log admite que el paso 32 de `output/pipeline.md` aparece como `falló` (lo confirmo: `pipeline.md:110`, `| 32 | verify production | falló | 775 |`). La explicación (primera corrida sin clave y la segunda la hizo la persona) es plausible por las marcas de tiempo, pero no se puede confirmar desde aquí.
- El log dice `git rev-parse HEAD origin/main` → `47d840f` en los dos: es verdad.
- Lo demás del log se sostiene: la corrida `46415057942` tiene las seis etapas en verde y `/health` da 200.

## Pruebas manuales recomendadas
1. **Regenerar el gate que sobrescribí:** desde `reto/`, con la clave exportada en `SMOKE_API_KEY`, correr `uv run python -m verification production https://hr-assistant-is2j.onrender.com`. Debe dar `[OK] production` y código 0, y dejar `output/gates/production.txt` en verde.
2. Desde `reto/product`, con `LOAD_API_KEY` exportada: `uv run python scripts/load_test.py https://hr-assistant-is2j.onrender.com` → `5xx=0 red=0`.
3. En el panel de Render (Environment): que `API_KEYS` incluya una entrada `monitor:...:metrics`, y que existan `LANGSMITH_API_KEY` y `LANGSMITH_TRACING=true`. Después, `GET /metrics` con la clave monitor debe dar 200 y con la clave smoke 403.
4. En LangSmith: el árbol `ask` → `supervisor` → especialista → `reviewer` de las peticiones de la prueba de humo.
5. Decidir si se ignora `load-report.json` en `reto/product/.gitignore` (dueño: deploy) antes de cualquier push nuevo.

Archivos relevantes:
- D:/agentic-course/NextGenCode-M4-Agentes/.ai/02-plan.md
- D:/agentic-course/NextGenCode-M4-Agentes/.ai/fases/fase-4.md
- D:/agentic-course/NextGenCode-M4-Agentes/.ai/decisiones.md
- D:/agentic-course/NextGenCode-M4-Agentes/reto/output/production.txt
- D:/agentic-course/NextGenCode-M4-Agentes/reto/output/gates/production.txt (sobrescrito por mi corrida; hay que regenerarlo)
- D:/agentic-course/NextGenCode-M4-Agentes/reto/output/pipeline.md
- D:/agentic-course/NextGenCode-M4-Agentes/reto/output/activity.jsonl
- D:/agentic-course/NextGenCode-M4-Agentes/reto/product/load-report.json
