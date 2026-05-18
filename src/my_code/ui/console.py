"""
Rich Console setup for terminal output.
Provides rich formatting, syntax highlighting, and themed output.
"""

from rich.console import Console
from rich.theme import Theme

# Custom theme for Claude Code-inspired colors
CUSTOM_THEME = Theme({
    "info": "cyan",
    "success": "green",
    "warning": "yellow",
    "error": "red",
    "dim": "dim",
    "bold": "bold",
    "cyan": "cyan",
    "magenta": "magenta",
    "user": "blue",
    "assistant": "green",
    "tool": "cyan",
    "tool_result": "dim",
})


class ConsoleManager:
    """Manages Rich Console instances for output."""

    def __init__(self, color_system: str = "standard"):
        """
        Initialize console manager.

        Args:
            color_system: Color system ('standard' for 16 colors, 'truecolor' for 24-bit)
        """
        self._console = Console(
            theme=CUSTOM_THEME,
            color_system=color_system,
            markup=True,
            emoji=True,
            highlight=True,
        )

        # Secondary console for stderr/errors
        self._error_console = Console(
            theme=CUSTOM_THEME,
            color_system=color_system,
            file=None,  # Will be set to stderr
            markup=True,
        )

    @property
    def console(self) -> Console:
        """Get main console instance."""
        return self._console

    @property
    def error_console(self) -> Console:
        """Get error console instance."""
        return self._error_console

    def print(self, *args, **kwargs):
        """Print to main console."""
        self._console.print(*args, **kwargs)

    def print_error(self, *args, **kwargs):
        """Print to error console."""
        self._error_console.print(*args, **kwargs)

    def clear(self):
        """Clear the terminal screen."""
        self._console.clear()

    def size(self) -> tuple:
        """Get console size (width, height)."""
        return self._console.size

    def input(self, prompt: str = "") -> str:
        """Read input from console."""
        return self._console.input(prompt)


# Global console instance
_console_manager: ConsoleManager = None


def get_console(color_system: str = "standard") -> ConsoleManager:
    """Get or create global console manager."""
    global _console_manager
    if _console_manager is None:
        _console_manager = ConsoleManager(color_system)
    return _console_manager


def init_console(color_system: str = "standard") -> ConsoleManager:
    """Initialize console with specific color system."""
    global _console_manager
    _console_manager = ConsoleManager(color_system)
    return _console_manager