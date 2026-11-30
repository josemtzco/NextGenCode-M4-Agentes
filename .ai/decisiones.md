# Decisiones

## 2026-11-29 · Sesión 3: soporte de gateway autenticado (`CF_AIG_TOKEN`)

- **Decisión:** agregar a `spec/03-costs.md` la variable opcional y secreta `CF_AIG_TOKEN`. Si tiene valor, cada
  llamada al AI Gateway lleva `cf-aig-authorization: Bearer {CF_AIG_TOKEN}`. Si está vacía, el comportamiento no
  cambia.
- **Por qué:** los gateways nuevos de Cloudflare exigen autenticación y no permiten apagarla. Sin ese encabezado, el
  gateway responde `401 AiGatewayError 2009 Unauthorized` y el producto devuelve 502. Se probó a mano con los dos
  encabezados y respondió 200.
- **Alternativas:**
  - Apagar Authenticated Gateway: Cloudflare ya no lo permite.
  - Llamar a Workers AI directo, sin gateway: se pierden la caché y los logs del gateway, y contradice la spec.
  - Reusar `CF_API_TOKEN` en los dos encabezados: son tokens distintos.
- **Quién la implementa:** `qa-unit` escribe las pruebas, `costs` hace el cambio, y después se corren las cinco
  verificaciones.

## 2026-11-30 · Reto M4: dónde vive el código y cómo se entrega

- **Decisión:** el producto se desarrolla y publica desde `josemtzco/hr-assistant` (privado, de donde despliega
  Render). Una copia sin `.git` ni secretos (`reto/scripts/snapshot.py`) vive versionada en
  `reto/hr-assistant/` del fork. Se copia dos veces: línea base de la sesión 4 (fase 1) y el resultado de la
  fábrica (fase 5), para que el diff muestre solo los cambios del reto. El PR va de `reto-4` a `main` **del
  fork**, con la etiqueta `Share-OK`.
- **Alternativas:** rastrear `reto/product/` directamente (tiene su propio `.git`: repo anidado); un submódulo (el
  revisor no ve el código y el repo es privado); mover el despliegue de Render al fork (rehacer el Blueprint).
- **Por qué:** Render y el CI no cambian, y el profesor ve el producto completo y su diff en el PR.

## 2026-11-30 · Reto M4: la fábrica construye el producto

- **Decisión:** los cambios al producto los hace la fábrica de agentes (`reto/`, copiada de `sesion04/`) a partir
  de `reto/spec/05-reto.md`. La persona aprueba el plan y la publicación.
- **Alternativas:** implementarlo directo con `/fase` (más rápido y con menos cuota).
- **Por qué:** es el patrón del módulo, y el proceso queda como evidencia (pipeline, compuertas, bitácora).

## 2026-11-30 · Reto M4: supervisor + especialistas + revisor

- **Decisión:** un supervisor (primero regla, LLM solo si la pregunta es ambigua) delega en `EmployeeAgent` (solo
  `get_employee`) y `DepartmentAgent` (solo `search_by_department`), en paralelo si hacen falta los dos. Un revisor
  determinista valida la salida (grounding de ids, PII, tope). Reintentos con espera exponencial y modelo de
  respaldo.
- **Alternativas:** un pipeline lineal (menos multi-agente real); contar la fábrica como el sistema multi-agente
  (no se evalúa en producción).
- **Por qué:** cumple el requisito, aplica el mínimo privilegio en el código y baja el costo (despacho sin tokens,
  prompts más cortos).

## 2026-11-30 · Reto M4: el escáner de secretos de la copia ignora valores de ejemplo

- **Decisión:** `snapshot.py` no copia nada si encuentra algo con forma de secreto, salvo que el texto encontrado
  contenga una palabra de ejemplo (`clave`, `example`, `short-key`, `secret-value`, `fake`...). Nunca imprime el
  valor.
- **Alternativas:** no escanear docs ni pruebas (un secreto real en un doc pasaría); una lista `ruta:línea`
  permitida (se rompe cuando las líneas se mueven).
- **Por qué:** la documentación de la sesión 4 usa ejemplos como `API_KEYS=local:mi-clave-local`, que no son
  secretos.

## 2026-11-30 · Reto M4 (fase 2): scopes sin romper los contratos 01 a 04

