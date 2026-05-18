"""
PromptToolkit setup for interactive CLI input.
Provides autocomplete, history, and key bindings.
"""

from typing import Optional
from prompt_toolkit import PromptSession
from prompt_toolkit.completion import Completer
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.styles import Style
from prompt_toolkit.history import FileHistory

# Custom style for prompt
PROMPT_STYLE = Style.from_dict({
    'prompt': 'cyan bold',
    'toolbar': 'bg:ansiblack ansiwhite',
    'toolbar.key': 'ansiyellow bold',
    'toolbar.text': 'ansigreen',
})


class InputManager:
    """Manages interactive input with PromptToolkit."""

    def __init__(
        self,
        history_file: Optional[str] = None,
        completer: Optional[Completer] = None,
        key_bindings: Optional[KeyBindings] = None,
    ):
        """
        Initialize input manager.

        Args:
            history_file: Path to history file for command history
            completer: Custom completer for autocomplete
            key_bindings: Custom key bindings
        """
        self._history_file = history_file
        self._completer = completer
        self._key_bindings = key_bindings
        self._session: Optional[PromptSession] = None

    def create_session(self) -> PromptSession:
        """Create and return PromptSession."""
        session_kwargs = {
            'style': PROMPT_STYLE,
            'message': '> ',
        }

        if self._history_file:
            session_kwargs['history'] = FileHistory(self._history_file)

        if self._completer:
            session_kwargs['completer'] = self._completer

        if self._key_bindings:
            session_kwargs['key_bindings'] = self._key_bindings

        self._session = PromptSession(**session_kwargs)
        return self._session

    def prompt(self, message: str = "> ") -> str:
        """Get user input via prompt."""
        if self._session is None:
            self.create_session()

        return self._session.prompt(message)

    def set_prompt_message(self, message: str) -> None:
        """Update prompt message for subsequent prompts."""
        if self._session is not None:
            # PromptSession uses message only at creation,
            # for dynamic prompts we'd need to recreate
            pass

    def get_prompt_with_model(self, model_name: str) -> str:
        """Get prompt message with model name."""
        short = model_name.split("/")[-1].split(":")[0] if ":" in model_name else model_name
        return f"[cyan]{short}[/] > "

    async def prompt_async(self, message: str = "> ") -> str:
        """Get user input via prompt (async version)."""
        if self._session is None:
            self.create_session()

        return await self._session.prompt_async(message)

    def get_session(self) -> Optional[PromptSession]:
        """Get current session."""
        return self._session


def create_default_keybindings() -> KeyBindings:
    """Create default key bindings."""
    bindings = KeyBindings()

    @bindings.add('c-c')
    def interrupt(event):
        """Handle Ctrl+C interrupt."""
        event.app.exit(exception=KeyboardInterrupt)

    @bindings.add('c-d')
    def eof(event):
        """Handle Ctrl+D EOF."""
        event.app.exit(exception=EOFError)

    return bindings


def create_multiline_keybindings() -> KeyBindings:
    """Create key bindings with multiline support (Alt+Enter)."""
    bindings = create_default_keybindings()

    @bindings.add('escape', 'enter')
    def multiline(event):
        """Insert newline on Alt+Enter."""
        event.app.current_buffer.insert_text('\n')

    return bindings


# Global input manager
_input_manager: Optional[InputManager] = None


def get_input_manager(
    history_file: Optional[str] = None,
    completer: Optional[Completer] = None,
) -> InputManager:
    """Get or create global input manager."""
    global _input_manager
    if _input_manager is None:
        _input_manager = InputManager(
            history_file=history_file,
            completer=completer,
        )
    return _input_manager


def init_input(
    history_file: Optional[str] = None,
    completer: Optional[Completer] = None,
    key_bindings: Optional[KeyBindings] = None,
) -> InputManager:
    """Initialize input manager with specific settings."""
    global _input_manager
    _input_manager = InputManager(
        history_file=history_file,
        completer=completer,
        key_bindings=key_bindings,
    )
    return _input_manager