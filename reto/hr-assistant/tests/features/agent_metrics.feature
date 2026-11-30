Feature: Metrics per agent answer what each agent did and cost
  Support staff read GET /metrics to see runs, errors, cost and latency of
  every agent, the answer cache and the errors by type.

  Scenario: The metrics break down a mixed question by agent
    Given the HR assistant is running with a captured log
    When I ask "¿Quién es EMP-0004 y quién trabaja en Ventas?"
    And I open "/metrics"
    Then the response status is 200
    And the metrics have one run of "supervisor, employee_agent, department_agent, reviewer"
    And the latency has p50, p95 and p99
    And the answer cache reports hits, misses, size and hit rate
