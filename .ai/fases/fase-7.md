# Fase 7 — Reporte final de evidencia (`reto/REPORTE.md` + PDF)

## Qué se hizo
- `reto/REPORTE.md`, con las 10 secciones del plan:
  1. Datos de la entrega
  2. Resumen
  3. Arquitectura y despliegue
  4. Observabilidad
  5. Costos
  6. Seguridad
  7. Evidencia en producción, con los 3 hallazgos reales
  8. Proceso de la fábrica, con bucles y compuertas
  9. Correspondencia con los criterios
  10. Riesgos abiertos

  Cada cifra lleva al lado el archivo de `reto/evidencia/` de donde sale. Incluye 3 capturas: Render en Live, el
  árbol de LangSmith y la página con el hallazgo.
- La sección 9 se armó con los criterios del enunciado y de la spec, porque no hay rúbrica oficial (lo confirmó la
  persona).
- `reto/scripts/report_pdf.py` genera `reto/evidencia/reporte-reto-m4.pdf` con el Chromium de Playwright.
- `.ai/pr-reto-4.md` ya enlaza el reporte y el PDF. **El PR en GitHub todavía no está actualizado:** falta subir
  la rama y correr `gh pr edit`, con la confirmación de la persona (ver «Pendientes»).
- Una decisión nueva en `.ai/decisiones.md`: los criterios, el generador del PDF y qué cifras de carga local se
  usan.

## Archivos tocados
- `reto/REPORTE.md` (nuevo)
- `reto/scripts/report_pdf.py` (nuevo)
- `reto/evidencia/reporte-reto-m4.pdf` (nuevo)
- `.ai/pr-reto-4.md`, `.ai/decisiones.md`, `.ai/02-plan.md`, `.ai/fases/fase-7.md`

## Desviaciones del plan y por qué
- **«Correspondencia con la rúbrica» pasa a «Correspondencia con los criterios del reto»:** no hay rúbrica
  oficial.
- **El plan pide «la estructura del ejemplo»,** pero el ejemplo no está en el repo. Se siguió la lista de 10
  secciones del plan.
- **Se agregó un script (`report_pdf.py`)** que el plan no nombraba, para que el PDF se pueda regenerar.

## Cómo probarlo a mano
1. Abrir `reto/evidencia/reporte-reto-m4.pdf` y revisar que las tablas y las 3 capturas se lean bien.
2. Desde `reto/`, regenerarlo con `uv run --with markdown python scripts/report_pdf.py`; debe imprimir `[OK]`.
3. Tomar al azar 3 o 4 cifras del reporte y buscarlas en el archivo de `evidencia/` que se cita al lado.

## Comprobaciones ejecutadas (comando → resultado)
- `uv run --with markdown python scripts/report_pdf.py` → `[OK] evidencia/reporte-reto-m4.pdf` (unos 590 KB).
- Revisión visual del HTML con Playwright:
  - En la primera corrida, las listas anidadas salían aplanadas. Se corrigió con `tab_length=2`.
  - Las 3 imágenes cargan (`naturalWidth` mayor que 0).
- `grep -n "PENDIENTE" REPORTE.md` → 4 líneas, todas del video (la explicación de la marca, los datos, la fila
  de entrega y el riesgo 7).
- Enlaces relativos de `REPORTE.md` → todos existen.
- Búsqueda de claves y correos (`sk-`, `lsv2_`, `ghp_`, `AKIA`, `@…com`) en el reporte y el script → nada.
- `git check-ignore output/reporte.html` → ignorado.
- `uv run python -m pytest tests -q` → 84 pasan.
- **No se pudo** ver el PDF página por página: falta `pdftoppm`. Se revisó el HTML del que sale.

## Pendientes descubiertos
- **Subir y actualizar el PR (acción externa, requiere confirmación):**
  1. `git push origin reto-4`
  2. `tail -n +3 .ai/pr-reto-4.md > /tmp/pr-body.md`
  3. `gh pr edit 2 --repo josemtzco/NextGenCode-M4-Agentes --body-file /tmp/pr-body.md`

  Hasta entonces, el criterio «la descripción del PR lo enlaza» se cumple en `.ai/pr-reto-4.md`, no en GitHub.
- **Grabar el video (persona)** y agregar su enlace a `REPORTE.md` (datos y riesgo 7), al PR y, después,
  regenerar el PDF.
- **`reto/README.md` no enlaza todavía `REPORTE.md`.** No se tocó para no salir del alcance.

## Corrección posterior: enlace del video
La persona grabó el video y pasó su enlace (OneDrive). Se agregó a `reto/REPORTE.md` (datos de la entrega y fila
de la sección 9) y a `.ai/pr-reto-4.md`. Se quitaron las marcas PENDIENTE y el riesgo 7, que ya no aplica, y se
regeneró el PDF. `grep -n "PENDIENTE" reto/REPORTE.md` ya no encuentra nada. Sigue pendiente subir la rama y
actualizar el PR.
