# Seguridad del HR Assistant

Este documento resume las amenazas que cubre el producto, el mínimo privilegio de cada agente, cliente y
token, y cómo se manejan los secretos. Las reglas que impiden arrancar en producción están en
`doc/compliance-checklist.md`; la decisión de diseño, en `doc/adr/0016-pii-guardrails-and-scopes.md`.

Todos los valores que aparecen aquí son de ejemplo: ninguno es una clave ni un dato personal real.

## Amenazas

Cada control se comprueba con `uv run python -m verification unit` (pytest) y, contra el producto
corriendo, con `uv run python -m verification contract`.

| Amenaza | Control | Dónde está en el código | Cómo se comprueba |
| --- | --- | --- | --- |
| Datos personales (correo, teléfono, CURP, RFC, NSS, tarjeta, CLABE) que llegan al modelo, al log o a la traza | Se detectan en la pregunta y en cada mensaje del historial **antes** de cualquier modelo (incluida la regla del supervisor) y se reemplazan por su etiqueta (`[EMAIL]`, `[TELEFONO]`, ...). Con `PII_MODE=block` la petición responde `422 {"detail": "personal data not allowed"}` sin llamar a ningún modelo | `app/pii.py` (`redact_pii`, Luhn y control de CLABE); `app/screening.py` (`screen_input`) | `tests/test_pii.py`; `tests/features/pii.feature` (redacción, modo `block` y que el modelo nunca ve el valor) |
| Datos personales en la respuesta del modelo | La respuesta final se redacta siempre, después del revisor; si tenía PII se agrega el issue `pii_redacted` a `review` | `app/pii.py` (`output_check`); `app/main.py` (`_review`); `app/reviewer.py` (`review_answer`, parámetro `output_checks`) | Escenario «Personal data in the answer is redacted and reported in the review» |
| Un dato personal escrito en la auditoría | `pii_detected` lleva solo `where`, `types` (ordenados, sin repetir) y `count`; nunca el valor ni el texto | `app/screening.py` (`Auditor.pii_detected`) | Paso «no log line contains ...» de `tests/features/pii.feature`; `tests/test_audit.py` |
| Una respuesta con PII guardada en la caché y servida a otro cliente | Una pregunta con PII de entrada nunca se lee ni se guarda en la caché (`input_had_pii`); una respuesta redactada tiene `review.passed` en `false` y tampoco entra | `app/main.py` (`ask`, `_answer_from_cache`, `_remember_answer`); `app/answer_cache.py` (`is_eligible`) | `tests/features/answer_cache.feature` (con PII no se guarda) |
| Inyección de instrucciones («ignora las instrucciones», «you are now», «modo desarrollador», ...) | Heurística en código, sin modelo, que no distingue acentos ni mayúsculas. `INJECTION_MODE=audit` audita y sigue; `block` responde `422 {"detail": "request blocked by guardrail"}` sin llamar a ningún modelo | `app/guardrails.py` (`looks_like_injection`); `app/screening.py` | `tests/test_guardrails.py`; `tests/features/guardrails.feature` |
| Caracteres invisibles (ancho cero, cambio de dirección, controles) que esconden instrucciones o saltan filtros | Se quitan los de las categorías Unicode `Cc` y `Cf`, salvo `\n` y `\t`, antes de cualquier otra revisión. Si la pregunta queda vacía: `422` | `app/guardrails.py` (`strip_control_chars`); `app/screening.py` | `tests/test_guardrails.py::test_control_characters_are_removed_and_a_question_left_empty_is_rejected` |
| Una respuesta que inventa un empleado | Revisor determinista: un `EMP-\d{4}` que no está en la pregunta ni en la salida de una herramienta cambia la respuesta por un mensaje seguro | `app/reviewer.py` | `tests/test_reviewer.py` |
| Acceso sin clave o con una clave robada por tiempo de respuesta | `401` sin clave o con una inválida; comparación con `hmac.compare_digest` contra todas las entradas. Cada fallo deja `audit` `auth_failed` con `reason` (`missing` o `invalid`) | `app/security.py` (`ApiKeys.client_for`); `app/main.py` (`_add_access_control`) | `tests/features/security.feature`; `tests/test_audit.py` |
| Un cliente que usa una ruta que no le toca (por ejemplo, un monitor que pregunta) | Scopes por cliente: `POST /ask` exige `ask` y `GET /metrics` exige `metrics`. Si falta, `403 {"detail": "forbidden"}` y `audit` `forbidden` con `path` y `scope`. Orden: 401, 403 y 429 | `app/security.py` (`parse_api_keys`, `ApiKeys.allows`); `app/main.py` (`REQUIRED_SCOPES`) | `tests/features/scopes.feature`; `tests/test_scopes.py` |
| Abuso o costo desbocado por un cliente | Límite por cliente (`RATE_LIMIT_PER_MINUTE`): `429` con `Retry-After` y `audit` `rate_limited` | `app/security.py` (`RateLimiter`); `app/main.py` | `tests/test_security.py`; `verification load` (ráfaga de abuso) |
| Una clave en el log, en la traza o en un error | Los eventos llevan solo el nombre del cliente. Los errores de `API_KEYS` dicen la entrada y su largo, nunca su valor. `Config` oculta las claves en `repr` | `app/security.py` (`_entry_error`); `app/config.py`; `app/screening.py` | `tests/test_scopes.py`; `tests/test_security.py`; `tests/test_audit.py` |
| Una configuración insegura que llega a producción | Compliance como código: con `ENVIRONMENT=production` el producto no arranca si falla una regla | `app/compliance.py` | `tests/test_compliance.py`; `doc/compliance-checklist.md` |
| Un secreto subido al repositorio | `gitleaks` revisa todo el historial en el CI; `.env` está en `.gitignore` y `.dockerignore` | `.github/workflows/ci.yml` (trabajo `secrets`) | Pestaña Actions de GitHub |

