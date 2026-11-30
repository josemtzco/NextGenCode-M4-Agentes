"""Pruebas de ``app.agent.Agent`` con un modelo guionizado."""

import pytest
from conftest import EMPLOYEES_PATH

from app.agent import Agent
from app.directory import Directory
from app.llm import Completion

TOOL_RESULT_PREFIX = "Resultado de la herramienta: "


class ScriptedModel:
    """Modelo de prueba que devuelve respuestas fijas y guarda lo que recibe.

    :param replies: Textos que devuelve, uno por llamada
    :type replies: list
    """

    def __init__(self, replies, cached=()):
        self.replies = list(replies)
        self.cached = list(cached)
        self.calls = []

    def complete(self, messages):
        """Devuelve la siguiente respuesta con 10 tokens de entrada y 2 de salida.

        La llamada número ``n`` sale del caché si ``cached[n]`` es verdadero.
        """
        self.calls.append([dict(message) for message in messages])
        index = len(self.calls) - 1
        cached = index < len(self.cached) and self.cached[index]
        return Completion(self.replies.pop(0), 10, 2, cached)


def make_agent(model, max_steps=3):
    """Arma un agente con el directorio real del producto."""
    directory = Directory(EMPLOYEES_PATH)
    return Agent(model=model, directory=directory, max_steps=max_steps)


@pytest.mark.parametrize(
    "bad_reply",
    [
        "this is not json",
        '{"tool": "delete_employee", "args": {"employee_id": "EMP-0001"}}',
        '{"tool": "get_employee", "args": {}}',
    ],
    ids=["invalid_json", "unknown_tool", "missing_args"],
)
def test_bad_model_reply_is_returned_to_the_model_as_tool_error(bad_reply):
    """El agente no lanza excepción: informa el error al modelo y sigue."""
    model = ScriptedModel([bad_reply, '{"answer": "listo"}'])

    result = make_agent(model).run("¿Quién es EMP-0001?")

    assert result.answer == "listo"
    assert result.steps == 2
    last_message = model.calls[1][-1]
    assert last_message["role"] == "user"
    assert last_message["content"].startswith(TOOL_RESULT_PREFIX)


def test_steps_and_tokens_are_added_across_turns():
    """Cada vuelta suma un paso y sus tokens; la herramienta queda registrada."""
    model = ScriptedModel(
        [
            '{"tool": "get_employee", "args": {"employee_id": "EMP-0004"}}',
            '{"answer": "Jorge"}',
        ]
    )

    result = make_agent(model).run("¿Quién es EMP-0004?")

    assert result.answer == "Jorge"
    assert result.steps == 2
    assert result.tools_used == ["get_employee"]
    assert result.input_tokens == 20
    assert result.output_tokens == 4
    assert "Jorge Díaz" in model.calls[1][-1]["content"]


def test_history_is_sent_before_the_question():
    """El historial del cliente va primero y la pregunta al final."""
    history = [
        {"role": "user", "content": "¿Quién es EMP-0001?"},
        {"role": "assistant", "content": "Ana López"},
    ]
    model = ScriptedModel(['{"answer": "hola"}'])

    make_agent(model).run("¿Y EMP-0002?", history)

    assert model.calls[0] == history + [{"role": "user", "content": "¿Y EMP-0002?"}]


def test_on_tool_call_reports_only_tools_that_were_executed():
    """El callback recibe ``(tool, args)`` solo si la herramienta se ejecuta."""
    model = ScriptedModel(
        [
            '{"tool": "delete_employee", "args": {"employee_id": "EMP-0001"}}',
            '{"tool": "get_employee", "args": {"employee_id": "EMP-0004"}}',
            '{"answer": "Jorge"}',
        ]
    )
    calls = []

    def record(tool, args):
        calls.append((tool, args))

    make_agent(model).run("¿Quién es EMP-0004?", on_tool_call=record)

    assert calls == [("get_employee", {"employee_id": "EMP-0004"})]


def test_stopped_is_true_only_when_the_step_limit_is_reached():
    """``stopped`` distingue la respuesta normal del tope agotado."""
    tool_reply = '{"tool": "get_employee", "args": {"employee_id": "EMP-0004"}}'

    limited = make_agent(ScriptedModel([tool_reply]), max_steps=1).run("EMP-0004")
    answered = make_agent(ScriptedModel(['{"answer": "hola"}'])).run("Hola")

    assert limited.stopped is True
    assert answered.stopped is False


def test_cached_calls_are_counted_and_their_tokens_are_not_billable():
    """Los tokens totales suman todo; los cobrables, solo las llamadas no cacheadas."""
    model = ScriptedModel(
        [
            '{"tool": "get_employee", "args": {"employee_id": "EMP-0004"}}',
            '{"answer": "Jorge"}',
        ],
        cached=[True, False],
    )

    result = make_agent(model).run("¿Quién es EMP-0004?")

    assert result.cached_calls == 1
    assert (result.input_tokens, result.output_tokens) == (20, 4)
    assert result.billable_input_tokens == 10
    assert result.billable_output_tokens == 2
