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
