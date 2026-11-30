Feature: Personal data never reaches a model or the log
  Personal data in the question is replaced by a label before any model sees
  it, or rejected in block mode. The answer is always redacted.

  Scenario: Personal data in the question is redacted and audited without its value
    Given the HR assistant is running with a spy model
    When I ask "¿Quién es EMP-0004? Mi correo es ana.lopez@empresa-ejemplo.com"
    Then the response status is 200
    And the answer contains "Jorge Díaz"
    And the model never saw "ana.lopez@empresa-ejemplo.com"
    And the log has a pii_detected audit on "input" with types "email" and count 1
    And no log line contains "ana.lopez@empresa-ejemplo.com"

  Scenario: In block mode personal data in the question is rejected
    Given the HR assistant is running with a spy model and PII_MODE set to "block"
    When I ask "¿Quién es EMP-0004? Mi CURP es GODE561231HDFRRN09"
    Then the response status is 422
    And the body is exactly the detail "personal data not allowed"
    And the model was never called

  Scenario: Personal data in the answer is redacted and reported in the review
    Given the HR assistant is running with a model that answers "Escribe a rh@empresa-ejemplo.com"
    When I ask "¿Quién trabaja en Ventas?"
    Then the response status is 200
    And the answer is "Escribe a [EMAIL]"
    And the review issues are "pii_redacted"
    And the log has a pii_detected audit on "output" with types "email" and count 1
