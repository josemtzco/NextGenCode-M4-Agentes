Feature: Find out what happened with any request
  Support staff receive a request id from a person and use the JSON log
  and the metrics of each process to explain what happened with it.

  Scenario: Every response carries a generated request id
    Given the HR assistant is running with a captured log
    When I open "/health"
    Then the response status is 200
    And the X-Request-ID header is a UUID

  Scenario: A request id sent by the client is echoed back
    Given the HR assistant is running with a captured log
    When I ask "¿Quién es EMP-0004?" with the request id "demo-123"
    Then the response status is 200
    And the X-Request-ID header is "demo-123"
    And the body request_id is "demo-123"

  Scenario: A question leaves request, agent_run and audit events with the same id
    Given the HR assistant is running with a captured log
    When I ask "¿Quién es EMP-0004?" with the request id "demo-456"
    Then the log has the events "audit", "agent_run" and "request" for "demo-456"
    And the audit event records the tool "get_employee" with employee_id "EMP-0004"
    And the agent_run event counts 2 steps for a question of 19 characters
    And every log line has ts, service "hr-assistant", event and request_id

  Scenario: The log never contains the question or the answer
    Given the HR assistant is running with a captured log
    When I ask "¿Quién es EMP-0004?" with the request id "demo-789"
    Then the answer contains "Jorge Díaz"
    And no log line contains "¿Quién es EMP-0004?"
    And no log line contains "Jorge Díaz"

  Scenario: An internal failure returns 500 and logs only the error type
    Given the HR assistant is running with a model that fails
    When I ask "¿Quién es EMP-0004?" with the request id "demo-500"
    Then the response status is 500
    And the body is an internal error for "demo-500"
    And the X-Request-ID header is "demo-500"
    And the log has an error event of type "RuntimeError" for "demo-500"
    And no log line contains "secret failure detail"

  Scenario: The metrics report requests, latency, tokens and the SLO
    Given the HR assistant is running with a captured log
    When I ask "¿Quién es EMP-0004?" with the request id "demo-m1"
    And I open "/metrics"
    Then the response status is 200
    And the metrics count at least 1 request with input tokens
    And the metrics report p50, p95 and whether the SLO is met

  Scenario: The home page shows the request id of each answer
    Given the HR assistant is running with a captured log
    When I open "/"
    Then the response status is 200
    And the page mentions "request_id"