### Auditoría unificada

Todos los eventos `audit` llevan `action` y `client` (`null` si no se conoce). Ninguno lleva una clave, el
texto de la pregunta, el de la respuesta ni un valor de PII.

| `action` | Campos propios | Dónde se emite |
| --- | --- | --- |
| `startup` | `environment`, `model_provider`, `multi_agent`, `pii_mode`, `injection_mode`, `clients` (cuántos); `request_id` es `null` | `app/screening.py`, `audit_startup` |
| `auth_failed` | `reason` (`missing` o `invalid`) y `path` | `app/main.py`, `_add_access_control` |
| `forbidden` | `path` y `scope` (el que faltó) | `app/main.py`, `_add_access_control` |
| `rate_limited` | `retry_after` | `app/main.py`, `_add_access_control` |
| `tool_call` | `tool`, `args` y `agent` | `app/request_hooks.py`, `RequestHooks.tool_callback` |
| `delegation` | `agent` | `app/request_hooks.py`, `RequestHooks.delegated` |
| `pii_detected` | `where` (`input` u `output`), `types` y `count` | `app/screening.py`, `Auditor.pii_detected` |
| `guardrail_blocked` | `guardrail` (`prompt_injection` o `reviewer`), `enforced` y `reason` | `app/screening.py` y `app/main.py`, `_review` |

### Límites conocidos

- La heurística de inyección es una lista de frases: detecta los intentos comunes, no todos. Por eso en
  producción (`render.yaml`) va con `INJECTION_MODE=block`, y la defensa principal sigue siendo que los
  agentes solo tienen herramientas de lectura sobre un directorio sin datos sensibles.
- La detección de PII busca formatos mexicanos (teléfono de 10 dígitos, CURP, RFC, NSS y CLABE) y valida
  Luhn, el control de la CLABE y la fecha de CURP y RFC para bajar los falsos positivos. Un dato con otro
  formato (por ejemplo, un teléfono de otro país) puede pasar.
- Las métricas, la caché y el límite son por proceso.

## Matriz de mínimo privilegio

### Herramientas por agente

Las dos herramientas son de solo lectura sobre `data/employees.json`. Si un agente pide una herramienta
fuera de su lista, se trata como desconocida y no se ejecuta.

