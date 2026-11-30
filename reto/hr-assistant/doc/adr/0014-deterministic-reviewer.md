# 0014. Revisor determinista antes de responder

Estado: propuesto.

## Contexto

Un modelo real puede responder vacío, demasiado largo o citar un empleado que no salió del directorio. Con dos
especialistas y un modelo de respaldo hay más caminos para que pase. La revisión debe ser barata, repetible y
probarse sin red.

## Decisión

- `reviewer.py` revisa la respuesta final sin llamar al modelo:
  - vacía (sin contar espacios): issue `empty`;
  - más de `MAX_ANSWER_CHARS`: se recorta, issue `truncated`;
  - cada `EMP-\d{4}` citado debe estar en la pregunta o en la salida de alguna herramienta de la petición; si
    no, issue `ungrounded_id`.
- Con `empty` o `ungrounded_id` la respuesta se cambia por el mensaje seguro y se emite `audit` con
  `action: "guardrail_blocked"`, `guardrail: "reviewer"`, `enforced: true` y `reason`.
- Los mensajes fijos (ayuda, tope de vueltas y mensaje seguro) no pasan por la revisión de ids.
- El resultado va en `review: {"passed", "issues"}`. `security` agrega después la redacción de PII de salida
  con el issue `pii_redacted`, sin cambiar lo anterior.
- `Agent` devuelve las salidas de sus herramientas para que el revisor las use.

## Alternativas

- Un modelo juez: detecta más errores de sentido, pero cuesta, tarda y no es determinista.
- Sin revisor, confiar en el prompt: más barato, pero un id inventado llegaría a la persona de RH.

## Consecuencias

- Solo revisa lo que se puede comprobar con reglas: ids, largo y vacío. Un nombre o un puesto inventados sin id
  no se detectan.
- `review.passed` decide si una respuesta entra a la caché (ADR 0017).
- El recorte puede dejar una frase incompleta; el issue `truncated` lo deja visible.
