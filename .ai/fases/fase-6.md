# Fase 6 — PR en el fork y guion del video

## Qué se hizo
- `reto/evidencia/guion-video.md`: guion de 5 minutos en 6 bloques con tiempos. Cada bloque dice qué mostrar
  (archivo o captura de `evidencia/`) y qué decir, con las cifras reales. Incluye el hallazgo del revisor como
  riesgo abierto y una lista de lo que hay que cerrar antes de grabar (correo, `account_id`, valores de Render).
- `.ai/pr-reto-4.md`: la descripción del PR, por requisito (1 a 6). Incluye el proceso de la fábrica, las compuertas
  y el riesgo abierto, con enlaces a la rama `reto-4`.
- Antes de publicar se revisó:
  - El diff `origin/main...reto-4`, con patrones de claves (`sk-`, `lsv2_`, `ghp_`, `gho_`, `AKIA`, `account_id`) y
    correos `@gmail.com`. Solo apareció la mención enmascarada «…@gmail.com» en `.ai/verificacion/fase-5.md`.
  - `image.png` nunca entró en el historial de la rama.
- Con la confirmación de la persona:
  - `git push -u origin reto-4`: rama nueva con las fases 1 a 5.
  - `gh label create Share-OK`: no existía en el fork.
  - `gh pr create … --label Share-OK`: **<https://github.com/josemtzco/NextGenCode-M4-Agentes/pull/2>**
    (`reto-4` → `main`, abierto).
  - El commit de esta fase se sube después a la misma rama, y el PR lo toma solo.

## Archivos tocados
- `reto/evidencia/guion-video.md` (nuevo)
- `.ai/pr-reto-4.md` (nuevo), `.ai/fases/fase-6.md`, `.ai/02-plan.md`, `.ai/decisiones.md`

## Desviaciones del plan y por qué
- **Orden:** el push y el PR se hicieron antes del commit de la fase, para que el log tenga la URL real sin
  `--amend` ni force push. El commit de la fase 6 se sube después a la misma rama. Está en `decisiones.md`.
- **Idioma del PR:** español, por decisión de la persona; QA.md pide inglés. Está en `decisiones.md`.
- **Texto del diff:** el plan suponía que el diff de `reto/hr-assistant/` en el PR mostraría solo el reto. En el
  PR toda la carpeta sale como nueva, porque la línea base entra en la fase 1. La descripción lo aclara y enlaza el
  commit `27a600b` (fase 5), que sí muestra solo los cambios.

## Cómo probarlo a mano
1. Abrir <https://github.com/josemtzco/NextGenCode-M4-Agentes/pull/2>. Debe tener la etiqueta `Share-OK`, la base
   `main` y la sección «Por requisito» con los puntos 1 a 6.
2. Seguir los enlaces de la descripción, sobre todo el del guion, que existe desde el push de esta fase.
3. Abrir el commit `27a600b` y ver que en `reto/hr-assistant/` solo cambió código del reto.
4. Leer en voz alta `reto/evidencia/guion-video.md` con cronómetro: debe durar menos de 5 minutos.

## Comprobaciones ejecutadas (comando → resultado)
- `git log reto-4 -- reto/evidencia/capturas/image.png` → vacío.
- `git diff origin/main...reto-4 | grep -E "<patrones de claves y correo>"` → 1 coincidencia, la mención
  enmascarada «…@gmail.com» del reporte de verificación. Ninguna clave.
- `git push -u origin reto-4` → `* [new branch] reto-4 -> reto-4`.
- `gh label create Share-OK …` → creada.
- `gh pr create …` → `https://github.com/josemtzco/NextGenCode-M4-Agentes/pull/2`.
- `gh pr view 2 --json state,labels,baseRefName,headRefName` → `OPEN`, `Share-OK`, `main` ← `reto-4`.
- La duración del guion se calculó, no se cronometró: unas 650 palabras habladas, unos 4.5 minutos a 145 palabras
  por minuto.

## Pendientes descubiertos
- **`reto/README.md` dice que «el diff de esa carpeta en el PR muestra solo lo que cambió la fábrica».** En el PR
  completo no es así; solo en el commit de la fase 5. Hay que corregir la frase en la fase 7 o en una
  corrección, sin tocarla aquí.
- **La fase 7 debe actualizar el PR** con el enlace al PDF: editar `.ai/pr-reto-4.md` y correr
  `tail -n +3 .ai/pr-reto-4.md > /tmp/pr-body.md && gh pr edit 2 --repo josemtzco/NextGenCode-M4-Agentes --body-file /tmp/pr-body.md`.
- **Grabar el video** (persona) y agregar su enlace al PR y al reporte.
- **Las 3 capturas sin recortar siguen en disco y fuera de git:** `Render Deployment.png`,
  `Render Environment.png` y `cloufdlare-gateway-logs.png`. La persona debe borrarlas para que un `git add .`
  no las publique.

## Corrección posterior a la verificación
La verificación aprobó la fase, pero encontró que `guion-video.md` repetía la frase falsa de `reto/README.md`
(«el diff de hr-assistant muestra solo lo que cambió la fábrica»). Por indicación de la persona, se corrigieron
las dos frases antes de grabar: ahora dicen que lo que cambió la fábrica se ve en el commit de la fase 5
(`27a600b`), y el README explica por qué la carpeta aparece como nueva en el PR. El pendiente del README queda
resuelto. La persona borró las 3 capturas sin recortar.
