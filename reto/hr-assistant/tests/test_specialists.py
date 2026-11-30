"""Pruebas de las herramientas por agente (spec/05-reto.md, punto 1.1).

``Agent`` recibe ``tools=``, la lista de herramientas que puede usar. Los nombres
de los especialistas en la API se prueban en ``features/supervisor.feature``.
"""

from conftest import EMPLOYEES_PATH

from app.agent import Agent
from app.directory import Directory
from app.llm import Completion


class ScriptedModel:
    """Modelo que devuelve respuestas fijas y guarda lo que recibe."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def complete(self, messages):
        """Devuelve la siguiente respuesta guionizada."""
        self.calls.append([dict(message) for message in messages])
        return Completion(self.replies.pop(0), 10, 2, False)


def test_tool_outside_the_agent_list_is_unknown_and_never_runs():
    """Un agente con solo ``get_employee`` no ejecuta ``search_by_department``."""
    model = ScriptedModel(
        [
            '{"tool": "search_by_department", "args": {"department": "Ventas"}}',
            '{"answer": "listo"}',
        ]
    )
    executed = []
    agent = Agent(
        model=model,
        directory=Directory(EMPLOYEES_PATH),
        max_steps=3,
        tools=["get_employee"],
    )

    result = agent.run(
        "¿Quién trabaja en Ventas?",
        on_tool_call=lambda tool, args: executed.append(tool),
    )

    assert result.answer == "listo"
    assert not result.tools_used
    assert not executed
    tool_reply = model.calls[1][-1]["content"]
    assert "desconocida" in tool_reply
    assert "Luis Pérez" not in tool_reply
