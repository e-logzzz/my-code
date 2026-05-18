"""
Tool Call Display - Claude Code style tool invocation display.
Shows tool name, parameters, and results with colored borders.
"""

from typing import Dict, Any, Optional, List
from rich.console import Console
from rich.panel import Panel
from rich.box import Box
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
import json


class ToolDisplay:
    """Handles display of tool calls in Claude Code style."""

    def __init__(self, console: Console):
        """Initialize with console instance."""
        self.console = console

    # ==================== Tool Call ====================

    def tool_call(
        self,
        tool_name: str,
        params: Dict[str, Any],
        compact: bool = False,
    ) -> None:
        """Display tool call invocation."""
        # Format parameters
        params_str = self._format_params(params)

        if compact:
            # Compact style: tool_name → params
            self.console.print(
                f"[cyan]▸[/cyan] [bold cyan]{tool_name}[/bold cyan] "
                f"[dim]→[/dim] {params_str}"
            )
        else:
            # Full panel style
            content = f"[bold cyan]{tool_name}[/bold cyan]({params_str})"

            panel = Panel(
                content,
                border_style="cyan",
                title="🔧 Tool Call",
                box=Box.ROUNDED,
                padding=(0, 1),
            )
            self.console.print(panel)

    def tool_call_thinking(self, tool_name: str, params: Dict[str, Any]) -> None:
        """Display tool call in 'thinking' state."""
        params_str = self._format_params(params)

        content = f"[bold cyan]{tool_name}[/bold cyan]({params_str})"

        panel = Panel(
            content,
            border_style="yellow",
            title="💭 Thinking...",
            box=Box.ROUNDED,
            padding=(0, 1),
        )
        self.console.print(panel)

    # ==================== Tool Result ====================

    def tool_result(
        self,
        tool_name: str,
        result: Any,
        success: bool = True,
        truncate: bool = True,
        max_length: int = 500,
    ) -> None:
        """Display tool result."""
        # Format result
        result_str = self._format_result(result)

        # Truncate if needed
        if truncate and len(result_str) > max_length:
            result_str = result_str[:max_length] + "..."

        # Status indicator
        status_color = "green" if success else "red"
        status_icon = "✓" if success else "✗"

        content = f"[{status_color}]{status_icon}[/{status_color}] [dim]{result_str}[/dim]"

        border_color = "green" if success else "red"
        title = f"Result: {tool_name}"

        panel = Panel(
            content,
            border_style=border_color,
            title=title,
            box=Box.ROUNDED,
            padding=(0, 1),
        )
        self.console.print(panel)

    def tool_result_compact(
        self,
        tool_name: str,
        result: Any,
        success: bool = True,
    ) -> None:
        """Display tool result in compact mode."""
        result_str = self._format_result(result)

        # Truncate for compact
        if len(result_str) > 100:
            result_str = result_str[:100] + "..."

        status_color = "green" if success else "red"
        status_icon = "✓" if success else "✗"

        self.console.print(
            f"[{status_color}]{status_icon}[/{status_color}] "
            f"[cyan]{tool_name}[/cyan]: [dim]{result_str}[/dim]"
        )

    # ==================== Tool Error ====================

    def tool_error(
        self,
        tool_name: str,
        error: str,
    ) -> None:
        """Display tool error."""
        panel = Panel(
            f"[red bold]✗ Error:[/red bold] {error}",
            border_style="red",
            title=f"Tool Error: {tool_name}",
            box=Box.ROUNDED,
            padding=(0, 1),
        )
        self.console.print(panel)

    # ==================== Tool List ====================

    def tool_list(
        self,
        tools: List[Dict[str, str]],
        title: str = "Available Tools",
    ) -> None:
        """Display list of available tools."""
        from rich.table import Table

        table = Table(title=title, box=Box.ROUNDED)

        table.add_column("Tool", style="cyan bold", width=20)
        table.add_column("Description", style="white", width=50)

        for tool in tools:
            table.add_row(
                tool.get("name", ""),
                tool.get("description", "")
            )

        self.console.print(table)

    # ==================== Helpers ====================

    def _format_params(self, params: Dict[str, Any]) -> str:
        """Format parameters for display."""
        parts = []
        for key, value in params.items():
            if isinstance(value, str):
                formatted_value = f"'{value}'"
            elif isinstance(value, bool):
                formatted_value = str(value).lower()
            elif isinstance(value, (int, float)):
                formatted_value = str(value)
            else:
                formatted_value = str(value)

            parts.append(f"[green]{key}[/green]=[yellow]{formatted_value}[/yellow]")

        return ", ".join(parts)

    def _format_result(self, result: Any) -> str:
        """Format result for display."""
        if result is None:
            return "(empty)"

        if isinstance(result, str):
            return result

        if isinstance(result, dict):
            return json.dumps(result, indent=2)

        if isinstance(result, list):
            if len(result) == 0:
                return "(empty list)"
            return f"{len(result)} items"

        return str(result)


# ==================== Progress ====================

class ToolProgress:
    """Handles progress display for tool operations."""

    def __init__(self, console: Console):
        """Initialize with console instance."""
        self.console = console
        self._progress: Optional[Progress] = None

    def start(self, description: str = "Processing...") -> None:
        """Start progress display."""
        self._progress = Progress(
            SpinnerColumn(),
            TextColumn("[bold]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=self.console,
        )
        self._progress.start()

    def update(self, task_id: int, advance: float = 1) -> None:
        """Update progress."""
        if self._progress:
            self._progress.update(task_id, advance=advance)

    def stop(self) -> None:
        """Stop progress display."""
        if self._progress:
            self._progress.stop()
            self._progress = None


def create_tool_display(console: Console) -> ToolDisplay:
    """Factory function to create ToolDisplay."""
    return ToolDisplay(console)