"""
Message rendering - User and Assistant message display.
Supports markdown, code blocks, and rich formatting.
"""

from typing import Optional, Dict, Any
from rich.console import Console
from rich.panel import Panel
from rich.markdown import Markdown
from rich import box


class MessageRenderer:
    """Handles rendering of user and assistant messages."""

    def __init__(self, console: Console):
        """Initialize with console instance."""
        self.console = console

    # ==================== User Messages ====================

    def user_message(
        self,
        message: str,
        show_border: bool = True,
    ) -> None:
        """Print user message."""
        if show_border:
            panel = Panel(
                message,
                border_style="blue",
                box=box.SIMPLE,
                padding=(0, 1),
            )
        else:
            panel = f"[blue]{message}[/blue]"

        self.console.print(panel)

    def user_message_compact(self, message: str) -> None:
        """Print user message in compact mode."""
        self.console.print(f"[blue]▸[/blue] {message}")

    # ==================== Assistant Messages ====================

    def assistant_message(
        self,
        message: str,
        render_markdown: bool = True,
        show_border: bool = True,
        model_name: Optional[str] = None,
        tokens: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Print assistant message with optional model name and token stats.

        Args:
            message: Message content
            render_markdown: Render markdown if True
            show_border: Show panel border if True
            model_name: Model name to show in title
            tokens: Token stats dict with prompt_tokens, completion_tokens, total_tokens
        """
        if render_markdown:
            content = Markdown(message, code_theme="monokai")
        else:
            content = message

        # Build title with optional model name
        title = "✦ Assistant"
        if model_name:
            # Shorten model name for display
            short = model_name.split("/")[-1].split(":")[0]
            title += f" [dim]({short})[/]"

        if show_border:
            panel = Panel(
                content,
                border_style="green",
                title=title,
                box=box.ROUNDED,
                padding=(0, 1),
            )
            self.console.print(panel)
        else:
            self.console.print(content)

        self.console.print()

        # Show token stats if available
        if tokens:
            self.token_stats_display(tokens)

    def assistant_message_compact(self, message: str) -> None:
        """Print assistant message in compact mode."""
        self.console.print(f"[green]▸[/green] {message}")

    # ==================== System Messages ====================

    def system_message(self, message: str) -> None:
        """Print system message."""
        self.console.print(f"[dim]▸ {message}[/dim]")

    def system_error(self, message: str) -> None:
        """Print system error."""
        self.console.print(f"[red bold]Error:[/red bold] {message}")

    # ==================== Token Stats ====================

    def token_stats(
        self,
        input_tokens: int,
        output_tokens: int,
        total_tokens: Optional[int] = None,
    ) -> None:
        """Print token statistics."""
        if total_tokens is None:
            total_tokens = input_tokens + output_tokens

        stats = f"[dim]Tokens: {total_tokens} (in: {input_tokens}, out: {output_tokens})[/dim]"
        self.console.print(stats)

    def token_stats_display(self, tokens: Dict[str, Any]) -> None:
        """Pretty token stats display."""
        total = tokens.get("total_tokens", 0)
        prompt = tokens.get("prompt_tokens", 0)
        completion = tokens.get("completion_tokens", 0)

        if total:
            self.console.print(
                f"  [dim]⎿  Tokens: {total}  "
                f"(↑{prompt}  ↓{completion})[/]"
            )

    # ==================== Code Blocks ====================

    def code_block(
        self,
        code: str,
        language: str = "python",
        show_line_numbers: bool = True,
        title: Optional[str] = None,
    ) -> None:
        """Print code block with syntax highlighting."""
        from rich.syntax import Syntax

        syntax = Syntax(
            code,
            language,
            theme="monokai",
            line_numbers=show_line_numbers,
        )

        if title:
            panel = Panel(
                syntax,
                border_style="cyan",
                title=title,
                box=box.ROUNDED,
            )
        else:
            panel = syntax

        self.console.print(panel)

    # ==================== Streaming ====================

    def stream_message_start(self) -> None:
        """Start streaming message."""
        self.console.print("[cyan]▸[/cyan] ", end="", flush=True)

    def stream_message_chunk(self, chunk: str) -> None:
        """Stream message chunk."""
        self.console.print(chunk, end="", flush=True)

    def stream_message_end(self) -> None:
        """End streaming message."""
        self.console.print()  # Newline


def create_message_renderer(console: Console) -> MessageRenderer:
    """Factory function to create MessageRenderer."""
    return MessageRenderer(console)