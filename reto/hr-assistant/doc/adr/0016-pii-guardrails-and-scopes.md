# 0016. Datos personales, guardrails de entrada y scopes por cliente

Estado: propuesto. Modifica el ADR 0012: el CI gana los trabajos `secrets` y `pip-audit`.

## Contexto

El personal de RH puede pegar en la pregunta un correo, un teléfono, una CURP o una tarjeta, y eso llegaría al
modelo de un tercero, al log y a la caché. Una pregunta puede intentar cambiar las instrucciones del modelo. Y en
la sesión 4 cualquier clave válida abre `/ask` y `/metrics`, aunque un monitor solo necesite métricas. Además, el
CI no revisaba si un secreto llegaba al repositorio ni si una dependencia tenía vulnerabilidades conocidas.

## Decisión

- `guardrails.py` quita primero los caracteres `Cc` y `Cf` (salvo `\n` y `\t`) de la pregunta y el historial;
  si la pregunta queda vacía, `422`.
- `pii.py` detecta, en este orden, `clabe`, `card`, `curp`, `rfc`, `nss`, `phone` y `email`, con límites de
  dígitos, Luhn y dígito de control. En la entrada, antes de cualquier modelo y de la regla del supervisor:
  `PII_MODE=redact` reemplaza por la etiqueta y `block` responde `422`. En la salida, después del revisor,
  siempre redacta (issue `pii_redacted`). El evento `pii_detected` lleva tipos y conteo, nunca el valor.
- Una heurística en código busca frases de inyección. `INJECTION_MODE=audit` solo audita; `block` responde
  `422`. Producción usa `block`.
- `API_KEYS` acepta `cliente:clave:scopes` (`ask`, `metrics`, separados por `+`). Sin scopes vale `ask`. Falta de
  scope: `403`. Orden: 401, 403, 429.
- Todos los eventos `audit` llevan `action` y `client`, con la tabla de acciones de la spec.
- En `.github/workflows/ci.yml`, `secrets` (gitleaks con `fetch-depth: 0`) y `pip-audit`
  (`pip-audit -r requirements.txt`) corren en paralelo al principio, y `style` necesita a los dos. El CI pasa de
  cuatro a seis trabajos (ADR 0012).

## Alternativas

- Un modelo que clasifique PII o inyección: detecta más, pero cuesta, tarda y manda el dato al modelo.
- Bloquear siempre la PII: más seguro, pero corta preguntas legítimas; queda como opción (`block`).
- Una clave distinta por ruta sin scopes: más claves que rotar por cliente.
- Revisar secretos solo con un hook local: depende de que cada persona lo instale; el CI no se puede saltar.

## Consecuencias

- Regex y heurísticas tienen falsos positivos y negativos; las pruebas cubren los casos de la spec y las
  preguntas de evaluación, y `audit` permite medir antes de bloquear.
- Una clave con `:` deja de ser válida: el producto no arranca hasta corregir `API_KEYS`.
- Un secreto en cualquier commit del historial, o una dependencia con una vulnerabilidad conocida, detiene el CI
  y, con él, la publicación en Render.
- El detalle de amenazas, privilegios y secretos está en `doc/security.md`, que es de `security`.
