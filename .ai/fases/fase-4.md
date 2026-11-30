# Fase 4 — Publicar en `hr-assistant` y operar en Render

## Qué se hizo
El trabajo operativo de esta fase se hizo al final de la corrida de `/factory`, antes del commit de la fase 3 (lo
señaló `.ai/verificacion/fase-3.md`). En esta fase no se repitió: se comprobó contra el estado real y se dejó
documentado.

- **Publicación:** `reto/product/` está en el commit `47d840f` ("HR assistant built by the agent factory"), que es
  también `origin/main` de `josemtzco/hr-assistant`. Se comprobó con `git fetch` y `git rev-parse`.
- **CI:** la corrida `46415057942` de ese commit terminó en `success`, con las seis etapas en verde: `secrets`
  (gitleaks), `pip-audit`, `style`, `unit`, `e2e` y `docker`.
- **Render:** `https://hr-assistant-is2j.onrender.com`. La persona agregó en Environment `monitor:<clave>:metrics` a
  `API_KEYS`, `LANGSMITH_API_KEY` y `LANGSMITH_TRACING=true`. Los valores no se registran.
- **Prueba de humo y carga:** quedaron en `reto/output/production.txt` y `reto/output/gates/production.txt`, ambos de
  2026-11-30. Resultados:
  - Humo: las tres comprobaciones en `[OK]`, código 0.
  - Carga: 50 peticiones con concurrencia de 5. 28 respuestas 200, 22 respuestas 429, 0 respuestas 5xx y 0 errores
    de red. p50 de 98.8 ms y p95 de 1777.9 ms.

## Archivos tocados
- `.ai/fases/fase-4.md` (este log).
- `.ai/02-plan.md` (tabla: fase 3 verificada y fase 4 implementada).
- `.ai/decisiones.md` (aceptar la fase 4 adelantada).
- `.ai/verificacion/fase-3.md`, que estaba sin commit.
- Sin versionar (`output/` está en `.gitignore`): `reto/output/production.txt` y `reto/output/gates/production.txt`.
  Los copia la fase 5 a `reto/evidencia/`.

No se tocó `reto/product/`.

## Desviaciones del plan y por qué
- **La fase se ejecutó antes de abrirla.** El push, el despliegue, la prueba de humo y la de carga se hicieron al
  terminar la fábrica, en la misma sesión que la fase 3. Se acepta como hecho, en lugar de repetirlo, porque el
  resultado es el mismo commit desplegado y repetir el push no cambia nada. Está registrado en `.ai/decisiones.md`.
- **No volví a correr la prueba de humo ni la de carga.** Las dos leen la clave de `SMOKE_API_KEY` y `LOAD_API_KEY`,
  que están vacías en mi entorno, y la clave no debe pasar por el chat. Lo que sí comprobé yo: el CI, que el commit
  publicado es el del producto y que `/health` responde 200 hoy.
- **El paso 32 de `output/pipeline.md` (`verify production`) aparece como `falló`.** En `output/activity.jsonl:786`
  la corrida del orquestador terminó con `ok: false` (12:18:21Z). La compuerta `output/gates/production.txt`
  (12:19Z) dice `[OK] production`, con las tres comprobaciones en verde. Lo más probable es que la primera corrida no
  tuviera la clave y que la segunda, con la clave, la corriera la persona. No lo puedo confirmar desde la bitácora.

## Cómo probarlo a mano
Desde `reto/`, con la clave en una variable de entorno, no en el comando:

1. `uv run python -m verification production https://hr-assistant-is2j.onrender.com` debe dar `[OK] production`
   (requiere `SMOKE_API_KEY`).
2. `cd product && uv run python scripts/load_test.py https://hr-assistant-is2j.onrender.com` debe dar `5xx=0` y
   `red=0` (requiere `LOAD_API_KEY`).
3. `gh run list --repo josemtzco/hr-assistant --limit 1` debe mostrar `success`.
4. En LangSmith debe verse el árbol `ask` → `supervisor` → especialista → `reviewer` de las preguntas anteriores.

## Comprobaciones ejecutadas (comando → resultado)
- `git -C reto/product fetch && git rev-parse HEAD origin/main` → `47d840f…` en los dos.
- `gh run list --repo josemtzco/hr-assistant --limit 3` → la última corrida, `46415057942`, está en `completed success`.
- `gh run view 46415057942 --repo josemtzco/hr-assistant` → `secrets`, `pip-audit`, `style`, `unit`, `e2e` y
  `docker` en ✓. Tiene un aviso: `gitleaks-action@v2` corre forzado en Node 24 porque Node 20 está deprecado. No es un
  fallo.
- `curl https://hr-assistant-is2j.onrender.com/health` → `200`.
- `cat reto/output/gates/production.txt` → las tres comprobaciones en `[OK]` y `[OK] production`.
- `cat reto/output/production.txt` → carga con `5xx=0` y `red=0`, código 0.
- `SMOKE_API_KEY` y `LOAD_API_KEY` en mi entorno → vacías, así que no repetí esas dos pruebas.

## Pendientes descubiertos
- `reto/product/load-report.json` está sin rastrear en `hr-assistant` y `product/.gitignore` no lo ignora. Si
  alguien hace `git add -A`, entra al repo. El dueño es `deploy` (`.gitignore`). No lo corregí porque está fuera de
  alcance y el orquestador no edita `product/`.
- La aprobación del plan de la fábrica no tiene un archivo propio (`.ai/verificacion/fase-3.md`). La persona tiene que
  confirmarla.
- Aviso de Node 20 en `gitleaks-action@v2`: es menor y conviene vigilarlo cuando salga la versión 3.
- Para tener evidencia fresca en la fase 5, conviene que la persona vuelva a correr la prueba de humo y la de carga
  con sus claves en variables de entorno.
