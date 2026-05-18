"""
Claude Code Style Components - UI elements inspired by Claude Code.
Tool cards, thinking indicators, selection menus.
"""

from typing import List, Optional, Dict, Any, Callable
from rich.console import Console
from rich.panel import Panel
from rich.box import Box
from rich.syntax import Syntax
import json


class ClaudeCodeStyle:
    """Claude Code inspired UI components."""

    def __init__(self, console: Console):
        """Initialize with console."""
        self.console = console

    # ==================== Thinking Indicator ====================

    def thinking(self, message: str = "Thinking") -> None:
        """Show thinking indicator."""
        panel = Panel(
            f"[yellow]...[/yellow] {message}",
            border_style="yellow",
            title="💭",
            box=Box.SIMPLE,
            padding=(0, 1),
        )
        self.console.print(panel)

    def thinking_compact(self) -> None:
        """Show compact thinking indicator."""
        self.console.print("[yellow]▸[/yellow] [dim]Thinking...[/dim]", end="\r", flush=True)

    def stop_thinking(self) -> None:
        """Clear thinking indicator."""
        self.console.print("\r" + " " * 50 + "\r", end="", flush=True)

    # ==================== Tool Card ====================

    def tool_card(
        self,
        tool_name: str,
        params: Dict[str, Any],
        status: str = "running",
    ) -> None:
        """
        Display tool card in Claude Code style.

        Args:
            tool_name: Name of the tool
            params: Tool parameters
            status: Status ('running', 'success', 'error')
        """
        # Border color based on status
        border_colors = {
            "running": "cyan",
            "success": "green",
            "error": "red",
        }
        border = border_colors.get(status, "cyan")

        # Icon based on status
        icons = {
            "running": "⏳",
            "success": "✓",
            "error": "✗",
        }
        icon = icons.get(status, "•")

        # Format parameters
        params_str = self._format_params(params)

        content = f"{icon} [bold cyan]{tool_name}[/bold cyan]({params_str})"

        panel = Panel(
            content,
            border_style=border,
            box=Box.ROUNDED,
            padding=(0, 1),
        )
        self.console.print(panel)

    def tool_card_minimal(
        self,
        tool_name: str,
        params: Dict[str, Any],
    ) -> None:
        """Minimal tool card (single line)."""
        params_str = self._format_params_compact(params)
        self.console.print(
            f"[cyan]▸[/cyan] [bold]{tool_name}[/bold]({params_str})"
        )

    # ==================== Selection Menu ====================

    def selection_menu(
        self,
        title: str,
        options: List[str],
        selected: int = 0,
    ) -> None:
        """Display selection menu."""
        self.console.print(f"[bold]{title}[/bold]\n")

        for i, option in enumerate(options):
            prefix = "▶" if i == selected else " "
            checkbox = "[x]" if i == selected else "[ ]"
            self.console.print(f"  {prefix} {checkbox} {option}")

        self.console.print()

    def selection_menu_compact(
        self,
        options: List[str],
        selected: int = 0,
    ) -> None:
        """Compact selection menu."""
        for i, option in enumerate(options):
            prefix = "▶" if i == selected else " "
            self.console.print(f"{prefix} {option}")

    # ==================== Code Block ====================

    def code_block(
        self,
        code: str,
        language: str = "python",
        title: Optional[str] = None,
    ) -> None:
        """Display code block with syntax highlighting."""
        from rich.syntax import Syntax

        syntax = Syntax(
            code,
            language,
            theme="monokai",
            line_numbers=True,
        )

        if title:
            panel = Panel(
                syntax,
                border_style="cyan",
                title=title,
                box=Box.ROUNDED,
            )
        else:
            panel = syntax

        self.console.print(panel)

    # ==================== JSON Display ====================

    def json_display(
        self,
        data: Any,
        indent: int = 2,
    ) -> None:
        """Display JSON data."""
        json_str = json.dumps(data, indent=indent)
        syntax = Syntax(
            json_str,
            "json",
            theme="monokai",
            line_numbers=True,
        )
        self.console.print(syntax)

    # ==================== Progress ====================

    def progress_simple(
        self,
        current: int,
        total: int,
        message: str = "",
    ) -> None:
        """Simple progress bar."""
        percentage = (current / total * 100) if total > 0 else 0
        bar_length = 30
        filled = int(bar_length * current / total) if total > 0 else 0
        bar = "█" * filled + "░" * (bar_length - filled)

        self.console.print(
            f"\r[{bar}] {percentage:5.1f}% {message}",
            end="",
            flush=True,
        )

    def progress_complete(self) -> None:
        """Complete progress line."""
        self.console.print()

    # ==================== Status Messages ====================

    def success(self, message: str) -> None:
        """Success message."""
        self.console.print(f"[green]✓[/green] {message}")

    def error(self, message: str) -> None:
        """Error message."""
        self.console.print(f"[red]✗[/red] {message}")

    def warning(self, message: str) -> None:
        """Warning message."""
        self.console.print(f"[yellow]⚠[/yellow] {message}")

    def info(self, message: str) -> None:
        """Info message."""
        self.console.print(f"[cyan]ℹ[/cyan] {message}")

    # ==================== Divider ====================

    def divider(self, style: str = "dim") -> None:
        """Horizontal divider."""
        self.console.print(f"[{style}]" + "─" * 60 + f"[/{style}]")

    # ==================== Helpers ====================

    def _format_params(self, params: Dict[str, Any]) -> str:
        """Format parameters for display."""
        parts = []
        for key, value in params.items():
            if isinstance(value, str):
                formatted = f"'{value}'"
            elif isinstance(value, bool):
                formatted = str(value).lower()
            elif isinstance(value, (int, float)):
                formatted = str(value)
            else:
                formatted = str(value)

            parts.append(f"[green]{key}[/green]=[yellow]{formatted}[/yellow]")

        return ", ".join(parts)

    def _format_params_compact(self, params: Dict[str, Any]) -> str:
        """Format parameters compactly."""
        parts = []
        for key, value in params.items():
            if isinstance(value, str) and len(value) > 20:
                value = value[:20] + "..."
            parts.append(f"{key}={value}")
        return ", ".join(parts)


# ==================== Interactive Selection ====================

class InteractiveMenu:
    """Interactive menu for CLI."""

    def __init__(self, console: Console):
        """Initialize menu."""
        self.console = console
        self.selected = 0

    def show(
        self,
        title: str,
        options: List[str],
        on_select: Optional[Callable[[int, str], None]] = None,
    ) -> int:
        """
        Show interactive menu.

        Args:
            title: Menu title
            options: List of options
            on_select: Callback when option selected

        Returns:
            Selected index
        """
        self.selected = 0
        self._render(title, options)

        # Simple keyboard handling (would need readkey for full interactivity)
        # For now, just return first option
        if on_select:
            on_select(self.selected, options[self.selected])

        return self.selected

    def _render(self, title: str, options: List[str]) -> None:
        """Render menu."""
        self.console.print(f"\n[bold]{title}[/bold]\n")

        for i, option in enumerate(options):
            prefix = "▶" if i == self.selected else " "
            self.console.print(f"  {prefix} {option}")

        self.console.print()


def create_claude_style(console: Console) -> ClaudeCodeStyle:
    """Factory function to create ClaudeCodeStyle."""
    return ClaudeCodeStyle(console)