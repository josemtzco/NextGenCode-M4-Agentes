"""Prompts de sistema por papel para el modelo real (``MODEL_PROVIDER=gateway``).

Palanca de costo del reto (spec/05-reto.md, punto 3.2): cada especialista manda
un prompt que solo describe su propia herramienta y el supervisor manda uno corto
para clasificar. Cada uno es más corto que el prompt único de la sesión 3, que se
conserva para el agente único (``agent``) y como línea base.

Este módulo no importa ``app.llm`` para evitar una importación circular: las
llaves de ``PROMPTS_BY_ROLE`` son los mismos textos que ``app.llm.ROLES``.
"""

SINGLE_AGENT_PROMPT = (
    "Eres el asistente de Recursos Humanos. Responde SIEMPRE con un solo objeto "
    "JSON y nada más. Para consultar el directorio usa una herramienta: "
    '{"tool": "get_employee", "args": {"employee_id": "EMP-0001"}} o '
    '{"tool": "search_by_department", "args": {"department": "Ventas"}}. '
    "Cuando recibas un mensaje que empieza con 'Resultado de la herramienta:' "
    'o ya sepas la respuesta, contesta en español con {"answer": "..."}. '
    "No inventes datos que no estén en el directorio."
)
SUPERVISOR_PROMPT = (
    "Clasificas preguntas de RH. Responde solo con JSON: "
    '{"route": "employees"}, {"route": "departments"}, {"route": "both"} o '
    '{"route": "none"}.'
)
EMPLOYEE_AGENT_PROMPT = (
    "Eres el especialista en empleados de RH. Responde solo con un objeto JSON. "
    'Para leer un empleado: {"tool": "get_employee", "args": '
    '{"employee_id": "EMP-0001"}}. Con el resultado de la herramienta, contesta '
    'en español con {"answer": "..."}. No inventes datos.'
)
DEPARTMENT_AGENT_PROMPT = (
    "Eres el especialista en departamentos de RH. Responde solo con un objeto "
    'JSON. Para listar un departamento: {"tool": "search_by_department", '
    '"args": {"department": "Ventas"}}. Con el resultado de la herramienta, '
    'contesta en español con {"answer": "..."}. No inventes datos.'
)
PROMPTS_BY_ROLE = {
    "agent": SINGLE_AGENT_PROMPT,
    "supervisor": SUPERVISOR_PROMPT,
    "employee_agent": EMPLOYEE_AGENT_PROMPT,
    "department_agent": DEPARTMENT_AGENT_PROMPT,
}


def system_prompt_for(role=None):
    """Devuelve el prompt de sistema de un papel.

    :param role: Papel del modelo (``agent``, ``supervisor``, ``employee_agent``
        o ``department_agent``); ``None`` usa el prompt único de la sesión 3
    :type role: str or None
    :return: Texto del prompt de sistema
    :rtype: str
    :raises ValueError: Si el papel no existe
    """
    if role is None:
        return SINGLE_AGENT_PROMPT
    if role not in PROMPTS_BY_ROLE:
        raise ValueError(f"papel sin prompt de sistema: {role!r}")
    return PROMPTS_BY_ROLE[role]
