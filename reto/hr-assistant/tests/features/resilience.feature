Feature: Survive a model that fails
  Each call to the model is retried with exponential backoff and then sent
  to the other model. The waits are injected, so nothing really sleeps.

  Scenario: A model that fails once is retried after 200 ms
    Given the HR assistant is running with a model that fails 1 time
    When I ask "¿Quién es EMP-0004?" with the request id "res-1"
    Then the response status is 200
    And the answer contains "Jorge Díaz"
    And the waits were "0.2" seconds
    And the log has no fallback event

  Scenario: When both models fail the answer is 502 after retries and fallback
    Given the HR assistant is running with a model that always fails
    When I ask "¿Quién es EMP-0004?" with the request id "res-2"
    Then the response status is 502
    And the body is "model unavailable" for "res-2"
    And the waits were "0.2, 0.4, 0.2, 0.4" seconds
    And the log has a fallback event of "employee_agent" from the small to the large model
    And the log has an error event of type "ModelUnavailable" for "res-2"
