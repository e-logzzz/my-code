"""Чат-цикл my-code с поддержкой tool calling.

Facade — тонкая обёртка над UiHandler, ChatController,
CommandHandler и SessionManager.

Отвечает за:
- Создание под-компонентов и их связывание
- Основной цикл ввода-вывода (run)
- Обратную совместимость: session.messages, session.provider, session.diff_tracker
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from rich.console import Console

from my_code.chat_controller import ChatController
from my_code.command_handler import CommandHandler
from my_code.config import Config, PermissionMode
from my_code.file_diff import DiffTracker
from my_code.llm import (
    BaseLLMProvider,
    LLMMessage,
)
from my_code.permissions import PermissionChecker, PermissionRequest
from my_code.session_manager import SessionManager
from my_code.tools import (
    AstAnalyzeTool,
    BashTool,
    DocsSearchTool,
    EditTool,
    GlobTool,
    GrepTool,
    ReadTool,
    ThinkTool,
    ToolCall,
    ToolRegistry,
    ToolResult,
    WebFetchTool,
    WriteTool,
)
from my_code.ui_handler import UiHandler

console = Console()

# Системный промпт собирается через SystemPromptBuilder (agent/prompts.py)
# с 10-секционной архитектурой (Identity, Environment, Tools, Guidelines,
# Permissions, Output Style, Memory, Prohibitions, Decision Making, Session Context).
# См. src/my_code/agent/prompts.py для деталей.


def create_tool_registry(config: Config | None = None) -> ToolRegistry:
    """Создать и настроить реестр инструментов.

    Args:
        config: Конфигурация (для опций форматирования, diff, permissions, hooks)
    """
    registry = ToolRegistry()
    registry.register(ThinkTool())
    registry.register(ReadTool())
    registry.register(WriteTool())
    registry.register(EditTool())
    registry.register(GlobTool())
    registry.register(GrepTool())
    registry.register(BashTool(config=config))  # передаём конфиг для allowlist
    registry.register(AstAnalyzeTool())
    registry.register(WebFetchTool())
    registry.register(DocsSearchTool())

    # Настраиваем хуки из конфига
    if config and (config.hooks.pre_tool_use or config.hooks.post_tool_use):
        from my_code.tools.base import HookManager

        registry.hook_manager = HookManager(config.hooks)

    return registry


class ChatSession:
    """Сессия чата с историей сообщений и tool calling.

    Facade — делегирует всю работу UiHandler, ChatController,
    CommandHandler и SessionManager.
    """

    def __init__(self, config: Config, initial_prompt: str | None = None):
        self.config = config
        self.initial_prompt = initial_prompt
        self.messages: list[LLMMessage] = []
        self.tool_registry = create_tool_registry(config)

        # Под-компоненты
        self.ui = UiHandler(console, config)
        self.controller = ChatController(config, self.tool_registry, self.ui)

        # DiffTracker создаётся до CommandHandler, передаётся через него
        _tracker = DiffTracker()
        self.command_handler = CommandHandler(
            config,
            _tracker,
            self.ui,
            self.controller,
            self.tool_registry,
        )
        self.session_manager = SessionManager(config)

        # Настраиваем PermissionChecker
        self._setup_permission_checker()

        self._session_id: str | None = None
        self._init_provider()
        self._setup_tool_hooks()

    # ------------------------------------------------------------------ #
    # Провайдер (property для синхронизации с ChatController)
    # ------------------------------------------------------------------ #

    @property
    def provider(self) -> BaseLLMProvider | None:
        """Текущий LLM-провайдер (синхронизирован с ChatController)."""
        return self.controller.provider

    @provider.setter
    def provider(self, value: BaseLLMProvider | None) -> None:
        self.controller.provider = value

    @property
    def diff_tracker(self) -> DiffTracker:
        """DiffTracker текущей сессии (синхронизирован с CommandHandler)."""
        return self.command_handler.diff_tracker

    @diff_tracker.setter
    def diff_tracker(self, value: DiffTracker) -> None:
        self.command_handler.diff_tracker = value

    def _init_provider(self) -> None:
        """Инициализация LLM-провайдера через контроллер."""
        self.controller.init_provider()

    def switch_model(self, model: str) -> None:
        """Переключить модель."""
        self.controller.switch_model(model)

    # ------------------------------------------------------------------ #
    # Хуки ToolRegistry (diff + авто-форматирование)
    # ------------------------------------------------------------------ #

    def _setup_permission_checker(self) -> None:
        """Создать PermissionChecker и привязать к ToolRegistry."""
        checker = PermissionChecker(mode=self.config.permissions.mode)

        # Устанавливаем callback для диалога с пользователем
        def _prompt_user(req: PermissionRequest) -> None:
            """Показать пользователю диалог подтверждения (Claude Code стиль)."""
            from rich.prompt import Prompt

            self.ui.print_permission_prompt(req.tool_name, req.description or "")
            answer = Prompt.ask(
                "  Разрешить?",
                choices=["y", "n", "a"],
                default="n",
            )
            if answer == "y":
                req.approve()
            elif answer == "a":
                # accept-all для текущей сессии
                checker.mode = PermissionMode.ACCEPT_ALL
                req.approve()
                self.ui.console.print(
                    "  [green]✓ Режим переключён на accept-all[/]"
                )
            else:
                req.deny()

        checker.set_prompt_callback(_prompt_user)
        self.tool_registry.permission_checker = checker

    def _sync_mode_from_config(self) -> None:
        """Синхронизировать режим из конфига в permission_checker."""
        if self.tool_registry.permission_checker:
            self.tool_registry.permission_checker.mode = self.config.permissions.mode

    def _setup_tool_hooks(self) -> None:
        """Настроить хуки ToolRegistry для форматирования и diff."""

        def on_before(tool_call: ToolCall) -> None:
            if tool_call.function and tool_call.function.name in ("write", "edit"):
                args = json.loads(tool_call.function.arguments)
                if file_path := args.get("file_path"):
                    self.diff_tracker.snapshot_before(file_path)

        def on_after(tool_call: ToolCall, result: ToolResult) -> None:
            if not tool_call.function:
                return
            tool_name = tool_call.function.name
            if tool_name not in ("write", "edit"):
                return

            try:
                args = json.loads(tool_call.function.arguments)
            except json.JSONDecodeError:
                return

            file_path = args.get("file_path", "")
            if not file_path:
                return

            path = Path(file_path)
            new_content = ""
            if path.exists():
                try:
                    new_content = path.read_text(encoding="utf-8")
                except OSError:
                    return

            self.diff_tracker.record_change(
                file_path,
                new_content,
                tool_name,
            )

            # Авто-форматирование (если включено)
            if (
                self.config.formatting.enabled
                and self.config.formatting.ruff_enabled
                and path.suffix == ".py"
            ):
                from my_code.tools.formatting import ruff_format

                fmt_result = ruff_format(
                    path,
                    extra_args=self.config.formatting.ruff_args,
                )
                if fmt_result.formatted:
                    result.content += "\n🔧 Файл отформатирован через ruff"

        self.tool_registry.on_before_execute = on_before
        self.tool_registry.on_after_execute = on_after

    # ------------------------------------------------------------------ #
    # Backward-compatibility: делегирующие методы (для тестов)
    # ------------------------------------------------------------------ #

    def _check_git_repo(self) -> bool:
        return self.command_handler._check_git_repo()

    def _handle_git_diff(self) -> None:
        self.command_handler._handle_git_diff()

    def _handle_session_diffs(self) -> None:
        self.command_handler._handle_session_diffs()

    def _handle_git_commit(self, message: str) -> None:
        self.command_handler._handle_git_commit(message)

    def _handle_git_pr(self) -> None:
        self.command_handler._handle_git_pr()

    def _handle_history(self, args: str) -> None:
        self.command_handler._handle_history(args, self.messages)

    def _auto_show_diffs(self) -> None:
        self.command_handler.auto_show_diffs()

    def _auto_save_session(self) -> None:
        self._session_id = self.session_manager.auto_save_session(
            messages=self.messages,
            session_id=self._session_id,
            console_print=console.print,
        )

    def _preload_model(self) -> None:
        """Загрузить модель в память сразу после старта.

        Использует OllamaProvider.preload() — POST /api/generate с пустым
        prompt. Ollama загружает модель без генерации токенов.
        """
        if not self.config.llm.preload_model:
            return
        if self.config.llm.provider != "ollama" or not self.provider:
            return
        if not hasattr(self.provider, "preload"):
            return
        try:
            self.ui.start_processing_animation(message="  Loading model")
            self.provider.preload()
            self.ui.stop_processing_animation()
        except Exception as e:
            self.ui.stop_processing_animation()
            console.print(f"  [dim]⚠️ Preload error: {e}[/]")

    def _unload_model(self) -> None:
        """Выгрузить модель из памяти Ollama."""
        if self.config.llm.provider != "ollama" or not self.provider:
            return
        if not hasattr(self.provider, "unload"):
            return
        try:
            if self.provider.unload():
                console.print(f"  [dim]💤 Модель {self.config.llm.model} выгружена[/]")
        except Exception as e:
            console.print(f"  [dim]⚠️ Unload: {e}[/]")

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #

    def _process_user_input(self, user_input: str) -> None:
        """Обработать один пользовательский ввод: добавить в историю, запустить агента."""
        # Системные команды
        if user_input.startswith("/"):
            action = self.command_handler.handle(
                user_input,
                self.messages,
                self._session_id,
            )
            if action == "exit":
                raise SystemExit(0)
            return

        # Добавляем сообщение пользователя
        self.messages.append(
            LLMMessage(role="user", content=user_input),
        )
        self.ui.print_user_message(user_input)
        self.controller.trim_history(self.messages)

        # Запускаем Agent Loop
        self.ui.start_processing_animation()

        if self.config.agent.stream_output:
            response = self.controller.run_streaming(self.messages)
        else:
            response = self.controller.run_agent(self.messages)

        self.ui.stop_processing_animation()

        if response:
            self.messages.append(
                LLMMessage(
                    role="assistant",
                    content=response.content,
                ),
            )
            self.controller.trim_history(self.messages)
            if not self.config.agent.stream_output:
                self.ui.print_response(response)

            # Показываем diff если были изменения
            if self.config.git.auto_summary:
                self._auto_show_diffs()
        else:
            self.ui.print_error(
                "Не удалось получить ответ от модели",
            )

    def run(self) -> None:
        """Запустить основной цикл чата."""
        from my_code.agent.prompts import SystemPromptBuilder

        # Загружаем контекст проекта из MY_CODE.md
        project_context: str | None = None
        if self.config.project.enabled:
            try:
                from my_code.project_context import find_project_context

                context = find_project_context(
                    max_size=self.config.project.max_size,
                )
                if context:
                    block = context.to_system_prompt_block()
                    if block:
                        project_context = block
                        console.print(
                            f"  [dim]📄 Контекст проекта: {context.source_path}[/]"
                        )
            except Exception:
                pass  # Не фатально

        # Собираем system prompt через 10-секционный builder
        builder = SystemPromptBuilder(self.config)
        system_content = builder.build(
            tool_registry=self.tool_registry,
            project_context=project_context,
            permission_mode=self.config.permissions.mode.value,
        )

        # Сначала добавляем system prompt
        self.messages.append(LLMMessage(role="system", content=system_content))

        # Авто-восстановление последней сессии (после system prompt)
        if self.config.project.enabled:
            self._session_id = self.session_manager.auto_restore(
                self.messages,
                self._session_id,
            )
            if self._session_id:
                console.print(f"  [dim]📂 Восстановлена сессия: {self._session_id}[/]")

        self.ui.print_welcome(self.tool_registry.tool_names)

        # Загружаем модель в фоне сразу после приветствия
        self._preload_model()

        # Обработка начального промпта (из CLI --prompt или pipe)
        if self.initial_prompt:
            self._process_user_input(self.initial_prompt)
            if not sys.stdin.isatty():  # pipe mode — выходим после обработки
                return

        try:
            while True:
                try:
                    user_input = self.controller.get_input()
                except (EOFError, KeyboardInterrupt):
                    self.ui.print_system("\n👋 До свидания!")
                    self.ui.stop_processing_animation()
                    break

                if not user_input:
                    continue

                self._process_user_input(user_input)
        finally:
            self.ui.stop_processing_animation()
            self._unload_model()
            # Авто-сохранение сессии при завершении
            self._auto_save_session()