- **Decisión:** la fábrica arranca el producto con dos clientes, `factory` (sin scope, o sea `ask`) y
  `monitor:<clave>:metrics`. Los contratos piden `/metrics` con `get_metrics()` (`verification/server.py`): manda
  la clave de `monitor` y, si recibe 401, repite con `<clave>:metrics`, que es como el producto de la sesión 4 (sin
  scopes) lee esa entrada. El contrato 02 acepta `latency_ms` con más llaves que `p50` y `p95` (llega `p99`).
- **Alternativas:** dar `ask+metrics` a la clave de la fábrica (el producto actual la rechaza: rompe 01 a 04 hoy);
  cambiar 02 y 03 para que usen solo la clave nueva (mismo problema); que una clave sin scope valga todo (contradice
  el plan: sin scope vale `ask`).
- **Por qué:** el criterio de la fase pide 01 a 04 en verde con el producto actual, y también deben pasar después del
  reto. Un producto con scopes que rechace la clave correcta también rechaza la segunda, así que no oculta fallas.

## 2026-11-30 · Reto M4 (fase 2): detalles de spec 05 que el plan no fijaba

- **Decisión:**
  - La caché de respuestas está apagada por omisión (`ANSWER_CACHE_TTL_SECONDS=0`). Se enciende en `render.yaml`
    (300 s) y en la configuración optimizada de `evaluate`.
  - `evaluate` pregunta cada caso con historial y además 2 veces sin historial, para que la caché se mida.
  - `FAKE_LATENCY_MS` en el modelo simulado: el contrato comprueba el paralelo por tiempo (0.6 s juntos contra 1.2 s
    en serie).
  - La página muestra los agentes (`data-testid="agents"`, dueño `developer`) y `qa-e2e` agrega 2 pruebas (tope
    de 8).
  - `supervisor_route` es `rule:<destino>`, `llm:<destino>`, `single` o `cache`. `review` es
    `{"passed", "issues"}`.
  - `qa-unit` escribe de 25 a 40 pruebas y nombra los archivos por dueño. Cada agente corre las suyas con
    `verification unit -k <palabra>`, que queda en `output/gates/unit-partial.txt` sin pisar la compuerta completa.
  - `deploy` puede correr `verification load` y `qa` (antes no tenía Bash) y escribir en `product/README.md`.
- **Alternativas:**
  - Caché encendida por omisión: rompe el contrato 03 (`cost_usd > 0` en una pregunta repetida).
  - Comprobar el paralelo leyendo el log: no distingue si los hilos corrieron juntos.
  - Sin cambio en la página: `qa-e2e` no tendría nada nuevo que probar.
- **Por qué:** cada punto de la spec tiene que poder comprobarse desde afuera, sin tocar lo de las sesiones 1 a 4.

## 2026-11-30 · Reto M4 (fase 3): decisiones tomadas durante la corrida de la fábrica

- **Decisión:**
  - Los fallos de estilo en `product/tests/` los corrige `qa-unit`, aunque la tabla del paso 8 de `/factory` no lo
    nombra: es el único agente que escribe en `tests/`, igual que `qa-e2e` corrige `e2e/`.
  - Se queda la barrera propia de la caché contra PII (`may_hold_personal_data` en `answer_cache.py`) como
    segunda defensa, además de `input_had_pii`, que conecta `security` con la detección real.
  - Se aceptan dos módulos que el plan no tenía, `app/screening.py` (security) y `app/request_hooks.py`
    (observability), para que `main.py` quede debajo del tope de 1000 líneas de pylint.
  - La persona borró a mano `app/_metrics_tail.tmp`, un archivo sin uso que creó `observability` por error. Ningún
    agente puede borrar archivos y el orquestador no edita `product/`.
- **Alternativas:**
  - Escalar a una persona el estilo de `tests/` (no hacía falta: el dueño era claro).
  - Quitar la barrera de la caché (se pierde la defensa si falla la detección).
  - Subir el tope de líneas de pylint (contradice QA.md).
  - Dejar el `.tmp` (entraba en la imagen).
- **Por qué:** cada cambio lo hace el dueño de esos archivos, y las compuertas y `qa-style` lo comprueban sin
  relajar ninguna regla.

## 2026-11-30 · Reto M4 (fase 4): aceptar la publicación hecha al final de la fábrica

