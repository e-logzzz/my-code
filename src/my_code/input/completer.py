"""
Autocomplete - Command and tool completion for CLI input.
Provides /commands and @tools autocomplete.
"""

from typing import List, Optional
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.document import Document


class CommandCompleter(Completer):
    """Completer for slash commands."""

    def __init__(
        self,
        commands: List[str],
        descriptions: Optional[dict] = None,
    ):
        """
        Initialize command completer.

        Args:
            commands: List of command names (without /)
            descriptions: Optional dict mapping command to description
        """
        self.commands = commands
        self.descriptions = descriptions or {}

    def get_completions(
        self,
        document: Document,
        complete_event,
    ) -> List[Completion]:
        """Get completions for current input."""
        text = document.text_before_cursor

        # Only complete after /
        if not text.startswith("/"):
            return []

        # Get partial command (without /)
        partial = text[1:].strip()

        # Filter matching commands
        matches = [
            cmd for cmd in self.commands
            if cmd.startswith(partial.lower())
        ]

        # Generate completions
        for cmd in matches:
            description = self.descriptions.get(cmd, "")
            display = f"/{cmd}" if not partial else cmd

            yield Completion(
                display,
                start_position=-len(partial) - 1,  # Include /
                display_meta=description,
            )


class ToolCompleter(Completer):
    """Completer for @tool references."""

    def __init__(
        self,
        tools: List[str],
        descriptions: Optional[dict] = None,
    ):
        """
        Initialize tool completer.

        Args:
            tools: List of tool names (without @)
            descriptions: Optional dict mapping tool to description
        """
        self.tools = tools
        self.descriptions = descriptions or {}

    def get_completions(
        self,
        document: Document,
        complete_event,
    ) -> List[Completion]:
        """Get completions for current input."""
        text = document.text_before_cursor

        # Find last @ before cursor
        last_at = text.rfind("@")
        if last_at == -1:
            return []

        # Get partial tool name
        partial = text[last_at + 1:].strip()

        # Filter matching tools
        matches = [
            tool for tool in self.tools
            if tool.lower().startswith(partial.lower())
        ]

        # Generate completions
        for tool in matches:
            description = self.descriptions.get(tool, "")
            display = f"@{tool}" if not partial else tool

            yield Completion(
                display,
                start_position=-len(partial) - 1,  # Include @
                display_meta=description,
            )


class HybridCompleter(Completer):
    """Combined completer for commands and tools."""

    def __init__(
        self,
        commands: List[str],
        tools: List[str],
        command_descriptions: Optional[dict] = None,
        tool_descriptions: Optional[dict] = None,
    ):
        """Initialize hybrid completer."""
        self._command_completer = CommandCompleter(commands, command_descriptions)
        self._tool_completer = ToolCompleter(tools, tool_descriptions)

    def get_completions(
        self,
        document: Document,
        complete_event,
    ) -> List[Completion]:
        """Get completions for commands and tools."""
        text = document.text_before_cursor

        # Determine which completer to use
        last_at = text.rfind("@")
        last_slash = text.rfind("/")

        # Use tool completer if @ is more recent
        if last_at > last_slash:
            return list(self._tool_completer.get_completions(document, complete_event))
        else:
            return list(self._command_completer.get_completions(document, complete_event))


# ==================== Default Commands ====================

DEFAULT_COMMANDS = {
    "help": "Show available commands",
    "clear": "Clear terminal screen",
    "exit": "Exit the application",
    "quit": "Exit the application",
    "status": "Show session status",
    "tools": "List available tools",
    "history": "Show command history",
    "config": "Show configuration",
    "model": "Switch AI model",
    "mode": "Switch mode (default/agent)",
}


def create_command_completer(
    commands: Optional[List[str]] = None,
    descriptions: Optional[dict] = None,
) -> CommandCompleter:
    """Create command completer with defaults."""
    if commands is None:
        commands = list(DEFAULT_COMMANDS.keys())
    if descriptions is None:
        descriptions = DEFAULT_COMMANDS

    return CommandCompleter(commands, descriptions)


def create_tool_completer(
    tools: List[str],
    descriptions: Optional[dict] = None,
) -> ToolCompleter:
    """Create tool completer."""
    return ToolCompleter(tools, descriptions or {})


def create_hybrid_completer(
    commands: Optional[List[str]] = None,
    tools: Optional[List[str]] = None,
    command_descriptions: Optional[dict] = None,
    tool_descriptions: Optional[dict] = None,
) -> HybridCompleter:
    """Create hybrid completer."""
    if commands is None:
        commands = list(DEFAULT_COMMANDS.keys())
    if command_descriptions is None:
        command_descriptions = DEFAULT_COMMANDS

    return HybridCompleter(commands, tools or [], command_descriptions, tool_descriptions or {})