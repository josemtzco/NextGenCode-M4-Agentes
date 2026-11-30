# Verificación — Fase 3
**Veredicto:** APROBADA

Las seis compuertas las corrí yo de nuevo desde `D:/agentic-course/NextGenCode-M4-Agentes/reto`. Todas dieron código 0. Al correrlas se reescribieron `output/gates/*.txt`, `output/cost-report.json` y `output/load-report.json`, que es lo que hacen siempre.

## Criterios de aceptación
| Criterio | Estado | Evidencia |
|----------|--------|-----------|
| `unit` con cobertura de al menos 80 % da 0 | ✅ | `uv run python -m verification unit` → `213 passed`, `Total coverage: 98.63%`, `[OK] unit`, exit=0 |
| `contract` da 0 | ✅ | → `35 passed`, `[OK] contract`, exit=0 |
| `qa` da 0 | ✅ | → `rated at 10.00/10`, `[OK] qa`, exit=0 |
| `e2e` da 0 | ✅ | → `8 passed, 1 warning`, `[OK] e2e`, exit=0. El aviso es `PytestRemovedIn10Warning` y el log lo menciona. |
| `evaluate` da 0 | ✅ | → baseline: calidad 100 % y 0.001790 USD; optimized: calidad 100 % y 0.000184 USD; `Ahorro: 89.7 %`, `[OK] evaluate`, exit=0 |
| `load` da 0 | ✅ | → normal: 100/100 correctas, 0 respuestas 5xx, p95 de 76.8 ms; abuso: 20 respuestas 429 y 0 respuestas 5xx; `[OK] load`, exit=0 |
| La primera línea de `output/qa-review.md` es `APROBADO` | ✅ | `head -3 output/qa-review.md` → `APROBADO` / «Segunda vuelta. `verification qa` pasa…» |
| La persona aprobó la publicación (`output/approved.txt`) | ✅ | `output/approved.txt` → «2026-11-30 / Aprobado por la persona» |
| La persona aprobó el plan | ⚠️ | No queda un archivo propio de esa aprobación. Solo lo afirman `output/report.md:7` y `:40` («la persona respondió "si" en la primera vuelta»), y `output/pipeline.md` muestra que `qa-unit` corrió después de `architect` sin una segunda vuelta del plan. Lo tiene que confirmar la persona. |
| Entregables: `output/plan.md`, `pipeline.md`, `gates/*.txt`, `cost-report.json` y `load-report.json` | ✅ | `ls output output/gates`: todos existen. El producto está en `reto/product/` (`app/`, `doc/adr/0013` a `0017`, etc.). |

## Fuera de alcance detectado
- **Trabajo de la fase 4 ya hecho en disco antes del commit de la fase 3:**
  - `output/production.txt` (06:28): Render desplegado, CI en verde, prueba de humo y carga contra producción.
  - `output/gates/production.txt` (06:19).
  - `reto/product/.git` con el commit `47d840f` (06:04), es decir, el push a `hr-assistant` ya se hizo.
  - El paso `verify production` aparece en `output/pipeline.md` (s31).

  No entra en el commit `5e168f9`, porque `output/` está en `.gitignore` y el commit solo toca `.ai/`. Aun así contradice «una fase = un alcance».
- **El commit `5e168f9` incluye `.ai/verificacion/fase-2.md`.** Es la verificación de la fase 2, que había quedado sin commit. El mensaje del commit lo declara, así que es menor.
- **No encontré ediciones del orquestador en `product/`.** En `output/activity.jsonl` el único Write del orquestador que contiene «product» es `output\production.txt`. Ningún archivo de `product/` cambió después de la aprobación de QA (04:05), salvo `load-report.json` y `.coverage`, que no están versionados.

## Problemas de higiene
- No hay `print` de depuración: los únicos `print` están en las herramientas de línea de comandos `scripts/smoke.py` y `scripts/load_test.py`, y son su salida normal.
- No hay `console.log`, `breakpoint` ni `pdb` en `app/` ni en `scripts/`.
- No hay TODO, FIXME ni XXX en `app`, `tests`, `e2e`, `scripts` ni `doc`.
- Secretos: solo encontré valores falsos de prueba, como `tests/conftest.py:37` (`CF_TOKEN = "cf-secret-token-123"`) y `tests/test_scopes.py:8`. No son reales.
- `.env` existe en `reto/product/`. No lo leí (el hook lo bloquea). Está ignorado tanto en `product/.gitignore` como en `product/.dockerignore`.
- `app/_metrics_tail.tmp` ya no existe (`ls product/app`).
- No hay pruebas rotas.

## Discrepancias con el log de la fase
1. **El paso 9 dice que la publicación y la prueba de humo «pertenecen a la fase 4 y quedan descritas allí».** En realidad ya se ejecutaron antes de este commit (`output/production.txt`, `product/.git` en `47d840f`), y además no existe `.ai/fases/fase-4.md`. El log da a entender que la fase 4 está pendiente, pero en disco ya está hecha.
2. **«`output/pipeline.md` (32 pasos)».** Es cierto, pero el paso 32 es `verify production` (fase 4) y aparece en `fail` durante 775 s. El log no lo menciona.
3. **«40 fallan y 160 pasan» en el rojo inicial.** No pude comprobarlo: `output/gates/unit.txt` se reescribió y `activity.jsonl` no guarda la salida. Lo único que lo respalda es que `pipeline.md` muestra `verify unit` en `fail` (s2). `output/gates/unit-partial.txt` es otra corrida: 5 pasan y 195 deseleccionadas, `[OK]`.
4. **«Ninguna persona editó el producto a mano».** Se matiza más abajo, donde reconoce que la persona borró el `.tmp`. Está declarado, y `activity.jsonl:520` confirma que lo creó `observability`.
5. **El resto sí se sostiene:**
   - Las cifras: 213 pruebas, 98.63 %, 10.00/10, 35 pruebas de contrato, 8 de e2e, ahorro de 89.7 %, 100 % de calidad, 0 respuestas 5xx.
   - Los ADR 0013 a 0017.
   - Los módulos nuevos `screening.py` y `request_hooks.py`.
   - Las dos vueltas de `qa-style`.

   El p95 del log (76.5 ms) y el de mi corrida (76.8 ms) difieren porque son corridas distintas.

## Pruebas manuales recomendadas
- **Aprobación del plan:** que la persona confirme que aprobó `output/plan.md` en la primera vuelta, porque no hay un archivo que lo registre.
- **Sistema multi-agente en la UI:**
  1. `cd reto/product`.
  2. Arrancar con `MODEL_PROVIDER=fake` y `API_KEYS=local:<clave>`.
  3. Preguntar «¿Quién es EMP-0001 y quién trabaja en Ventas?».
  4. En la página deben aparecer `employee_agent` y `department_agent`.
- **Fase 4 adelantada:** decidir si se acepta como hecha. Si se acepta, hay que escribir `.ai/fases/fase-4.md` y verificarla aparte. Y conviene corregir el paso 9 del log de la fase 3, que hoy dice que la publicación está pendiente.

Archivos relevantes:
- `D:/agentic-course/NextGenCode-M4-Agentes/.ai/fases/fase-3.md`
- `D:/agentic-course/NextGenCode-M4-Agentes/reto/output/qa-review.md`
- `D:/agentic-course/NextGenCode-M4-Agentes/reto/output/approved.txt`
- `D:/agentic-course/NextGenCode-M4-Agentes/reto/output/pipeline.md`
- `D:/agentic-course/NextGenCode-M4-Agentes/reto/output/production.txt`
- `D:/agentic-course/NextGenCode-M4-Agentes/reto/output/activity.jsonl`
