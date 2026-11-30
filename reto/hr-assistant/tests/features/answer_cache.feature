Feature: Repeated questions are answered from the in-process cache
  With ANSWER_CACHE_TTL_SECONDS above 0, a repeated question without history
  and without personal data is answered without calling any model.

  Scenario: The same question written differently is answered from the cache
    Given the HR assistant is running with a spy model and the answer cache on
    When I ask "¿Quién es EMP-0004?" and then "  ¿QUIÉN es   EMP-0004?  "
    Then both answers are 200 with the same answer, agents and review
    And the second answer comes from the cache with zero steps, tokens and cost
    And the model was called only for the first answer

  Scenario: A question with history is never cached
    Given the HR assistant is running with a spy model and the answer cache on
    When I ask "¿Quién es EMP-0004?" twice with a history
    Then the second answer does not come from the cache

  Scenario: A question with personal data is never cached
    Given the HR assistant is running with a spy model and the answer cache on
    When I ask "¿Quién es EMP-0004? Soy ana.lopez@empresa-ejemplo.com" and then "¿Quién es EMP-0004? Soy ana.lopez@empresa-ejemplo.com"
    Then the second answer does not come from the cache
