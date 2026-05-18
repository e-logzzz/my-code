"""Chat Controller — управление LLM-провайдером и вводом.

Содержит ChatController для:
- Инициализации провайдера (Ollama / OpenAI-compatible)
- PromptSession с автодополнением команд
- Обрезки истории сообщений
- Запуска AgentLoop (обычного и streaming)

Вынесен из ChatSession при декомпозиции God-класса.
"""

from __future__ import annotations

import sys
import time
from io import StringIO
from pathlib import Path

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.formatted_text import ANSI as ANSIText
from prompt_toolkit.history import FileHistory
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.styles import Style
from rich.console import Console as RichConsole

from my_code.agent import AgentLoop
from my_code.config import Config
from my_code.llm import (
    BaseLLMProvider,
    LLMMessage,
    LLMResponse,
    OpenAICompatibleProvider,
    OllamaProvider,
)
from my_code.tools import ToolRegistry
from my_code.ui_handler import SYSTEM_COMMANDS, UiHandler

# Стиль промпта prompt_toolkit
PROMPT_STYLE = Style.from_dict(
    {
        "prompt": "ansicyan bold",
        # bottom-toolbar: сбрасываем дефолтный reverse (инверсия → белый фон).
        "bottom-toolbar": "noreverse",
    }
)


# ------------------------------------------------------------------ #
# Rich → prompt_toolkit ANSI конвертер
# ------------------------------------------------------------------ #

_RICH_CONSOLE: RichConsole | None = None


def _rich_to_ansi(markup: str) -> str:
    """Преобразовать Rich-разметку в ANSI-escape последовательности.

    Использует color_system='standard' (16 ANSI цветов) — prompt_toolkit
    гарантированно понимает такие последовательности.
    no_wrap=True предотвращает перенос строк при TERM=dumb.
    """
    global _RICH_CONSOLE
    if _RICH_CONSOLE is None:
        _RICH_CONSOLE = RichConsole(
            file=StringIO(),
            force_terminal=True,
            color_system="standard",
            width=200,
        )
    _RICH_CONSOLE.file.truncate(0)
    _RICH_CONSOLE.file.seek(0)
    _RICH_CONSOLE.print(markup, end="", no_wrap=True)
    return _RICH_CONSOLE.file.getvalue()


# ------------------------------------------------------------------ #


class _MyCodeCompleter(Completer):
    """Completer для @инструментов и /команд как в Claude Code."""

    def __init__(self, tool_names: list[str] | None = None):
        self.tool_names = tool_names or []

    def get_completions(self, document, complete_event):
        text = document.text_before_cursor

        # @ для инструментов
        if "@" in text:
            after_at = text.split("@")[-1]
            for name in self.tool_names:
                if name.startswith(after_at):
                    yield Completion(
                        f"@{name}",
                        start_position=-(len(after_at) + 1),
                        display=ANSIText(_rich_to_ansi(f"[dim]@{name}[/dim]")),
                        display_meta=f"Tool: {name}",
                    )

        # / для системных команд
        if text.startswith("/"):
            for cmd in SYSTEM_COMMANDS:
                if cmd.startswith(text):
                    yield Completion(
                        cmd,
                        start_position=-len(text),
                        display=cmd,
                        display_meta="System command",
                    )


