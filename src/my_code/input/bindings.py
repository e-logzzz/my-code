"""
Key Bindings - Custom keyboard shortcuts for CLI input.
Includes multiline, mode switching, and custom bindings.
"""

from typing import Callable, Optional
from prompt_toolkit.key_binding import KeyBindings, KeyPressEvent


# ==================== Default Bindings ====================

def create_default_bindings() -> KeyBindings:
    """Create default key bindings."""
    bindings = KeyBindings()

    @bindings.add("c-c")
    def interrupt(event):
        """Handle Ctrl+C interrupt."""
        event.app.exit(exception=KeyboardInterrupt)

    @bindings.add("c-d")
    def eof(event):
        """Handle Ctrl+D EOF."""
        event.app.exit(exception=EOFError)

    @bindings.add("c-l")
    def clear_screen(event):
        """Handle Ctrl+L - clear screen."""
        event.app.renderer.clear()

    return bindings


# ==================== Multiline Bindings ====================

def create_multiline_bindings() -> KeyBindings:
    """Create key bindings with multiline support."""
    bindings = create_default_bindings()

    @bindings.add("escape", "enter")
    def multiline(event):
        """Insert newline on Alt+Enter."""
        event.app.current_buffer.insert_text("\n")

    @bindings.add("c-j")
    def submit(event):
        """Submit on Ctrl+Enter (alternative to Enter)."""
        event.app.current_buffer.validate_and_handle()

    return bindings


# ==================== Mode Switching ====================

class Mode:
    """Represents input mode."""
    DEFAULT = "default"
    AGENT = "agent"
    EDIT = "edit"


def create_mode_switching_bindings(
    on_mode_change: Optional[Callable[[str], None]] = None,
) -> KeyBindings:
    """Create bindings with mode switching (Shift+Tab)."""
    bindings = create_multiline_bindings()

    current_mode = [Mode.DEFAULT]

    @bindings.add("s-tab")
    def cycle_mode(event):
        """Cycle through modes on Shift+Tab."""
        modes = [Mode.DEFAULT, Mode.AGENT, Mode.EDIT]
        current_idx = modes.index(current_mode[0])
        next_idx = (current_idx + 1) % len(modes)
        current_mode[0] = modes[next_idx]

        if on_mode_change:
            on_mode_change(current_mode[0])

        event.app.invalidate()

    return bindings


# ==================== Custom Bindings ====================

def create_custom_bindings(
    bindings_config: dict,
) -> KeyBindings:
    """Create custom bindings from config."""
    bindings = create_default_bindings()

    for key_seq, handler in bindings_config.items():
        @bindings.add(key_seq)
        def custom_handler(event, handler=handler):
            handler(event)

    return bindings


# ==================== Editor Bindings ====================

def create_editor_bindings() -> KeyBindings:
    """Create key bindings for editor-like experience."""
    bindings = create_multiline_bindings()

    @bindings.add("c-a")
    def beginning_of_line(event):
        """Move to beginning of line."""
        buffer = event.app.current_buffer
        buffer.cursor_position = buffer.line_start

    @bindings.add("c-e")
    def end_of_line(event):
        """Move to end of line."""
        buffer = event.app.current_buffer
        buffer.cursor_position = buffer.line_end

    @bindings.add("c-w")
    def delete_word(event):
        """Delete previous word."""
        buffer = event.app.current_buffer
        text = buffer.text_before_cursor
        i = len(text) - 1
        while i >= 0 and text[i] == " ":
            i -= 1
        word_end = i + 1
        while i >= 0 and text[i] != " ":
            i -= 1
        word_start = i + 1
        delete_count = word_end - word_start
        if delete_count > 0:
            buffer.delete_before_cursor(delete_count)

    @bindings.add("c-k")
    def kill_line(event):
        """Kill from cursor to end of line."""
        buffer = event.app.current_buffer
        text = buffer.text
        cursor = buffer.cursor_position
        end = cursor
        while end < len(text) and text[end] != "\n":
            end += 1
        delete_count = end - cursor
        if delete_count > 0:
            buffer.delete(delete_count)

    return bindings


# ==================== Binding Helpers ====================

def add_binding(
    bindings: KeyBindings,
    key_sequence: str,
    handler: Callable[[KeyPressEvent], None],
) -> None:
    """Add custom binding to existing KeyBindings."""
    @bindings.add(key_sequence)
    def wrapper(event):
        handler(event)


# ==================== Presets ====================

PRESETS = {
    "default": create_default_bindings,
    "multiline": create_multiline_bindings,
    "editor": create_editor_bindings,
    "mode_switch": lambda: create_mode_switching_bindings(),
}


def get_binding_preset(name: str) -> KeyBindings:
    """Get predefined binding preset."""
    factory = PRESETS.get(name, create_default_bindings)
    return factory()