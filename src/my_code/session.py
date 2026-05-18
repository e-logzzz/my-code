"""
TerminalSession - Новая терминальная сессия в стиле Claude Code.
Является альтернативой ChatSession из chat.py.
Использует новые ui/ и input/ компоненты + LLM провайдер.
"""

# TODO: дублирует chat.py ChatSession — нужно удалить или объединить

from __future__ import annotations

from typing import Optional, Dict, Any

from my_code.config import Config
from my_code.ui import UIConfig, init_ui_handler
from my_code.ui.components import create_components
from my_code.ui.messages import create_message_renderer
from my_code.ui.tools import create_tool_display
from my_code.ui.diff import create_diff_display
from my_code.ui.animation import create_animation
from my_code.input import init_input
from my_code.input.completer import create_hybrid_completer
from my_code.input.bindings import create_multiline_bindings
from my_code.input.toolbar import create_toolbar

from my_code.llm import (
    BaseLLMProvider,
    LLMMessage,
    LLMResponse,
    OllamaProvider,
    OpenAICompatibleProvider,
)


class TerminalSession:
    """
    Терминальная сессия в стиле Claude Code.
    Использует новые Rich-компоненты из пакетов ui/ и input/ + LLM провайдер.
    """

    def __init__(self, config: Config):
        """Initialize terminal session."""
        self.config = config

        # Initialize UI
        ui_config = UIConfig(
            syntax_highlight=config.ui.syntax_highlight,
            show_tokens=config.ui.show_tokens,
            compact_mode=config.ui.compact_mode,
            show_welcome=True,
            show_help_hint=True,
        )
        self.ui_handler = init_ui_handler(ui_config)

        # UI Components
        self.console = self.ui_handler.console
        self.components = create_components(self.console)
        self.messages = create_message_renderer(self.console)
        self.tools = create_tool_display(self.console)
        self.diff = create_diff_display(self.console)
        self.animation = create_animation(self.console)

        # Input
        completer = create_hybrid_completer(
            commands=["help", "clear", "exit", "quit", "status", "tools", "model", "mode"],
            tools=["read", "write", "bash", "grep", "glob"],
        )
        bindings = create_multiline_bindings()

        self.input_manager = init_input(
            completer=completer,
            key_bindings=bindings,
        )

        # Toolbar
        self.toolbar = create_toolbar(
            mode=self.config.permissions.mode.value,
            model=self.config.llm.model,
        )

        # LLM Provider
        self.provider: BaseLLMProvider | None = None

        # Chat history
        self.history: list[LLMMessage] = []

        # State
        self._running = False

    # ==================== Lifecycle ====================

    def start(self) -> None:
        """Start the terminal session."""
        self._running = True

        self.ui_handler.print_welcome(
            version="1.0.0",
            model=self.config.llm.model,
            mode=self.config.permissions.mode.value,
        )

        # Инициализируем провайдер и загружаем модель через нативный API
        # Ollama (keep_alive работает ТОЛЬКО в /api/generate, не в
        # /v1/chat/completions — баг ollama#3645). preload() передаёт
        # те же опции что chat(), поэтому модель НЕ перезагружается
        # при первом запросе.
        self._init_provider()
        self._preload_model()

    def stop(self) -> None:
        """Stop the session."""
        self._running = False
        self._unload_model()

    def is_running(self) -> bool:
        """Check if session is running."""
        return self._running

    # ==================== LLM Provider ====================

    def _init_provider(self) -> None:
        """Initialize LLM provider."""
        llm_config = self.config.llm

        if llm_config.provider == "ollama":
            self.provider = OllamaProvider(
                model=llm_config.model,
                base_url=llm_config.base_url or "http://localhost:11434/v1",
                max_tokens=llm_config.max_tokens,
                temperature=llm_config.temperature,
                num_ctx=llm_config.num_ctx,
                num_gpu=llm_config.num_gpu,
                num_thread=llm_config.num_thread,
                main_gpu=llm_config.main_gpu,
            )
        else:
            api_key = llm_config.api_key
            if not api_key:
                from my_code.config import get_api_key
                api_key = get_api_key(llm_config.provider)

            self.provider = OpenAICompatibleProvider(
                model=llm_config.model,
                api_key=api_key,
                base_url=llm_config.base_url,
                max_tokens=llm_config.max_tokens,
                temperature=llm_config.temperature,
                num_ctx=llm_config.num_ctx,
            )

    def _preload_model(self) -> None:
        """Preload model via Ollama native API для удержания в памяти.

        keep_alive=-1m работает ТОЛЬКО в нативном API (/api/generate),
        в OpenAI-эндпоинте (/v1/chat/completions) он игнорируется
        (баг ollama#3645). preload() также передаёт те же опции
        (num_ctx, num_gpu, num_thread, main_gpu) что и chat(), чтобы
        Ollama не перезагружала модель при первом запросе.
        """
        if not self.config.llm.preload_model:
            return
        if self.config.llm.provider != "ollama" or not self.provider:
            return
        if not hasattr(self.provider, "preload"):
            return
        try:
            self.start_processing("Loading model")
            self.provider.preload()
            self.stop_processing()
        except Exception as e:
            self.stop_processing()
            self.console.print(f"  [yellow]⚠ {e}[/]")
            self.console.print(
                "  [dim]Модель загрузится при первом сообщении (чуть дольше).[/]"
            )

    def _unload_model(self) -> None:
        """Unload Ollama model."""
        if self.config.llm.provider != "ollama" or not self.provider:
            return
        if not hasattr(self.provider, "unload"):
            return
        try:
            if self.provider.unload():
                self.console.print(f"  [dim]💤 Model {self.config.llm.model} unloaded[/]")
        except Exception as e:
            self.console.print(f"  [dim]⚠️ Unload: {e}[/]")

    def _send_message(self, user_message: str) -> LLMResponse | None:
        """Send message to LLM and get response."""
        if not self.provider:
            return None

        # Add user message to history
        self.history.append(LLMMessage(role="user", content=user_message))

        try:
            # Get response from LLM
            response = self.provider.chat(self.history)

            # Add response to history
            if response.content:
                self.history.append(
                    LLMMessage(role="assistant", content=response.content)
                )

            return response
        except Exception as e:
            self.console.print(f"[red]Error: {e}[/]")
            return None

    # ==================== Input/Output ====================

    def prompt(self, message: Optional[str] = None) -> str:
        """Get user input with model-aware prompt."""
        if message is None:
            short = self.config.llm.model.split("/")[-1].split(":")[0] if ":" in self.config.llm.model else self.config.llm.model
            message = f"({short}) > "
        return self.input_manager.prompt(message)

    def print_user(self, message: str) -> None:
        """Print user message."""
        self.messages.user_message(message)

    def print_assistant(self, message: str, tokens: Optional[Dict[str, Any]] = None) -> None:
        """Print assistant message with model name."""
        self.messages.assistant_message(
            message,
            model_name=self.config.llm.model if self.provider else None,
            tokens=tokens if self.config.ui.show_tokens else None,
        )

    def print_response(self, message: str, tokens: Optional[int] = None) -> None:
        """Print full response."""
        self.ui_handler.print_response(message, tokens)

    # ==================== Tools ====================

    def show_tool_call(self, tool_name: str, params: Dict[str, Any]) -> None:
        """Show tool call."""
        self.tools.tool_call(tool_name, params)

    def show_tool_result(self, tool_name: str, result: Any, success: bool = True) -> None:
        """Show tool result."""
        self.tools.tool_result(tool_name, result, success)

    def show_tool_error(self, tool_name: str, error: str) -> None:
        """Show tool error."""
        self.tools.tool_error(tool_name, error)

    # ==================== Diff ====================

    def show_diff(self, diff_content: str, file_path: Optional[str] = None) -> None:
        """Show git diff."""
        self.diff.git_diff(diff_content, file_path)

    # ==================== Animation ====================

    def start_processing(self, message: str = "Processing") -> None:
        """Start processing animation."""
        self.ui_handler.start_processing_animation(message)

    def stop_processing(self) -> None:
        """Stop processing animation."""
        self.ui_handler.stop_processing_animation()

    # ==================== Main Loop ====================

    def run(self) -> None:
        """Run the main chat loop."""
        self.start()

        try:
            while self.is_running():
                user_input = self.prompt()

                if not user_input.strip():
                    continue

                if user_input.startswith("/"):
                    command = user_input[1:].strip()
                    if self._handle_command(command):
                        continue

                self._process_message(user_input)

        except KeyboardInterrupt:
            self.components.info("Interrupted. Type /exit to quit.")
        finally:
            self.stop()

    def _handle_command(self, command: str) -> bool:
        """Handle slash command."""
        cmd = command.strip().lower()

        if cmd == "help":
            self._show_help()
        elif cmd == "clear":
            self.console.clear()
        elif cmd in ("exit", "quit"):
            self._running = False
            return True
        elif cmd == "status":
            self._show_status()
        else:
            return False

        return True

    def _show_help(self) -> None:
        self.console.print()
        self.console.print("  [bold cyan]my-code[/] [dim]commands[/]")
        self.console.print()
        self.console.print("  [cyan]/help[/]    [dim]Show this help[/]")
        self.console.print("  [cyan]/status[/]  [dim]Show session info[/]")
        self.console.print("  [cyan]/clear[/]   [dim]Clear screen[/]")
        self.console.print("  [cyan]/exit[/]    [dim]Exit application[/]")
        self.console.print("  [cyan]/model[/]   [dim]Show current model[/]")
        self.console.print()
        self.console.print("  [dim]Tips: @tool_name for tools, Ctrl+C to interrupt[/]")
        self.console.print()

    def _show_status(self) -> None:
        self.console.print()
        self.console.print("  [bold cyan]my-code[/] [dim]session info[/]")
        self.console.print()
        self.console.print(f"  [dim]Mode:[/dim]     {self.config.permissions.mode.value}")
        self.console.print(f"  [dim]Model:[/dim]    {self.config.llm.model}")
        self.console.print(f"  [dim]Provider:[/dim] {self.config.llm.provider}")
        self.console.print(f"  [dim]Tokens:[/dim]   {'on' if self.config.ui.show_tokens else 'off'}")
        self.console.print(f"  [dim]History:[/dim]  {len(self.history)} messages")
        self.console.print()

    def _process_message(self, message: str) -> None:
        """Process user message via LLM."""
        self.print_user(message)

        self.start_processing("Thinking")
        response = self._send_message(message)
        self.stop_processing()

        if response and response.content:
            self.print_assistant(
                response.content,
                tokens=response.usage if self.config.ui.show_tokens else None,
            )
        elif response:
            self.console.print("[dim](no text response)[/]")
        else:
            self.console.print("[red]Failed to get response from LLM[/]")


# ==================== Factory ====================

def create_terminal_session(config: Config) -> TerminalSession:
    """Create a terminal session."""
    return TerminalSession(config)
