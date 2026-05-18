"""UI package for terminal interface."""

from .console import ConsoleManager, get_console, init_console
from .handler import UiHandler, get_ui_handler, init_ui_handler, UIConfig

__all__ = [
    "ConsoleManager",
    "get_console",
    "init_console",
    "UiHandler",
    "get_ui_handler",
    "init_ui_handler",
    "UIConfig",
]