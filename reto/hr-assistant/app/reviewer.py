"""Revisor determinista de la respuesta final, sin llamar al modelo.

Revisa tres cosas, en este orden:

- ``empty``: la respuesta está vacía (sin contar espacios).
- ``truncated``: pasa de ``MAX_ANSWER_CHARS``; se recorta y se sigue.
- ``ungrounded_id``: cita un ``EMP-\\d{4}`` que no está en la pregunta ni en la
  salida de ninguna herramienta de la petición.

Con ``empty`` o ``ungrounded_id`` la respuesta se cambia por ``SAFE_ANSWER``. Los
mensajes fijos del sistema no pasan por la revisión de ids.
"""

from typing import NamedTuple

from app.agent import STEP_LIMIT_ANSWER
from app.llm import EMPLOYEE_ID_PATTERN, HELP_ANSWER

REVIEWER_NAME = "reviewer"
SAFE_ANSWER = (
    "No pude verificar la respuesta con el directorio. "
    "Pregunta por un empleado (su número) o por un departamento."
)
FIXED_ANSWERS = (HELP_ANSWER, STEP_LIMIT_ANSWER, SAFE_ANSWER)
ISSUE_EMPTY = "empty"
ISSUE_TRUNCATED = "truncated"
ISSUE_UNGROUNDED_ID = "ungrounded_id"
BLOCKING_ISSUES = (ISSUE_EMPTY, ISSUE_UNGROUNDED_ID)


class Review(NamedTuple):
    """Resultado de la revisión.

    :param answer: Respuesta que se devuelve (recortada o el mensaje seguro)
    :type answer: str
    :param issues: Issues encontrados, en el orden en que se revisan
    :type issues: list
    :param blocked_reason: Issue que hizo cambiar la respuesta por el mensaje
        seguro; ``None`` si no se cambió
    :type blocked_reason: str or None
    """

    answer: str
    issues: list
    blocked_reason: str | None = None

    @property
    def passed(self):
        """``True`` solo si no hubo ningún issue.

        :return: Si la revisión pasó
        :rtype: bool
        """
        return not self.issues

    def as_dict(self):
        """Forma de ``review`` en la respuesta de ``POST /ask``.

        :return: ``{"passed": <bool>, "issues": [...]}``
        :rtype: dict
        """
        return {"passed": self.passed, "issues": list(self.issues)}


def _without_fixed_answers(text):
    """Quita del texto los mensajes fijos del sistema.

    El mensaje de ayuda cita ``EMP-0001`` como ejemplo: no debe contar como un
    id inventado, ni solo ni unido a la respuesta de otro especialista.

    :param text: Respuesta a revisar
    :type text: str
    :return: El texto sin los mensajes fijos
    :rtype: str
    """
    for fixed in FIXED_ANSWERS:
        text = text.replace(fixed, "")
    return text


def ungrounded_ids(answer, question, tool_outputs):
    """Ids citados en la respuesta que no salen de la pregunta ni de una herramienta.

    :param answer: Respuesta a revisar
    :type answer: str
    :param question: Pregunta de la persona
    :type question: str
    :param tool_outputs: Salida de cada herramienta de la petición
    :type tool_outputs: collections.abc.Iterable
    :return: Ids sin respaldo, sin repetir, en orden de aparición
    :rtype: list
    """
    sources = "\n".join([question, *tool_outputs])
    grounded = set(EMPLOYEE_ID_PATTERN.findall(sources))
    found = []
    for employee_id in EMPLOYEE_ID_PATTERN.findall(_without_fixed_answers(answer)):
        if employee_id not in grounded and employee_id not in found:
            found.append(employee_id)
    return found


def review_answer(answer, question, tool_outputs, max_chars, output_checks=()):
    """Revisa la respuesta final antes de devolverla.

    :param answer: Respuesta final de los agentes
    :type answer: str
    :param question: Pregunta de la persona (ya limpia)
    :type question: str
    :param tool_outputs: Salida de cada herramienta de la petición
    :type tool_outputs: collections.abc.Iterable
    :param max_chars: Tope de largo de la respuesta (``MAX_ANSWER_CHARS``)
    :type max_chars: int
    :param output_checks: Revisiones extra que corren al final (por ejemplo, la
        redacción de PII de salida); cada una recibe la respuesta y devuelve
        ``(respuesta, issue o None)``
    :type output_checks: collections.abc.Iterable
    :return: Respuesta revisada, issues y motivo del bloqueo
    :rtype: Review
    """
    issues = []
    if not answer.strip():
        issues.append(ISSUE_EMPTY)
    else:
        if len(answer) > max_chars:
            answer = answer[:max_chars]
            issues.append(ISSUE_TRUNCATED)
        if ungrounded_ids(answer, question, tool_outputs):
            issues.append(ISSUE_UNGROUNDED_ID)
    blocked_reason = next(
        (issue for issue in issues if issue in BLOCKING_ISSUES), None
    )
    if blocked_reason is not None:
        answer = SAFE_ANSWER
    for check in output_checks:
        answer, issue = check(answer)
        if issue is not None:
            issues.append(issue)
    return Review(answer, issues, blocked_reason)
