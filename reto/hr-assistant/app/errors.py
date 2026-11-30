"""Errores compartidos por los módulos que validan el arranque.

``ConfigError`` vive aquí para que ``config``, ``security`` y ``compliance`` lo usen
sin importarse en círculo. ``app.config`` lo vuelve a exportar.
"""


class ConfigError(ValueError):
    """Error de configuración que impide arrancar la aplicación."""