class ChatController:
    """Управление LLM-провайдером, вводом и AgentLoop.

    Не содержит Rich-вывод напрямую — делегирует UiHandler.
    """

    # Максимальное количество сообщений в истории (системный промпт не считаем)
    MAX_HISTORY_MESSAGES = 100

    def __init__(
        self,
        config: Config,
        tool_registry: ToolRegistry,
        ui: UiHandler,
    ) -> None:
        self.config = config
        self.tool_registry = tool_registry
        self.ui = ui
        self.provider: BaseLLMProvider | None = None
        self._prompt_session: PromptSession | None = None
        self._tool_names = tool_registry.tool_names
        """Имена инструментов для автодополнения @."""
        self._tool_registry = tool_registry
        """Сохраняем для доступа к permission_checker."""

    # ------------------------------------------------------------------ #
    # Провайдер
    # ------------------------------------------------------------------ #

    def init_provider(self) -> BaseLLMProvider | None:
        """Инициализация LLM-провайдера на основе конфигурации.

        Returns:
            Созданный провайдер или None в случае ошибки.
        """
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

                api_key = get_api_key(llm_config.provider)  # type: ignore

            self.provider = OpenAICompatibleProvider(
                model=llm_config.model,
                api_key=api_key,
                base_url=llm_config.base_url,
                max_tokens=llm_config.max_tokens,
                temperature=llm_config.temperature,
                num_ctx=llm_config.num_ctx,
            )

        return self.provider

    def switch_model(self, model: str) -> None:
        """Переключить модель."""
        self.config.llm.model = model
        self.init_provider()
        self.ui.print_system(f"🔄 Модель переключена на: {model}")

    # ------------------------------------------------------------------ #
    # Ввод пользователя
    # ------------------------------------------------------------------ #

    def _get_bottom_toolbar(self) -> str:
        """Строка состояния внизу — простая строка без стилизации.

        Возвращает обычную строку (не FormattedText, не ANSI), чтобы
        prompt_toolkit не применял reverse и не ломал отображение.
        """
        mode = "auto"
        if hasattr(self, "_tool_registry") and self._tool_registry:
            pc = self._tool_registry.permission_checker
            if pc:
                mode = pc.mode.value

        model_short = (
            self.config.llm.model.split(":")[0]
            if ":" in self.config.llm.model
            else self.config.llm.model
        )

        return (
            f" {mode}  {model_short}  ·  @tools  ·  /help  ·  "
            f"Shift+Tab mode  ·  Alt+Enter new line"
        )

    def _get_prompt_session(self) -> PromptSession:
        """Создать (или вернуть существующую) PromptSession с автодополнением."""
        if self._prompt_session is not None:
            return self._prompt_session

        history_dir = Path.home() / ".cache" / "my-code"
        history_dir.mkdir(parents=True, exist_ok=True)
        history_file = history_dir / "history"

        completer = _MyCodeCompleter(
            tool_names=getattr(self, "_tool_names", None) or []
        )

        self._prompt_session = PromptSession(
            completer=completer,
            complete_while_typing=True,
            complete_style="multi_column",
            history=FileHistory(str(history_file)),
            style=PROMPT_STYLE,
            enable_history_search=True,
            # Enter = отправить, Alt+Enter = новая строка (через key bindings)
            bottom_toolbar=self._get_bottom_toolbar,
        )
        return self._prompt_session

    def get_input(self) -> str:
        """Получить ввод пользователя с автодополнением команд.
        
        В pipe-режиме (non-TTY) читает весь stdin целиком.
        В интерактивном режиме использует PromptSession с автодополнением.

        Returns:
            Введённая строка (stripped).

        Raises:
            EOFError: при Ctrl+D или пустом pipe.
            KeyboardInterrupt: при Ctrl+C.
        """
        # Pipe mode: non-TTY stdin — читаем всё разом
        if not sys.stdin.isatty():
            user_input = sys.stdin.read()
            if user_input.strip():
                return user_input.strip()
            raise EOFError()

        self.ui.console.print()
        session = self._get_prompt_session()

        # Key bindings как в Claude Code
        kb = KeyBindings()

        @kb.add("s-tab")
        def _(event):
            """Shift+Tab: циклически переключить режим auto → manual → plan → accept-all → auto."""
            from my_code.permissions import PermissionMode

            registry = getattr(self, "_tool_registry", None)
            if registry and registry.permission_checker:
                current = registry.permission_checker.mode
                cycle = {
                    PermissionMode.AUTO: PermissionMode.MANUAL,
                    PermissionMode.MANUAL: PermissionMode.PLAN,
                    PermissionMode.PLAN: PermissionMode.ACCEPT_ALL,
                    PermissionMode.ACCEPT_ALL: PermissionMode.AUTO,
                }
                registry.permission_checker.mode = cycle.get(current, PermissionMode.AUTO)
                event.app.invalidate()

        # Multiline: Enter = отправить, Alt+Enter = новая строка
        # (обратное поведение относительно multiline=True по умолчанию)

        @kb.add("enter")
        def _(event):
            """Enter отправляет сообщение."""
            event.current_buffer.validate_and_handle()

        @kb.add("escape", "enter")
        def _(event):
            """Alt+Enter (Meta+Enter) — новая строка."""
            event.current_buffer.insert_text("\n")

        try:
            user_input = session.prompt(
                [("class:prompt", "▌ ")],
                key_bindings=kb,
            )
        except KeyboardInterrupt:
            self.ui.console.print()
            raise

        self.ui.console.print()
        return user_input.strip()

    # ------------------------------------------------------------------ #
    # Обрезка истории
    # ------------------------------------------------------------------ #

    def trim_history(self, messages: list[LLMMessage]) -> None:
        """Обрезать историю до лимита, сохраняя system prompt."""
        if len(messages) <= self.MAX_HISTORY_MESSAGES:
            return

        system_msg = None
        if messages and messages[0].role == "system":
            system_msg = messages[0]

        if system_msg:
            messages[:] = [system_msg] + messages[-(self.MAX_HISTORY_MESSAGES - 1) :]
        else:
            messages[:] = messages[-self.MAX_HISTORY_MESSAGES :]

    # ------------------------------------------------------------------ #
    # Запуск AgentLoop
    # ------------------------------------------------------------------ #

    def run_agent(
        self,
        messages: list[LLMMessage],
    ) -> LLMResponse | None:
        """Запустить AgentLoop.run (без стриминга).

        Args:
            messages: История сообщений.

        Returns:
            Ответ LLM или None.
        """
        agent_loop = AgentLoop(
            provider=self.provider,
            tool_registry=self.tool_registry,
            on_tool_call=self.ui.on_tool_call,
            on_tool_result=self.ui.on_tool_result,
            auto_test=self.config.agent.auto_test,
            auto_test_command=self.config.agent.auto_test_command,
            auto_build=self.config.build.enabled and bool(self.config.build.command),
            auto_build_command=self.config.build.command,
            auto_build_timeout=self.config.build.timeout,
            context_limit=self.config.llm.num_ctx,
            enable_compaction=True,
        )
        response = agent_loop.run(messages)
        # В pipe-режиме показываем завершение
        if response and response.content and not sys.stdout.isatty():
            self.ui.console.print(f"  [dim]✅ Готово[/]")
        return response

    def run_streaming(
        self,
        messages: list[LLMMessage],
    ) -> LLMResponse | None:
        """Запустить AgentLoop с потоковым выводом (Rich Live).

        Args:
            messages: История сообщений.

        Returns:
            Финальный LLMResponse.
        """
        agent_loop = AgentLoop(
            provider=self.provider,
            tool_registry=self.tool_registry,
            on_tool_call=self.ui.on_tool_call,
            on_tool_result=self.ui.on_tool_result,
            auto_test=self.config.agent.auto_test,
            auto_test_command=self.config.agent.auto_test_command,
            auto_build=self.config.build.enabled and bool(self.config.build.command),
            auto_build_command=self.config.build.command,
            auto_build_timeout=self.config.build.timeout,
            context_limit=self.config.llm.num_ctx,
            enable_compaction=True,
        )

        collected_content = ""
        response: LLMResponse | None = None
        token_count = 0
        start_time = time.time()

        self.ui.console.print()
        self.ui.console.print("[dim]⏵ Streaming...[/dim]")

        for event_type, data in agent_loop.run_stream(messages):
            if event_type == "token":
                collected_content += data
                token_count += 1
            elif event_type == "tool_call":
                self.ui.on_tool_call(data)
            elif event_type == "tool_result":
                self.ui.on_tool_result(data)
            elif event_type == "done":
                response = data
                if response and response.content:
                    # Останавливаем анимацию перед выводом ответа
                    self.ui.stop_processing_animation()
                    elapsed = time.time() - start_time
                    self.ui.console.print()  # отступ перед ответом
                    self.ui.print_assistant_message(response.content)
                    # Статус-строка
                    tps = int(token_count / elapsed) if elapsed > 0 else 0
                    self.ui.console.print()
                    self.ui.console.print(
                        "[dim]━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━[/]"
                    )
                    self.ui.console.print(
                        f"[dim]  ⚡ {token_count} токенов  ·  "
                        f"⏱ {elapsed:.1f}с  ·  "
                        f"📊 {tps} ток/с[/]"
                    )
                break

        self.ui.console.print()

        if response and not response.content and collected_content:
            response.content = collected_content

        return response
