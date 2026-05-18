"""
UI Components - Reusable UI elements for terminal interface.
Welcome banners, help tables, status displays.
"""

from typing import List, Dict, Optional
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.box import Box


class UIComponents:
    """Collection of reusable UI components."""

    def __init__(self, console: Console):
        """Initialize with console instance."""
        self.console = console

    # ==================== Welcome ====================

    def welcome_banner(
        self,
        title: str = "my-code",
        version: str = "1.0.0",
        subtitle: Optional[str] = None,
    ) -> None:
        """Print welcome banner minimal."""
        self.console.print()
        self.console.print(
            f"  [bold cyan]{title}[/] [dim]v{version}[/] [green]●[/] [dim]ready[/]"
        )
        if subtitle:
            self.console.print(f"  [dim]{subtitle}[/dim]")
        self.console.print()

    def welcome_minimal(self, title: str = "my-code") -> None:
        """Print minimal welcome."""
        self.console.print(f"[bold cyan]{title}[/bold cyan] [dim]terminal interface[/dim]")

    # ==================== Help ====================

    def help_table(
        self,
        commands: List[Dict[str, str]],
        title: str = "Commands",
    ) -> None:
        """Print help table."""
        table = Table(title=title, box=Box.ROUNDED, show_header=True)

        table.add_column("Command", style="cyan bold", width=20)
        table.add_column("Description", style="white", width=50)

        for cmd in commands:
            table.add_row(
                cmd.get("command", ""),
                cmd.get("description", "")
            )

        self.console.print(table)

    def quick_help(self) -> None:
        """Print quick help hints."""
        self.console.print(
            "[dim]/help - commands  |  @ - tools  |  Ctrl+C - exit[/dim]"
        )

    # ==================== Status ====================

    def status_panel(
        self,
        title: str,
        items: Dict[str, str],
        style: str = "cyan",
    ) -> None:
        """Print status panel."""
        table = Table(box=Box.SIMPLE, padding=(0, 1))

        table.add_column("Key", style=f"{style} bold", width=20)
        table.add_column("Value", style="white", width=40)

        for key, value in items.items():
            table.add_row(key, value)

        panel = Panel(
            table,
            border_style=style,
            title=title,
            box=Box.ROUNDED,
        )
        self.console.print(panel)

    def info_row(self, key: str, value: str) -> None:
        """Print single info row."""
        self.console.print(f"[cyan]{key}:[/cyan] [white]{value}[/white]")

    # ==================== Tools ====================

    def tools_list(
        self,
        tools: List[Dict[str, str]],
        title: str = "Available Tools",
    ) -> None:
        """Print tools list."""
        table = Table(title=title, box=Box.ROUNDED, show_header=True)

        table.add_column("Tool", style="cyan bold", width=20)
        table.add_column("Description", style="white", width=50)

        for tool in tools:
            table.add_row(
                tool.get("name", ""),
                tool.get("description", "")
            )

        self.console.print(table)

    # ==================== Divider ====================

    def divider(self, char: str = "─", color: str = "dim") -> None:
        """Print horizontal divider."""
        self.console.print(f"[{color}]{char * 60}[/{color}]")

    def spacer(self, lines: int = 1) -> None:
        """Print spacer lines."""
        for _ in range(lines):
            self.console.print()

    # ==================== Error & Success ====================

    def error(self, message: str) -> None:
        """Print error message."""
        self.console.print(f"[bold red]✗ Error:[/bold red] {message}")

    def success(self, message: str) -> None:
        """Print success message."""
        self.console.print(f"[bold green]✓[/bold green] {message}")

    def warning(self, message: str) -> None:
        """Print warning message."""
        self.console.print(f"[bold yellow]⚠ Warning:[/bold yellow] {message}")

    def info(self, message: str) -> None:
        """Print info message."""
        self.console.print(f"[bold cyan]ℹ[/bold cyan] {message}")


def create_components(console: Console) -> UIComponents:
    """Factory function to create UIComponents."""
    return UIComponents(console)