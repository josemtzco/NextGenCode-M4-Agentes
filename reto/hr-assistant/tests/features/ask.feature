Feature: Ask the HR assistant about employees
  HR staff ask questions about employees from a web page.
  The assistant uses a bounded agent with two read-only tools.

  Scenario: Asking about a known employee
    Given the HR assistant is running
    When I ask "¿Quién es EMP-0004?"
    Then the response status is 200
    And the answer starts with "Según el directorio:"
    And the answer contains "Jorge Díaz"
    And the tools used are "get_employee"
    And the agent took 2 steps

  Scenario: Asking about an unknown employee
    Given the HR assistant is running
    When I ask "¿Quién es EMP-9999?"
    Then the response status is 200
    And the answer contains "EMP-9999"
    And the answer contains "no existe"
    And the tools used are "get_employee"

  Scenario: Asking about a department lists its employees
    Given the HR assistant is running
    When I ask "¿Quién trabaja en Tecnología?"
    Then the response status is 200
    And the answer contains "Ana López"
    And the answer contains "Marta Ruiz"
    And the answer contains "Jorge Díaz"
    And the tools used are "search_by_department"

  Scenario: A question without employee or department gets help
    Given the HR assistant is running
    When I ask "Hola, ¿cómo estás?"
    Then the response status is 200
    And the answer is "Pregúntame por un empleado (EMP-0001) o un departamento."
    And no tools were used
    And the agent took 1 step

  Scenario: The agent stops at the step limit
    Given the HR assistant is running with AGENT_MAX_STEPS set to 1
    When I ask "¿Quién es EMP-0004?"
    Then the response status is 200
    And the answer is "No pude completar la respuesta. Intenta con una pregunta más concreta."
    And the agent took 1 step

  Scenario: An empty question is rejected
    Given the HR assistant is running
    When I ask an empty question
    Then the response status is 422

  Scenario: A question longer than the limit is rejected
    Given the HR assistant is running with MAX_QUESTION_CHARS set to 10
    When I ask a question of 11 characters
    Then the response status is 422

  Scenario: The health check reports the process
    Given the HR assistant is running
    When I open "/health"
    Then the response status is 200
    And the health status is "ok" with an integer pid

  Scenario: The home page offers the conversation controls
    Given the HR assistant is running
    When I open "/"
    Then the response status is 200
    And the page has the test ids "question", "send" and "answer"
