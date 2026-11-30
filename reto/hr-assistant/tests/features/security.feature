Feature: Access by API key and rate limit per client
  Questions and metrics need a valid X-API-Key. Each client has its own limit of
  questions per minute, and the key itself never reaches the log.

  Scenario: Asking without an API key is rejected
    Given the HR assistant is running for the clients "alpha" and "beta"
    When someone asks "Hola" without a key and the request id "sec-1"
    Then the response status is 401
    And the body is exactly the detail "invalid or missing API key"
    And the X-Request-ID header is "sec-1"
    And the request event for "sec-1" has no client

  Scenario: Asking with a wrong API key is rejected
    Given the HR assistant is running for the clients "alpha" and "beta"
    When someone asks "Hola" with the key "wrong-key-0123456789"
    Then the response status is 401
    And the body is exactly the detail "invalid or missing API key"

  Scenario: A valid key answers and the client is named in the log
    Given the HR assistant is running for the clients "alpha" and "beta"
    When "alpha" asks "¿Quién es EMP-0004?" with the request id "sec-3"
    Then the response status is 200
    And the events request, agent_run and audit for "sec-3" name the client "alpha"

  Scenario: Metrics need an API key
    Given the HR assistant is running for the clients "alpha" and "beta"
    When someone opens "/metrics" without a key
    Then the response status is 401
    And the body is exactly the detail "invalid or missing API key"

  Scenario Outline: Public pages open without an API key
    Given the HR assistant is running for the clients "alpha" and "beta"
    When someone opens "<path>" without a key
    Then the response status is 200

    Examples:
      | path    |
      | /       |
      | /health |
      | /docs   |

  Scenario: The API key never appears in the log
    Given the HR assistant is running for the clients "alpha" and "beta"
    When "alpha" asks "¿Quién es EMP-0004?" with the request id "sec-6"
    And someone asks "Hola" with the key "leaked-key-0123456789"
    Then no log line contains the key of "alpha"
    And no log line contains "leaked-key-0123456789"

  Scenario: Going over the rate limit is rejected until the minute passes
    Given the HR assistant is running with a limit of 2 questions per minute
    When "alpha" asks "Hola" 3 times
    Then the response status is 429
    And the body is exactly the detail "rate limit exceeded"
    And the Retry-After header is between 1 and 60 seconds
    And the response has an X-Request-ID header
    When the clock moves forward 60 seconds
    And "alpha" asks "Hola" once more
    Then the response status is 200

  Scenario: Two clients have independent limits
    Given the HR assistant is running with a limit of 1 questions per minute
    When "alpha" asks "Hola" 2 times
    Then the response status is 429
    When "beta" asks "Hola" once
    Then the response status is 200
