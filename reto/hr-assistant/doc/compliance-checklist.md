# Lista de compliance

Con `ENVIRONMENT=production`, `load_config` (en `app/config.py`) llama a `enforce_compliance`
(en `app/compliance.py`) y el producto **se niega a arrancar** si alguna regla de producción falla.
El error junta todas las violaciones y nombra la variable, el cliente y el largo; nunca el valor de
una clave. Fuera de producción las reglas de producción no se aplican, pero las de acceso y las de
seguridad del reto sí.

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
| La clave nunca se escribe en el log ni en la traza; el log y la traza llevan solo `client` | `app/main.py` (eventos `request`, `agent_run`, `audit`); `app/request_hooks.py`, `RequestHooks` (`agent_run`, `audit` de `tool_call` y `delegation`); `app/tracing.py`, `context` | Escenario «The API key never appears in the log»; `tests/test_tracing.py::test_trace_context_carries_request_id_and_client_but_never_the_key` |
| Más de `RATE_LIMIT_PER_MINUTE` peticiones por minuto y cliente dan `429` con `Retry-After` | `app/security.py`, `RateLimiter`; `app/main.py`, `_add_access_control` | `tests/test_security.py` (pruebas de `RateLimiter`); escenarios de límite en `tests/features/security.feature`; `tests/test_api.py::test_rejected_access_still_carries_the_request_id` |
| La página guarda la clave en `sessionStorage`, en un campo de tipo contraseña | `app/static/index.html` | `tests/test_api.py::test_page_asks_for_the_key_in_a_password_field_kept_in_session_storage`; pruebas de `e2e/test_chat.py` |

## Reglas del reto (seguridad)

Estas reglas aplican en cualquier `ENVIRONMENT`. Las amenazas que cubren están en `doc/security.md`.

| Regla | Dónde está en el código | Cómo se comprueba |
| --- | --- | --- |
| Cada entrada de `API_KEYS` es `cliente:clave` o `cliente:clave:scopes`; la clave no lleva `:`; sin scopes vale `ask` | `app/security.py`, `_parse_entry` | `tests/test_security.py::test_api_keys_are_trimmed_and_split_by_client`; `tests/features/scopes.feature` (cliente `asker` sin scopes) |
| Un scope vacío o desconocido impide arrancar; el error dice la entrada y su largo, nunca su valor | `app/security.py`, `_parse_scopes` y `_entry_error` | `tests/test_scopes.py::test_empty_or_unknown_scope_stops_startup_without_revealing_the_key` |
| `POST /ask` exige el scope `ask` y `GET /metrics` el scope `metrics`; si falta, `403 {"detail": "forbidden"}` | `app/main.py`, `REQUIRED_SCOPES` y `_add_access_control`; `app/security.py`, `ApiKeys.allows` | Escenario «A key without the needed scope gets 403 on each protected path» en `tests/features/scopes.feature` |
| Las revisiones de acceso van en orden 401, 403 y 429; un 401 o un 403 no gasta cupo | `app/main.py`, `_add_access_control` | Escenario «Access is checked as 401, then 403, then 429» |
| `PII_MODE` solo acepta `redact` o `block`, e `INJECTION_MODE` solo `audit` o `block`; otro valor impide arrancar | `app/config.py`, `_guardrail_settings` y `_choice` | `tests/test_config.py::test_challenge_settings_default_to_the_specification` (por omisión `redact` y `audit`); `tests/test_config.py::test_challenge_settings_accept_their_other_valid_values` (`block` en los dos); `tests/test_config.py::test_invalid_challenge_setting_stops_startup[unknown_pii_mode]` y `[unknown_injection_mode]` (el error nombra la variable) |
| Los caracteres `Cc` y `Cf` (salvo `\n` y `\t`) se quitan de la pregunta y del historial antes de cualquier otra revisión; una pregunta que queda vacía da `422` | `app/guardrails.py`, `strip_control_chars`; `app/screening.py`, `screen_input` | `tests/test_guardrails.py::test_control_characters_are_removed_and_a_question_left_empty_is_rejected` |
| Los datos personales de la entrada se redactan antes de cualquier modelo (incluida la regla del supervisor); con `PII_MODE=block`, `422 {"detail": "personal data not allowed"}` sin llamar a ningún modelo | `app/pii.py`, `redact_pii`; `app/screening.py`, `screen_input` | `tests/test_pii.py`; escenarios de `tests/features/pii.feature` |
| La respuesta final se redacta siempre después del revisor y agrega el issue `pii_redacted` | `app/pii.py`, `output_check`; `app/main.py`, `_review` | Escenario «Personal data in the answer is redacted and reported in the review» |
| Una pregunta con PII de entrada nunca se lee ni se guarda en la caché de respuestas | `app/main.py`, `ask` (`input_had_pii`); `app/answer_cache.py`, `is_eligible` | `tests/features/answer_cache.feature` |
| La heurística de inyección audita (`INJECTION_MODE=audit`) o rechaza con `422 {"detail": "request blocked by guardrail"}` (`block`) sin llamar a ningún modelo | `app/guardrails.py`, `looks_like_injection`; `app/screening.py`, `screen_input` | `tests/test_guardrails.py`; `tests/features/guardrails.feature` |
| Todo `audit` lleva `action` y `client`, y nunca una clave, el texto de la pregunta, el de la respuesta ni un valor de PII | `app/screening.py`, `Auditor` y `audit_startup`; `app/main.py`, `_add_access_control` y `_review`; `app/request_hooks.py`, `RequestHooks.tool_callback` y `RequestHooks.delegated` | `tests/test_audit.py::test_audit_events_carry_action_and_client_and_never_text_or_keys` |
| En producción, `render.yaml` fija `PII_MODE=redact` e `INJECTION_MODE=block` | `render.yaml` | Revisión de código del Blueprint |
