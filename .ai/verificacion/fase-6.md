# Verificación — Fase 6
**Veredicto:** APROBADA

Los dos criterios de aceptación se cumplen. Hay un defecto que conviene corregir antes de grabar: la frase final del guion afirma algo que el propio log sabe que es falso (ver Discrepancias).

## Criterios de aceptación
| Criterio | Estado | Evidencia |
|----------|--------|-----------|
| El PR existe en el fork con la etiqueta `Share-OK` | ✅ | `gh pr view 2 --repo josemtzco/NextGenCode-M4-Agentes --json ...` → `state: OPEN`, `labels: ["Share-OK"]`, `baseRefName: main`, `headRefName: reto-4`, `headRefOid: 6a29dae0...` (coincide con `git rev-parse reto-4 origin/reto-4`), 6 commits |
| Una descripción por requisito | ✅ | El cuerpo del PR tiene «## Por requisito» con «### 1» a «### 6» (Multi-agente, Seguridad, Costos, Observabilidad, Despliegue, Arquitectura). Coincide con los 6 apartados de `reto/spec/05-reto.md:13,87,156,177,206,229`. Además, el cuerpo remoto es igual a `tail -n +3 .ai/pr-reto-4.md`: `diff` solo muestra una línea vacía al final |
| El guion está en `reto/evidencia/guion-video.md` | ✅ | El archivo existe y entró en el commit 6a29dae (`git diff --stat 27a600b..6a29dae` → `reto/evidencia/guion-video.md | 89 +++`) |
| Guion de 5 min o menos (entregable) | ⚠️ | Las líneas habladas (`grep "^> " ... | wc -w`) suman 589 palabras, unos 4.1 min a 145 palabras por minuto. Nadie lo ha cronometrado |

Comprobé las cifras del guion contra la evidencia y todas se pueden rastrear:
- 89.7 %: `cost-report.md:19`.
- 0.000007 USD: `cost-report.md:46`.
- 0.20 s frente a 1.87 s: `produccion-preguntas.md:14,19`.
- p95 de 1777.9 ms y 0 respuestas 5xx: `load-test.md:29`.
- 0.21 s: `capturas/README.md:10`.
- Revisor con p50 de 0.07 ms y máximo de 0.19 ms: `cost-report.md:49`.
- Los archivos y capturas que enlaza el guion existen en `reto/evidencia/`, y `produccion-preguntas.md` tiene la sección `## Hallazgos` (línea 32).

## Fuera de alcance detectado
Nada. El commit solo toca `.ai/02-plan.md` (estado de la fase 6 a «implementada»), `.ai/decisiones.md` (entrada nueva), `.ai/fases/fase-6.md`, `.ai/pr-reto-4.md` y `reto/evidencia/guion-video.md`. Ningún archivo de producto ni de la fábrica.

## Problemas de higiene
- **Claves:** el escaneo de `git diff origin/main...reto-4` con patrones de clave reales (`sk-…`, `lsv2_…`, `ghp_…`, `AKIA…`) no da ninguna coincidencia. En el diff de la fase solo aparecen las palabras `account_id` y `@gmail` dentro de texto explicativo, sin valores. Tampoco hay `console.log`, `print(` ni `TODO`.
- **Capturas sin recortar:** `reto/evidencia/capturas/Render Deployment.png`, `Render Environment.png` y `cloufdlare-gateway-logs.png` siguen en disco y fuera de git (`git status`; `git ls-files` no las lista). No entraron en el PR, pero un `git add .` las publicaría. El log ya lo anota como pendiente para la persona.
- **Pie del PR:** dice «Generated with [Claude Code]» sin el emoji que pide la plantilla de atribución. Es coherente con la regla de no usar emojis y no lo cuento como defecto.

## Discrepancias con el log de la fase
1. **El guion repite una afirmación falsa que el log solo marca en el README.** El log (sección «Pendientes descubiertos») reconoce que en el PR la carpeta `reto/hr-assistant/` sale completa como nueva, y que la frase de `reto/README.md:79` es incorrecta. Pero el guion nuevo dice lo mismo en `reto/evidencia/guion-video.md:88`:
   > Todo está en el PR: el diff de hr-assistant muestra solo lo que cambió la fábrica

   La persona lo diría en voz alta en el video, y la descripción del PR dice lo contrario. Hay que corregirlo junto con el README, por ejemplo con «el commit de la fase 5 muestra solo lo que cambió la fábrica».
2. **Número de palabras:** el log habla de «unas 650 palabras habladas, unos 4.5 minutos». Yo cuento 589 palabras en las líneas citadas, unos 4.1 minutos. La diferencia es pequeña y va en la dirección segura, así que no cambia el criterio.
3. El resto del log se sostiene: la URL del PR, la etiqueta, la base y la cabeza, que el PR incluye el commit de la fase 6, y la existencia de las entradas en `decisiones.md` (idioma, orden push→PR→commit, creación de la etiqueta).

## Pruebas manuales recomendadas
1. Abrir https://github.com/josemtzco/NextGenCode-M4-Agentes/pull/2 y seguir los enlaces de la descripción (spec, README, evidencia, guion, commit `27a600b`). Comprobar que ninguno da 404.
2. Leer el guion en voz alta con cronómetro y confirmar que dura menos de 5:00.
3. Corregir la línea 88 del guion (y `reto/README.md:79`) antes de grabar.
4. Borrar o mover las 3 capturas sin recortar que no están en git.
5. Antes de grabar, revisar que ninguna pestaña muestre el correo, el `account_id` de Cloudflare ni los valores de variables de Render, como pide el propio guion.

Archivos relevantes:
- D:/agentic-course/NextGenCode-M4-Agentes/.ai/02-plan.md
- D:/agentic-course/NextGenCode-M4-Agentes/.ai/fases/fase-6.md
- D:/agentic-course/NextGenCode-M4-Agentes/.ai/pr-reto-4.md
- D:/agentic-course/NextGenCode-M4-Agentes/reto/evidencia/guion-video.md
- D:/agentic-course/NextGenCode-M4-Agentes/reto/README.md
