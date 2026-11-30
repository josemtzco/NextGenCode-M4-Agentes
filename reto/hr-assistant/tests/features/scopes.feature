Feature: Each client key can only do what its scopes allow
  A key without scopes can ask. Reading the metrics needs the metrics scope.
  Access checks run in order: 401, then 403, then 429.

  Scenario: A key without the needed scope gets 403 on each protected path
    Given the HR assistant is running for an asking client and a monitor
    When "monitor" asks "¿Quién es EMP-0004?"
    Then the response status is 403
    And the body is exactly the detail "forbidden"
    And the log has a forbidden audit for "monitor" on "/ask" missing "ask"
    When "asker" opens "/metrics"
    Then the response status is 403
    When "monitor" opens "/metrics"
    Then the response status is 200

  Scenario: Access is checked as 401, then 403, then 429
    Given the HR assistant is running for an asking client and a monitor with a limit of 1 question per minute
    When someone asks "Hola" with the key "unknown-key-0123456789"
    Then the response status is 401
    When "monitor" asks "Hola"
    And "monitor" asks "Hola"
    Then the response status is 403
    When "asker" asks "Hola"
    And "asker" asks "Hola"
    Then the response status is 429
