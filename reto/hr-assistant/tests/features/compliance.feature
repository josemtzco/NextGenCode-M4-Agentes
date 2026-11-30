Feature: Compliance rules checked at startup
  With ENVIRONMENT=production the HR assistant refuses to start with an unsafe
  configuration, and the error never reveals an API key.

  Scenario Outline: Production refuses to start with an unsafe setting
    Given a safe production configuration
    When the product starts with "<settings>"
    Then it refuses to start naming "<variable>"
    And the error does not reveal any API key

    Examples:
      | settings                                 | variable       |
      | MODEL_PROVIDER=fake                      | MODEL_PROVIDER |
      | API_KEYS=                                | API_KEYS       |
      | API_KEYS=alpha:short-key-01              | API_KEYS       |
      | LANGSMITH_TRACING=true;HIDE_INPUTS=false  | HIDE_INPUTS    |
      | LANGSMITH_TRACING=true;HIDE_OUTPUTS=false | HIDE_OUTPUTS   |

  Scenario Outline: Production starts with a safe configuration
    Given a safe production configuration
    When the product starts with "<settings>"
    Then it starts in the "production" environment

    Examples:
      | settings                                                |
      | LANGSMITH_TRACING=false                                 |
      | LANGSMITH_TRACING=true;HIDE_INPUTS=true;HIDE_OUTPUTS=true |

  Scenario: Development accepts the fake model and short keys
    Given a development configuration
    When the product starts with "MODEL_PROVIDER=fake;API_KEYS=alpha:short"
    Then it starts in the "development" environment