- **Decisión:** el push a `hr-assistant` (`47d840f`), el despliegue en Render y las pruebas de humo y carga se
  hicieron al cerrar `/factory`, antes del commit de la fase 3. La fase 4 los acepta como hechos: comprueba el CI y el
  commit publicado, y documenta la evidencia (`output/production.txt`, `output/gates/production.txt`) en vez de
  repetirlos.
- **Alternativas:** repetir el push y las pruebas (el push no cambia nada, y las pruebas necesitan claves que no
  deben pasar por el chat); rechazar la fase 3 por alcance (el producto y las compuertas no cambian).
- **Por qué:** el estado desplegado es el que pide la fase, y el desorden quedó declarado en la verificación de la
  fase 3 y en el log de la fase 4.

## 2026-11-30 · Reto M4 (fase 5): de dónde sale la parte real del reporte de costos

- **Decisión:** la «corrida real con el gateway» de `evidencia/cost-report.md` sale de `GET /metrics` en Render,
  leído con la clave `monitor` después de 6 preguntas reales (5 simultáneas y 1 repetida). La persona corre los
  comandos en su terminal y deja la salida en `output/metrics-prod.json`. Además, `snapshot.py` deja fuera
  `load-report.json`, que se copia a `evidencia/load-report-render.json`.
- **Alternativas:**
  - Agregar a `evaluate` un modo con el modelo real: cambia la fábrica fuera de alcance, gasta tokens y necesita
    las claves locales.
  - Dejar solo la corrida simulada y marcar la real como pendiente.
  - Dejar que `load-report.json` entre en la copia del producto.
- **Por qué:** usa el producto tal como está desplegado, mide el costo por agente con el modelo real y no expone
  claves. Además, el diff de `hr-assistant/` queda solo con código del reto.

## 2026-11-30 · Reto M4 (fase 6): idioma y forma de publicar el PR

- **Decisión:**
  - La descripción del PR va en español. La persona lo eligió como parte de la excepción de `reto/CLAUDE.md`,
    aunque esa excepción no nombra los PRs y QA.md los pide en inglés. El código y los commits siguen como estaban.
  - El texto del PR vive en `.ai/pr-reto-4.md`, para que la fase 7 le agregue el enlace al PDF con
    `gh pr edit 2 --body-file`.
  - Primero se subieron las fases 1 a 5 y se abrió el PR; después, el commit de la fase 6, con la URL real en el
    log. Así no hace falta reescribir ni forzar el push.
  - La etiqueta `Share-OK` no existía en el fork; se creó con `gh label create`.
  - El PR aclara que toda la carpeta `reto/hr-assistant/` sale como nueva (la línea base entra en la fase 1) y
    enlaza el commit de la fase 5 (`27a600b`) para ver solo los cambios del reto.
- **Alternativas:** el PR en inglés (cumple QA.md, pero la evidencia y el evaluador están en español); hacer el commit
  antes del PR y luego `--amend` con la URL (exige force push en una rama ya publicada).
- **Por qué:** el PR queda coherente con la evidencia, y la historia publicada no se reescribe.

## 2026-11-30 · Reto M4 (fase 7): criterios del reto y generación del PDF

- **Decisión:**
  - No hay rúbrica oficial (lo confirmó la persona). La sección 9 del reporte se arma con los criterios del
    enunciado (`.ai/00-idea.md`) y los 6 puntos de `reto/spec/05-reto.md`, y el reporte dice que se derivaron así.
  - El PDF lo genera `reto/scripts/report_pdf.py`: markdown → HTML con la librería `markdown` (solo para esa
    corrida, con `uv run --with markdown`) e impresión con el Chromium de Playwright, que ya está instalado para
    la compuerta e2e. El HTML intermedio queda en `output/`, que no se versiona.
  - El reporte no usa diagramas mermaid (no se dibujan en el PDF); enlaza los de `doc/architecture.md`.
  - Para la carga local se usan las cifras de `evidencia/gates/load.txt` (46.8 / 76.8 ms); `reporte-fabrica.md`
    trae las de otra corrida (47.9 / 76.5 ms), y el reporte lo aclara.
- **Alternativas:** pandoc o wkhtmltopdf (no están instalados); agregar `markdown` a `requirements.txt` (una
  dependencia permanente para un solo uso); imprimir a mano desde el navegador (no se puede repetir).
- **Por qué:** el PDF se regenera con un comando cada vez que cambie el reporte, sin instalar nada nuevo.
