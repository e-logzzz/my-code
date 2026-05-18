"""
Toolbar - Bottom status bar for CLI.
Shows current mode, model, and keyboard shortcuts.
"""

from typing import Optional, Dict
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.layout.containers import Window
from prompt_toolkit.formatted_text import FormattedText


class Toolbar:
    """Bottom toolbar for status display."""

    def __init__(
        self,
        mode: str = "default",
        model: str = "claude",
        shortcuts: Optional[Dict[str, str]] = None,
    ):
        """Initialize toolbar."""
        self.mode = mode
        self.model = model
        self.shortcuts = shortcuts or self._default_shortcuts()

    def _default_shortcuts(self) -> Dict[str, str]:
        """Get default keyboard shortcuts."""
        return {
            "Ctrl+C": "Interrupt",
            "Ctrl+L": "Clear",
            "Shift+Tab": "Switch Mode",
            "Alt+Enter": "Multiline",
        }

    def get_formatted_text(self) -> FormattedText:
        """Get formatted text for toolbar."""
        # Mode indicator
        mode_colors = {
            "default": "cyan",
            "agent": "green",
            "edit": "yellow",
        }
        mode_color = mode_colors.get(self.mode, "cyan")

        # Build toolbar text
        parts = []

        # Mode
        parts.append(("[bold]Mode:[/bold] ", ""))
        parts.append((f"[{mode_color}]{self.mode.upper()}[/{mode_color}]", ""))

        # Separator
        parts.append((" │ ", ""))

        # Model
        parts.append(("[bold]Model:[/bold] ", ""))
        parts.append((f"[cyan]{self.model}[/cyan]", ""))

        # Separator
        parts.append((" │ ", ""))

        # Shortcuts
        parts.append(("[dim]Shortcuts:[/dim] ", ""))
        for i, (key, action) in enumerate(self.shortcuts.items()):
            if i > 0:
                parts.append((" | ", ""))
            parts.append((f"[yellow]{key}[/yellow]", ""))
            parts.append((f" [dim]{action}[/dim]", ""))

        return FormattedText(parts)

    def create_window(self, height: int = 1) -> Window:
        """Create toolbar window."""
        return Window(
            FormattedTextControl(text=self.get_formatted_text()),
            height=height,
            style="bg:ansiblack",
        )

    def update_mode(self, mode: str) -> None:
        """Update current mode."""
        self.mode = mode

    def update_model(self, model: str) -> None:
        """Update current model."""
        self.model = model

    def update_shortcuts(self, shortcuts: Dict[str, str]) -> None:
        """Update keyboard shortcuts."""
        self.shortcuts = shortcuts

    def get_status_text(self) -> str:
        """Get simple status text (without formatting)."""
        return f"Mode: {self.mode.upper()} | Model: {self.model}"


class StatusBar:
    """Simple status bar for display."""

    def __init__(self, console):
        """Initialize with console."""
        self.console = console

    def show(
        self,
        mode: Optional[str] = None,
        model: Optional[str] = None,
        tokens: Optional[int] = None,
    ) -> None:
        """Show status bar."""
        parts = []

        if mode:
            parts.append(f"[cyan]Mode:[/cyan] {mode}")
        if model:
            parts.append(f"[green]Model:[/green] {model}")
        if tokens is not None:
            parts.append(f"[yellow]Tokens:[/yellow] {tokens}")

        if parts:
            self.console.print(" │ ".join(parts))

    def clear(self) -> None:
        """Clear status line."""
        self.console.print("\r" + " " * 80 + "\r", end="")


def create_toolbar(
    mode: str = "default",
    model: str = "claude",
    shortcuts: Optional[Dict[str, str]] = None,
) -> Toolbar:
    """Factory function to create Toolbar."""
    return Toolbar(mode, model, shortcuts)


def create_status_bar(console) -> StatusBar:
    """Factory function to create StatusBar."""
    return StatusBar(console)