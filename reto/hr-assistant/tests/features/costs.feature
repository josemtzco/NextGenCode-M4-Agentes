Feature: Know which model answered and what each answer cost
  The HR assistant picks a cheap or a capable model with a rule in code,
  reports the cost of every answer and never charges for a cached call.

  Scenario: A simple question uses the small model and has a cost
    Given the HR assistant is running with a captured log
    When I ask "¿Quién es EMP-0004?" with the request id "cost-1"
    Then the response status is 200
    And the model is "@cf/meta/llama-3.1-8b-instruct-fast"
    And the route is "simple"
    And the cost is greater than 0
    And the agent_run event reports the model, the route and the cost

  Scenario Outline: A question with a keyword uses the large model
    Given the HR assistant is running with a captured log
    When I ask "<question>" with the request id "cost-2"
    Then the response status is 200
    And the model is "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
    And the route is "<route>"

    Examples:
      | question                            | route           |
      | Compara Ventas y Finanzas           | keyword:compara |
      | ¿POR QUÉ EMP-0004 tiene ese puesto? | keyword:por que |

  Scenario: With routing disabled every question uses the large model
    Given the HR assistant is running with ROUTING set to "false"
    When I ask "¿Quién es EMP-0004?" with the request id "cost-3"
    Then the model is "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
    And the route is "routing_disabled"

  Scenario: The metrics add up the cost of every answer
    Given the HR assistant is running with a captured log
    When I ask "¿Quién es EMP-0004?" and then "Compara Ventas y Finanzas"
    And I open "/metrics"
    Then the metrics cost_usd is the sum of both answers

  Scenario: A failing gateway returns 502 with the request id
    Given the HR assistant is running with a gateway that answers 503
    When I ask "¿Quién es EMP-0004?" with the request id "cost-502"
    Then the response status is 502
    And the body is "model unavailable" for "cost-502"
    And the log has an error event of type "ModelUnavailable" for "cost-502"
    And no log line contains "cf-secret-token-123"

  Scenario: An authenticated gateway that rejects the call never logs its token
    Given the HR assistant is running with an authenticated gateway that answers 401
    When I ask "¿Quién es EMP-0004?" with the request id "cost-aig"
    Then the response status is 502
    And the body is "model unavailable" for "cost-aig"
    And the gateway received its token
    And no log line contains "aig-secret-token-456"

  Scenario: A call served from the gateway cache is free
    Given the HR assistant is running with a gateway that answers from its cache
    When I ask "Hola" with the request id "cost-hit"
    Then the response status is 200
    And the cached calls are 1
    And the cost is 0