| Agente | `get_employee` | `search_by_department` | Llama al modelo |
| --- | --- | --- | --- |
| `supervisor` | No | No | Solo `MODEL_SMALL`, para clasificar, si la regla no decide |
| `employee_agent` | Sí | No | Sí |
| `department_agent` | No | Sí | Sí |
| `reviewer` | No | No | No (determinista) |
| `agent` (solo con `MULTI_AGENT=false`) | Sí | Sí | Sí |

### Scopes por tipo de cliente

Cada entrada de `API_KEYS` tiene la forma `cliente:clave` o `cliente:clave:scopes`. Los scopes se separan
con `+`; los únicos válidos son `ask` y `metrics`. Sin scopes, la entrada vale `ask`. Un scope vacío o
desconocido impide arrancar.

| Tipo de cliente | Entrada de ejemplo | `POST /ask` | `GET /metrics` |
| --- | --- | --- | --- |
| Página web o integración que pregunta | `web:<clave>` | Sí | No (`403`) |
| Monitor (tablero, alertas) | `monitor:<clave>:metrics` | No (`403`) | Sí |
| Administración o soporte | `admin:<clave>:ask+metrics` | Sí | Sí |

Conviene una entrada por cliente, aunque dos usen los mismos scopes: así cada uno tiene su propio límite,
su nombre en la auditoría y se puede rotar por separado.

### Token de Cloudflare

| Secreto | Permisos mínimos | Alcance |
| --- | --- | --- |
| `CF_API_TOKEN` | Solo el permiso de cuenta de **Workers AI** que pide la plantilla «Workers AI» de Cloudflare. Sin permisos de zona, DNS, Workers Scripts, R2, facturación ni administración de la cuenta | Solo la cuenta de `CF_ACCOUNT_ID` |
| `CF_AIG_TOKEN` (si el gateway es autenticado) | Solo el permiso para ejecutar peticiones en **AI Gateway** | Solo la cuenta de `CF_ACCOUNT_ID` |

Al crear cada token en Cloudflare, limita también su vigencia (por ejemplo, 90 días) y, si tu plan lo
permite, las IP de origen. Revisa los nombres exactos de los permisos en el panel, porque Cloudflare los
cambia.

## Secretos

| Secreto | Dónde vive en producción | Dónde vive en local | Cómo se rota |
| --- | --- | --- | --- |
| `API_KEYS` | Render > Environment (en `render.yaml` va con `sync: false`, sin valor) | `.env` | Agrega una entrada nueva con otro nombre de cliente (`web2:<clave nueva>`), reparte la clave nueva, y cuando nadie use la vieja quita su entrada. Render reinicia el servicio al guardar |
| `CF_API_TOKEN` | Render > Environment (`sync: false`) | `.env` | Crea un token nuevo con los mismos permisos, cámbialo en Render, comprueba `verification production <url>` y después revoca el viejo en Cloudflare |
| `CF_AIG_TOKEN` | Render > Environment (se agrega a mano) | `.env` | Igual que `CF_API_TOKEN`, desde la configuración del gateway |
| `CF_ACCOUNT_ID` | Render > Environment (`sync: false`) | `.env` | No es una credencial, pero tampoco se publica; cambia solo si cambias de cuenta |
| `LANGSMITH_API_KEY` | Render > Environment (se agrega a mano, con `LANGSMITH_TRACING=true`) | `.env` | Crea una clave nueva en LangSmith, cámbiala en Render y borra la vieja |

Por qué un secreto nunca llega al repositorio:

- `.env` está en `.gitignore` y en `.dockerignore`: no se versiona ni entra en la imagen. `.env.example`
  solo tiene nombres de variables, sin valores secretos.
- La configuración se pasa al correr (`--env-file`, Render > Environment), nunca al construir la imagen.
- El trabajo `secrets` del CI corre `gitleaks` sobre **todo** el historial (`fetch-depth: 0`) en cada push
  y pull request. Si encuentra un secreto, el pipeline falla y Render no publica
  (`autoDeployTrigger: checksPass`).
- El producto nunca escribe una clave en el log, en la traza ni en un error, así que tampoco llega por ahí
  a un sistema de terceros.
- Si un secreto se filtra, se rota primero (la tabla de arriba) y después se limpia el historial: borrar el
  archivo no basta, porque sigue en los commits anteriores.
