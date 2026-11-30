# Lista de compliance

Con `ENVIRONMENT=production`, `load_config` (en `app/config.py`) llama a `enforce_compliance`
(en `app/compliance.py`) y el producto **se niega a arrancar** si alguna regla de producción falla.
El error junta todas las violaciones y nombra la variable, el cliente y el largo; nunca el valor de
una clave. Fuera de producción las reglas de producción no se aplican, pero las de acceso sí.

Cada regla se comprueba con `uv run python -m verification unit` (pytest con cobertura).

| Regla | Dónde está en el código | Cómo se comprueba |
| --- | --- | --- |
| En producción `MODEL_PROVIDER` no puede ser `fake` | `app/compliance.py`, `_provider_violations` | `tests/test_compliance.py::test_each_production_rule_is_reported_on_its_own[fake_model]`; escenario «Production refuses to start with an unsafe setting» (`MODEL_PROVIDER=fake`) en `tests/features/compliance.feature` |
| En producción `API_KEYS` no puede estar vacía | `app/compliance.py`, `_api_key_violations` | `tests/test_compliance.py` (`no_api_keys`); escenario con `API_KEYS=` en `tests/features/compliance.feature` |
| En producción cada clave tiene 16 caracteres o más | `app/compliance.py`, `_api_key_violations` (`MIN_API_KEY_CHARS`) | `tests/test_compliance.py` (`key_shorter_than_16` y `safe_config_with_a_16_char_key`); escenario con `API_KEYS=alpha:short-key-01` |
| En producción, con `LANGSMITH_TRACING=true`, `HIDE_INPUTS` y `HIDE_OUTPUTS` valen `true` | `app/compliance.py`, `_tracing_violations` | `tests/test_compliance.py` (`tracing_shows_inputs`, `tracing_shows_outputs`, `tracing_off_hides_nothing_needed`); escenarios con `HIDE_INPUTS=false` y `HIDE_OUTPUTS=false` |
| Todas las violaciones salen juntas y sin valores de claves | `app/compliance.py`, `enforce_compliance` | `tests/test_compliance.py::test_all_violations_are_reported_together_without_revealing_keys`; paso «the error does not reveal any API key» |
| `ENVIRONMENT` solo acepta `development` o `production`: un valor mal escrito no se salta las reglas | `app/config.py`, `_access_settings` | `tests/test_config.py::test_invalid_environment_or_rate_limit_stops_startup[misspelled_environment]` |
| `API_KEYS` mal formada impide arrancar; el error dice la entrada y su largo, nunca su valor | `app/security.py`, `parse_api_keys` y `_entry_error` | `tests/test_security.py::test_malformed_api_keys_stop_startup_naming_the_length_but_not_the_value` |
| La clave no aparece en `repr` de la configuración | `app/config.py`, campo `api_keys` con `repr=False` | `tests/test_config.py::test_access_settings_default_to_development_and_keys_stay_out_of_repr` |
| `POST /ask` y `GET /metrics` exigen `X-API-Key`; sin clave o con una inválida, `401` con texto fijo y sin leer el cuerpo | `app/main.py`, `_add_access_control`; `app/security.py`, `ApiKeys.client_for` | `tests/features/security.feature` (escenarios de 401 y de `/metrics`); `tests/test_api.py::test_invalid_json_without_a_key_is_rejected_with_401_not_422` |
| Las claves se comparan con `hmac.compare_digest` contra todas las entradas | `app/security.py`, `ApiKeys.client_for` | `tests/test_security.py::test_missing_or_unknown_key_has_no_client` y revisión de código |
| La clave nunca se escribe en el log ni en la traza; el log y la traza llevan solo `client` | `app/main.py` (eventos `request`, `agent_run`, `audit`); `app/tracing.py`, `context` | Escenario «The API key never appears in the log»; `tests/test_tracing.py::test_trace_context_carries_request_id_and_client_but_never_the_key` |
| Más de `RATE_LIMIT_PER_MINUTE` peticiones por minuto y cliente dan `429` con `Retry-After` | `app/security.py`, `RateLimiter`; `app/main.py`, `_add_access_control` | `tests/test_security.py` (pruebas de `RateLimiter`); escenarios de límite en `tests/features/security.feature`; `tests/test_api.py::test_rejected_access_still_carries_the_request_id` |
| La página guarda la clave en `sessionStorage`, en un campo de tipo contraseña | `app/static/index.html` | `tests/test_api.py::test_page_asks_for_the_key_in_a_password_field_kept_in_session_storage`; pruebas de `e2e/test_chat.py` |
