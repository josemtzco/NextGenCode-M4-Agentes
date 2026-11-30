"""Pruebas del prompt por papel con el gateway (spec/05-reto.md, punto 3.2).

Usan el gancho ``build_models(config, departments, client=..., role=...)``. Sin
``role`` el modelo manda el prompt único de la sesión 3, que es la línea base.
El gateway es un ``httpx.MockTransport``: nunca sale a la red.
"""

import json

from conftest import (
    EMPLOYEES_PATH,
    GATEWAY_ENV,
    SMALL_MODEL,
    gateway_reply,
    make_env,
    mock_http_client,
)

from app.config import load_config
from app.directory import Directory
from app.llm import build_models

QUESTION = [{"role": "user", "content": "¿Quién es EMP-0004?"}]


def _system_prompt(role=None):
    """Manda una pregunta con el modelo del papel y devuelve su prompt de sistema."""
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        return gateway_reply('{"answer": "listo"}')

    config = load_config(make_env(**GATEWAY_ENV))
    extra = {} if role is None else {"role": role}
    models = build_models(
        config,
        Directory(EMPLOYEES_PATH).departments,
        client=mock_http_client(handler),
        **extra,
    )
    models[SMALL_MODEL].complete(QUESTION)
    (system,) = [m for m in bodies[0]["messages"] if m["role"] == "system"]
    return system["content"]


def test_each_role_sends_a_shorter_prompt_that_only_describes_its_tool():
    """Supervisor y especialistas mandan menos que el prompt único."""
    baseline = _system_prompt()
    prompts = {
        role: _system_prompt(role)
        for role in ("supervisor", "employee_agent", "department_agent")
    }

    for role, prompt in prompts.items():
        assert len(prompt) < len(baseline), role
    assert "get_employee" in prompts["employee_agent"]
    assert "search_by_department" not in prompts["employee_agent"]
    assert "search_by_department" in prompts["department_agent"]
    assert "get_employee" not in prompts["department_agent"]
