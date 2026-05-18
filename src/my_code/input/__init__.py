"""Input package for interactive CLI."""

from .prompt import (
    InputManager,
    get_input_manager,
    init_input,
    create_default_keybindings,
    create_multiline_keybindings,
)

from .bindings import (
    create_default_bindings,
    create_multiline_bindings,
    create_mode_switching_bindings,
    create_editor_bindings,
    get_binding_preset,
    Mode,
)

from .completer import (
    CommandCompleter,
    ToolCompleter,
    HybridCompleter,
    create_command_completer,
    create_tool_completer,
    create_hybrid_completer,
)

from .toolbar import (
    Toolbar,
    StatusBar,
    create_toolbar,
    create_status_bar,
)

__all__ = [
    # prompt
    "InputManager",
    "get_input_manager",
    "init_input",
    "create_default_keybindings",
    "create_multiline_keybindings",
    # bindings
    "create_default_bindings",
    "create_multiline_bindings",
    "create_mode_switching_bindings",
    "create_editor_bindings",
    "get_binding_preset",
    "Mode",
    # completer
    "CommandCompleter",
    "ToolCompleter",
    "HybridCompleter",
    "create_command_completer",
    "create_tool_completer",
    "create_hybrid_completer",
    # toolbar
    "Toolbar",
    "StatusBar",
    "create_toolbar",
    "create_status_bar",
]