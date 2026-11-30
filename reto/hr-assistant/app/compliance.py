"""Compliance como código: las reglas que producción exige para arrancar.

Con ``ENVIRONMENT=production``, ``load_config`` llama a ``enforce_compliance`` y el
producto no arranca si alguna regla falla. Los mensajes nombran la variable, el
cliente y el largo cuando hace falta, nunca el valor de una clave.

La tabla de reglas, con su lugar en el código y su prueba, está en
``doc/compliance-checklist.md``.
"""

from app.errors import ConfigError

PRODUCTION = "production"
FORBIDDEN_PROVIDER = "fake"
MIN_API_KEY_CHARS = 16


def _provider_violations(config):
    """Regla 1: en producción no se usa el modelo simulado.

    :param config: Configuración a revisar
    :type config: app.config.Config
    :return: Violaciones encontradas
    :rtype: list[str]
    """
    if config.model_provider == FORBIDDEN_PROVIDER:
        return [f"MODEL_PROVIDER no puede ser {FORBIDDEN_PROVIDER} en producción"]
    return []


def _api_key_violations(config):
    """Regla 2: hay claves y todas tienen al menos ``MIN_API_KEY_CHARS`` caracteres.

    :param config: Configuración a revisar
    :type config: app.config.Config
    :return: Violaciones encontradas (como máximo una)
    :rtype: list[str]
    """
    if not config.api_keys:
        return ["API_KEYS no puede estar vacía en producción"]
    short = [
        f"{client} (largo {len(key)})"
        for client, key in sorted(config.api_keys.items())
        if len(key) < MIN_API_KEY_CHARS
    ]
    if short:
        return [
            f"API_KEYS: cada clave debe tener al menos {MIN_API_KEY_CHARS} "
            f"caracteres; no los tienen las de {', '.join(short)}"
        ]
    return []


def _tracing_violations(config):
    """Regla 3: con trazas encendidas, entradas y salidas van ocultas.

    :param config: Configuración a revisar
    :type config: app.config.Config
    :return: Violaciones encontradas
    :rtype: list[str]
    """
    if not config.langsmith_tracing:
        return []
    hidden = (
        ("HIDE_INPUTS", config.hide_inputs),
        ("HIDE_OUTPUTS", config.hide_outputs),
    )
    return [
        f"{name} debe ser true si LANGSMITH_TRACING=true en producción"
        for name, value in hidden
        if not value
    ]


def check_compliance(config):
    """Revisa las tres reglas de producción.

    :param config: Configuración a revisar
    :type config: app.config.Config
    :return: Una violación por regla que no se cumple; vacía si cumple todas
    :rtype: list[str]
    """
    return (
        _provider_violations(config)
        + _api_key_violations(config)
        + _tracing_violations(config)
    )


def enforce_compliance(config):
    """Impide arrancar en producción si alguna regla no se cumple.

    Fuera de producción no hace nada: en desarrollo y en CI se aceptan el modelo
    simulado y las claves cortas.

    :param config: Configuración ya validada
    :type config: app.config.Config
    :raises app.errors.ConfigError: Con todas las violaciones juntas, sin valores
        de claves
    """
    if config.environment != PRODUCTION:
        return
    violations = check_compliance(config)
    if violations:
        raise ConfigError(
            "ENVIRONMENT=production no cumple las reglas de compliance: "
            + "; ".join(violations)
        )
