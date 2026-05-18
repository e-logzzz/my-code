"""
Main UI Handler - Core rendering logic for terminal interface.
Combines Rich output with PromptToolkit input.
"""

import sys
import threading
import time
from typing import Optional, Dict, Any, List
from dataclasses import dataclass

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.markdown import Markdown
from rich.syntax import Syntax
from rich.box import Box

from .console import init_console
from ..input.prompt import InputManager, get_input_manager


@dataclass
class UIConfig:
    """UI configuration options."""
    syntax_highlight: bool = True
    show_tokens: bool = False
    compact_mode: bool = False
    color_system: str = "standard"
    show_welcome: bool = True
    show_help_hint: bool = True


class UiHandler:
    """
    Main UI handler for terminal interface.
    Handles all output rendering and input management.
    """

    def __init__(self, config: Optional[UIConfig] = None):
        """
        Initialize UI handler.

        Args:
            config: UI configuration
        """
        self.config = config or UIConfig()
        self._console_manager = init_console(self.config.color_system)
        self._input_manager = get_input_manager()
        self._animation_thread: Optional[threading.Thread] = None
        self._animation_running = False

    @property
    def console(self) -> Console:
        """Get Rich console."""
        return self._console_manager.console

    @property
    def input_manager(self) -> InputManager:
        """Get input manager."""
        return self._input_manager

    # ==================== Welcome & Help ====================

    def print_welcome(self, version: str = "1.0.0", model: str = "claude", mode: str = "default"):
        """Print welcome banner (Claude Code minimal style)."""
        if not self.config.show_welcome:
            return

        short_model = model.split("/")[-1].split(":")[0] if ":" in model else model

        self.console.print()
        self.console.print(
            f"  [bold cyan]my-code[/] [dim]v{version}[/] [green]●[/] [dim]ready[/]"
        )
        self.console.print(
            f"  [dim]{mode}[/] [green]{short_model}[/] "
            "[dim]· @tools · /help · Ctrl+C exit[/]"
        )
        self.console.print()

    def print_help(self, commands: List[Dict[str, str]]):
        """Print help table with available commands."""
        table = Table(title="Available Commands", box=Box.ROUNDED)

        table.add_column("Command", style="cyan bold", width=20)
        table.add_column("Description", style="white", width=50)

        for cmd in commands:
            table.add_row(cmd.get("command", ""), cmd.get("description", ""))

        self.console.print(table)

    def print_commands_hint(self):
        """Print quick command hints."""
        self.console.print(
            "[dim]Type /help for commands | @ for tools | Ctrl+C to exit[/dim]"
        )

    # ==================== Messages ====================

    def print_user_message(self, message: str):
        """Print user message in styled panel."""
        panel = Panel(
            message,
            border_style="blue",
            box=Box.SIMPLE,
            padding=(0, 1),
        )
        self.console.print(panel)

    def print_assistant_message(self, message: str):
        """Print assistant message with markdown rendering."""
        # Render markdown
        md = Markdown(message, code_theme="monokai")
        panel = Panel(
            md,
            border_style="green",
            title="✦ Assistant",
            box=Box.ROUNDED,
            padding=(0, 1),
        )
        self.console.print(panel)

    def print_response(self, message: str, tokens: Optional[int] = None):
        """Print full response with optional token count."""
        self.print_assistant_message(message)

        if self.config.show_tokens and tokens:
            self.console.print(f"[dim]Tokens: {tokens}[/dim]")

    # ==================== Tool Calls (Claude Code Style) ====================

    def on_tool_call(self, tool_name: str, params: Dict[str, Any]):
        """Display tool call in Claude Code style."""
        # Format parameters
        params_text = ", ".join(f"[green]{k}[/green]=[yellow]{v}[/yellow]" for k, v in params.items())

        # Create tool call panel
        tool_panel = Panel(
            f"[cyan bold]{tool_name}[/cyan bold]({params_text})",
            border_style="cyan",
            title="🔧 Tool Call",
            box=Box.ROUNDED,
            padding=(0, 1),
        )
        self.console.print(tool_panel)

    def on_tool_result(self, tool_name: str, result: Any, success: bool = True):
        """Display tool result."""
        status_color = "green" if success else "red"
        status_text = "✓" if success else "✗"

        # Format result
        if isinstance(result, str):
            result_str = result
        elif isinstance(result, dict):
            result_str = str(result)
        else:
            result_str = str(result)

        # Truncate long results
        if len(result_str) > 500:
            result_str = result_str[:500] + "..."

        result_panel = Panel(
            f"[{status_color}]{status_text}[/{status_color}] [dim]{result_str}[/dim]",
            border_style=status_color,
            title=f"Result: {tool_name}",
            box=Box.ROUNDED,
            padding=(0, 1),
        )
        self.console.print(result_panel)

    # ==================== Git Diff ====================

    def print_git_diff(self, diff_content: str, file_path: Optional[str] = None):
        """Print git diff with syntax highlighting."""
        if self.config.syntax_highlight:
            syntax = Syntax(
                diff_content,
                "diff",
                theme="monokai",
                line_numbers=True,
            )
        else:
            syntax = diff_content

        title = f"Git Diff: {file_path}" if file_path else "Git Diff"

        panel = Panel(
            syntax,
            border_style="yellow",
            title=title,
            box=Box.ROUNDED,
            padding=(0, 1),
        )
        self.console.print(panel)

    # ==================== Animation ====================

    def start_processing_animation(self, message: str = "Processing"):
        """Start processing animation in background thread."""
        if self._animation_running:
            return

        self._animation_running = True

        def animate():
            frames = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
            i = 0
            while self._animation_running:
                # Write directly to stdout to avoid Rich conflicts
                sys.stdout.write(f"\r{frames[i % len(frames)]} {message}...")
                sys.stdout.flush()
                time.sleep(0.1)
                i += 1
            # Clear line
            sys.stdout.write("\r" + " " * 50 + "\r")
            sys.stdout.flush()

        self._animation_thread = threading.Thread(target=animate, daemon=True)
        self._animation_thread.start()

    def stop_processing_animation(self):
        """Stop processing animation."""
        self._animation_running = False
        if self._animation_thread:
            self._animation_thread.join(timeout=1)

    # ==================== Session Info ====================

    def print_session_info(self, info: Dict[str, Any]):
        """Print session information table."""
        table = Table(title="Session Info", box=Box.ROUNDED)

        table.add_column("Property", style="cyan", width=20)
        table.add_column("Value", style="white", width=30)

        for key, value in info.items():
            table.add_row(key, str(value))

        self.console.print(table)

    def print_tools(self, tools: List[Dict[str, str]]):
        """Print available tools table."""
        table = Table(title="Available Tools", box=Box.ROUNDED)

        table.add_column("Tool", style="cyan bold", width=20)
        table.add_column("Description", style="white", width=50)

        for tool in tools:
            table.add_row(tool.get("name", ""), tool.get("description", ""))

        self.console.print(table)

    # ==================== Progress ====================

    def print_progress(self, current: int, total: int, message: str = ""):
        """Print simple progress indicator."""
        percentage = (current / total * 100) if total > 0 else 0
        bar_length = 20
        filled = int(bar_length * current / total) if total > 0 else 0
        bar = "█" * filled + "░" * (bar_length - filled)

        self.console.print(
            f"\r[{bar}] {percentage:.1f}% {message}",
            end="",
            flush=True,
        )

    def clear_progress(self):
        """Clear progress line."""
        sys.stdout.write("\r" + " " * 50 + "\r")
        sys.stdout.flush()


# Global UI handler
_ui_handler: Optional[UiHandler] = None


def get_ui_handler(config: Optional[UIConfig] = None) -> UiHandler:
    """Get or create global UI handler."""
    global _ui_handler
    if _ui_handler is None:
        _ui_handler = UiHandler(config)
    return _ui_handler


def init_ui_handler(config: Optional[UIConfig] = None) -> UiHandler:
    """Initialize UI handler with config."""
    global _ui_handler
    _ui_handler = UiHandler(config)
    return _ui_handler