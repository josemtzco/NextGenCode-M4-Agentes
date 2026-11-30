Feature: A supervisor delegates each question to the right specialist
  The supervisor routes with a rule in code, without calling the model,
  and only asks the small model when the rule cannot decide.

  Scenario Outline: A question with only an id or only a department goes to one specialist
    Given the HR assistant is running
    When I ask "<question>"
    Then the response status is 200
    And the agents used are "<agent>"
    And the supervisor route is "<route>"
    And the tools used are "<tool>"
    And the review passed without issues

    Examples:
      | question                      | agent            | route            | tool                 |
      | ¿Quién es EMP-0004?           | employee_agent   | rule:employees   | get_employee         |
      | ¿quién trabaja en TECNOLOGIA? | department_agent | rule:departments | search_by_department |

  Scenario: A mixed question runs both specialists and joins their answers in order
    Given the HR assistant is running with a captured log
    When I ask "¿Quién es EMP-0004 y quién trabaja en Ventas?"
    Then the response status is 200
    And the agents used are "employee_agent, department_agent"
    And the supervisor route is "rule:both"
    And the tools used are "get_employee, search_by_department"
    And the first answer line mentions "Jorge Díaz" and the second "Luis Pérez"
    And the steps are 4
    And the log has a delegation audit for "employee_agent" and "department_agent"

  Scenario: A question without id or department gets the help message
    Given the HR assistant is running
    When I ask "Hola, ¿cómo estás?"
    Then the response status is 200
    And the answer is "Pregúntame por un empleado (EMP-0001) o un departamento."
    And no agents were used
    And the supervisor route is "llm:none"
    And the review passed without issues

  Scenario: With MULTI_AGENT off a single agent answers as in session 4
    Given the HR assistant is running with MULTI_AGENT set to "false"
    When I ask "¿Quién es EMP-0004 y quién trabaja en Ventas?"
    Then the response status is 200
    And the agents used are "agent"
    And the supervisor route is "single"
    And the tools used are "get_employee"
