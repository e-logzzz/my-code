"""
Git Diff Display - Syntax highlighted diff rendering.
Shows file changes with colored additions and deletions.
"""

from typing import Optional, List, Tuple
from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table
from rich.box import Box


class DiffDisplay:
    """Handles display of git diffs and file changes."""

    def __init__(self, console: Console):
        """Initialize with console instance."""
        self.console = console

    # ==================== Git Diff ====================

    def git_diff(
        self,
        diff_content: str,
        file_path: Optional[str] = None,
        syntax_highlight: bool = True,
    ) -> None:
        """Display git diff with syntax highlighting."""
        if syntax_highlight:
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

    def git_diff_compact(
        self,
        diff_content: str,
        file_path: Optional[str] = None,
    ) -> None:
        """Display git diff in compact mode."""
        # Count changes
        lines = diff_content.split("\n")
        additions = sum(1 for line in lines if line.startswith("+") and not line.startswith("+++"))
        deletions = sum(1 for line in lines if line.startswith("-") and not line.startswith("---"))

        # Summary line
        summary = f"[green]+{additions}[/green] [red]-{deletions}[/red]"
        if file_path:
            summary = f"[cyan]{file_path}[/cyan]: {summary}"

        self.console.print(summary)

    # ==================== File Changes ====================

    def file_change(
        self,
        file_path: str,
        old_content: Optional[str] = None,
        new_content: Optional[str] = None,
        language: str = "python",
    ) -> None:
        """Display file change with syntax highlighting."""
        if old_content and new_content:
            # Show diff between old and new
            from difflib import unified_diff

            diff = "\n".join(unified_diff(
                old_content.split("\n"),
                new_content.split("\n"),
                fromfile=f"a/{file_path}",
                tofile=f"b/{file_path}",
                lineterm=""
            ))

            self.git_diff(diff, file_path)

        elif new_content:
            # Show new content
            syntax = Syntax(
                new_content,
                language,
                theme="monokai",
                line_numbers=True,
            )

            panel = Panel(
                syntax,
                border_style="green",
                title=f"New: {file_path}",
                box=Box.ROUNDED,
                padding=(0, 1),
            )
            self.console.print(panel)

    # ==================== Summary ====================

    def diff_summary(
        self,
        changes: List[Tuple[str, int, int]],
    ) -> None:
        """Display summary of multiple file changes."""
        table = Table(title="Changes Summary", box=Box.ROUNDED)

        table.add_column("File", style="cyan", width=30)
        table.add_column("Additions", style="green", width=10)
        table.add_column("Deletions", style="red", width=10)

        for file_path, additions, deletions in changes:
            table.add_row(
                file_path,
                f"+{additions}",
                f"-{deletions}"
            )

        self.console.print(table)

    # ==================== Inline Diff ====================

    def inline_diff(
        self,
        old_line: str,
        new_line: str,
    ) -> None:
        """Display inline diff of two lines."""
        from difflib import SequenceMatcher

        matcher = SequenceMatcher(None, old_line, new_line)
        result = []

        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == "equal":
                result.append(f"[dim]{old_line[i1:i2]}[/dim]")
            elif tag == "replace":
                result.append(f"[red]{old_line[i1:i2]}[/red] → [green]{new_line[j1:j2]}[/green]")
            elif tag == "delete":
                result.append(f"[red]{old_line[i1:i2]}[/red]")
            elif tag == "insert":
                result.append(f"[green]{new_line[j1:j2]}[/green]")

        self.console.print("".join(result))


def create_diff_display(console: Console) -> DiffDisplay:
    """Factory function to create DiffDisplay."""
    return DiffDisplay(console)