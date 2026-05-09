"""Чат-цикл my-code с поддержкой tool calling.

Отвечает за:
- Цикл ввода-вывода с пользователем
- Управление историей сообщений
- Форматирование ответов (Markdown, подсветка кода)
- Обработку системных команд (/exit, /help, /clear, /model)
- Запуск AgentLoop для tool calling
- Автодополнение команд (подсказки при вводе /)
- Проектный контекст (MY_CODE.md)
- Git-интеграцию (/diff, /commit, /pr)
- Историю сессий (/history)
- Отслеживание diff изменений (/diffs)
- AST-анализ кода
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.history import FileHistory
from prompt_toolkit.styles import Style
from rich.columns import Columns
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.rule import Rule
from rich.syntax import Syntax
from rich.table import Table

from my_code.agent import AgentLoop
from my_code.config import Config
from my_code.file_diff import DiffTracker
from my_code.llm import (
    BaseLLMProvider,
    LLMMessage,
    LLMResponse,
    OpenAICompatibleProvider,
    OllamaProvider,
)
from my_code.tools import (
    AstAnalyzeTool,
    BashTool,
    EditTool,
    GlobTool,
    GrepTool,
    ReadTool,
    ThinkTool,
    ToolCall,
    ToolRegistry,
    ToolResult,
    WriteTool,
)

console = Console()

# Список всех системных команд для автодополнения (в алфавитном порядке)
SYSTEM_COMMANDS = [
    "/clear",
    "/cls",
    "/commit",
    "/diff",
    "/diffs",
    "/exit",
    "/h",
    "/help",
    "/history",
    "/info",
    "/model",
    "/pr",
    "/provider",
    "/q",
    "/quit",
    "/save",
    "/tokens",
    "/tools",
]

# Стиль промпта prompt_toolkit (минималистичный, совпадает с Rich)
PROMPT_STYLE = Style.from_dict({
    "prompt": "ansicyan bold",
    "prompt-label": "ansigreen bold",
})

# Системный промпт по умолчанию
SYSTEM_PROMPT = """Ты — my-code, локальный AI-ассистент для программирования.
Ты помогаешь пользователю писать, анализировать и рефакторить код.

Правила работы:
1. Отвечай полезно, точно и по делу. Используй Markdown для форматирования.
2. Для работы с файлами используй инструменты (read, write, edit, glob, grep).
3. Для выполнения команд используй bash.
4. Если задача сложная — сначала подумай (think), затем действуй.
5. Все пути к файлам указывай относительно рабочей директории.
6. После каждого изменения файла проверяй результат."""


def create_tool_registry(config: Config | None = None) -> ToolRegistry:
    """Создать и настроить реестр инструментов.

    Args:
        config: Конфигурация (для опций форматирования и diff)
    """
    registry = ToolRegistry()
    registry.register(ThinkTool())
    registry.register(ReadTool())
    registry.register(WriteTool())
    registry.register(EditTool())
    registry.register(GlobTool())
    registry.register(GrepTool())
    registry.register(BashTool())
    registry.register(AstAnalyzeTool())
    return registry


class ChatSession:
    """Сессия чата с историей сообщений и tool calling."""

    # Максимальное количество сообщений в истории (системный промпт не считаем)
    MAX_HISTORY_MESSAGES = 100

    def __init__(self, config: Config):
        self.config = config
        self.messages: list[LLMMessage] = []
        self.provider: BaseLLMProvider | None = None
        self.tool_registry = create_tool_registry(config)
        self._prompt_session: PromptSession | None = None
        self._session_id: str | None = None
        self.diff_tracker = DiffTracker()
        self._init_provider()

        # Настройка хуков ToolRegistry для форматирования и diff
        self._setup_tool_hooks()

    def _setup_tool_hooks(self) -> None:
        """Настроить хуки ToolRegistry для форматирования и diff."""

        # Хук перед выполнением: снепшот для diff (write/edit)
        def on_before(tool_call: ToolCall) -> None:
            if tool_call.function and tool_call.function.name in ("write", "edit"):
                args = json.loads(tool_call.function.arguments)
                if file_path := args.get("file_path"):
                    self.diff_tracker.snapshot_before(file_path)

        # Хук после выполнения: авто-форматирование и запись diff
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

            # Читаем новое содержимое для diff
            path = Path(file_path)
            new_content = ""
            if path.exists():
                try:
                    new_content = path.read_text(encoding="utf-8")
                except OSError:
                    return

            # Записываем diff
            diff_record = self.diff_tracker.record_change(
                file_path, new_content, tool_name,
            )

            # Авто-форматирование (если включено)
            if (self.config.formatting.enabled
                and self.config.formatting.ruff_enabled
                and path.suffix == ".py"):
                from my_code.tools.formatting import ruff_format

                fmt_result = ruff_format(
                    path,
                    extra_args=self.config.formatting.ruff_args,
                )
                if fmt_result.formatted:
                    result.content += f"\n🔧 Файл отформатирован через ruff"

        self.tool_registry.on_before_execute = on_before
        self.tool_registry.on_after_execute = on_after

    def _get_prompt_session(self) -> PromptSession:
        """Создать (или вернуть существующую) PromptSession с автодополнением.

        Автодополнение срабатывает при вводе / — показывает список команд.
        История команд сохраняется между сессиями.
        """
        if self._prompt_session is not None:
            return self._prompt_session

        # Директория для истории
        history_dir = Path.home() / ".cache" / "my-code"
        history_dir.mkdir(parents=True, exist_ok=True)
        history_file = history_dir / "history"

        # Кастомный completer для команд.
        # При вводе / сразу показывает все доступные команды.
        # При дальнейшем наборе фильтрует по префиксу.
        class _CommandCompleter(Completer):
            """Completer для команд my-code.

            Показывает все команды при вводе /, фильтрует по мере набора.
            """

            def get_completions(self, document, complete_event):
                text = document.text_before_cursor
                # Показываем подсказки только когда ввод начинается с /
                if not text.startswith("/"):
                    return
                for cmd in SYSTEM_COMMANDS:
                    if cmd.startswith(text):
                        yield Completion(
                            cmd,
                            start_position=-len(text),
                            display=cmd,
                        )

        completer = _CommandCompleter()

        self._prompt_session = PromptSession(
            completer=completer,
            complete_while_typing=True,
            complete_style="multi_column",
            history=FileHistory(str(history_file)),
            style=PROMPT_STYLE,
            enable_history_search=True,
        )
        return self._prompt_session

    def _init_provider(self) -> None:
        """Инициализация LLM-провайдера на основе конфигурации."""
        llm_config = self.config.llm

        if llm_config.provider == "ollama":
            self.provider = OllamaProvider(
                model=llm_config.model,
                base_url=llm_config.base_url or "http://localhost:11434/v1",
                max_tokens=llm_config.max_tokens,
                temperature=llm_config.temperature,
            )
        else:
            # OpenAI, OpenRouter или любой OpenAI-совместимый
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
            )

    def switch_model(self, model: str) -> None:
        """Переключить модель."""
        self.config.llm.model = model
        self._init_provider()
        self._print_system(f"🔄 Модель переключена на: {model}")

    def run(self) -> None:
        """Запустить основной цикл чата."""
        # Загружаем контекст проекта из MY_CODE.md
        system_content = SYSTEM_PROMPT
        if self.config.project.enabled:
            try:
                from my_code.project_context import find_project_context

                context = find_project_context(max_size=self.config.project.max_size)
                if context:
                    block = context.to_system_prompt_block()
                    if block:
                        system_content += "\n" + block
                        console.print(
                            f"  [dim]📄 Контекст проекта: {context.source_path}[/]"
                        )
            except Exception:
                pass  # Не фатально

        self._print_welcome()
        self.messages.append(LLMMessage(role="system", content=system_content))

        try:
            while True:
                try:
                    user_input = self._get_input()
                except (EOFError, KeyboardInterrupt):
                    self._print_system("\n👋 До свидания!")
                    break

                if not user_input:
                    continue

                # Обработка системных команд
                if user_input.startswith("/"):
                    self._handle_command(user_input)
                    continue

                # Добавляем сообщение пользователя в историю
                self.messages.append(LLMMessage(role="user", content=user_input))
                self._trim_history()

                # Запускаем Agent Loop с tool calling
                self._print_thinking()

                agent_loop = AgentLoop(
                    provider=self.provider,
                    tool_registry=self.tool_registry,
                    on_tool_call=self._on_tool_call,
                    on_tool_result=self._on_tool_result,
                )

                response = agent_loop.run(self.messages)

                if response:
                    self.messages.append(LLMMessage(role="assistant", content=response.content))
                    self._trim_history()
                    self._print_response(response)

                    # Показываем diff если были изменения
                    if self.config.git.auto_summary:
                        self._auto_show_diffs()
                else:
                    self._print_error("Не удалось получить ответ от модели")
        finally:
            # Авто-сохранение сессии при завершении
            self._auto_save_session()

    @staticmethod
    def _parse_tool_args(tool_call: ToolCall) -> dict[str, Any]:
        """Парсит arguments из JSON строки в dict для отображения."""
        if not tool_call.function:
            return {}
        try:
            args = json.loads(tool_call.function.arguments)
            return args if isinstance(args, dict) else {}
        except (json.JSONDecodeError, TypeError):
            return {}

    def _trim_history(self) -> None:
        """Обрезать историю до лимита, сохраняя system prompt."""
        if len(self.messages) <= self.MAX_HISTORY_MESSAGES:
            return

        # Сохраняем system prompt (первое сообщение)
        system_msg = None
        if self.messages and self.messages[0].role == "system":
            system_msg = self.messages[0]

        # Удаляем самые старые сообщения, оставляя MAX_HISTORY_MESSAGES
        # Если есть system prompt, его не удаляем
        if system_msg:
            # Оставляем system + последние MAX_HISTORY_MESSAGES-1 сообщений
            self.messages = [system_msg] + self.messages[-(self.MAX_HISTORY_MESSAGES - 1):]
        else:
            self.messages = self.messages[-self.MAX_HISTORY_MESSAGES:]

    def _on_tool_call(self, tool_call: ToolCall) -> None:
        """Коллбэк при вызове инструмента."""
        if tool_call.function:
            args = self._parse_tool_args(tool_call)
            # Кратко показываем, что вызвано
            name = tool_call.function.name
            desc = ""
            if name == "bash" and "command" in args:
                cmd = args["command"][:60]
                desc = f" `{cmd}{'...' if len(args['command']) > 60 else ''}`"
            elif name == "read":
                desc = f" `{args.get('file_path', '')}`"
            elif name == "write":
                desc = f" `{args.get('file_path', '')}`"
            elif name == "edit":
                desc = f" `{args.get('file_path', '')}`"
            elif name == "glob":
                desc = f" `{args.get('pattern', '')}`"
            elif name == "grep":
                desc = f" `{args.get('pattern', '')}`"
            elif name == "think":
                return  # Не показываем think

            console.print(f"  [dim]🔧 {name}{desc}[/]")

    def _on_tool_result(self, result: ToolResult) -> None:
        """Коллбэк при получении результата инструмента."""
        if result.is_error:
            console.print(f"  [dim]  └─ [/][red]❌ {result.content[:80]}[/]")
        else:
            # Показываем только размер/статус
            status = result.content.split("\n")[0][:80]
            console.print(f"  [dim]  └─ {status}[/]")

    def _get_input(self) -> str:
        """Получить ввод пользователя с автодополнением команд.

        При вводе / появляется выпадающий список доступных команд.
        Фильтрация по мере набора, выбор стрелочками, Enter для подтверждения.
        История команд сохраняется между сессиями (~/.cache/my-code/history).
        """
        console.print()
        session = self._get_prompt_session()
        try:
            user_input = session.prompt(
                [
                    ("class:prompt", "╭─ "),
                    ("class:prompt-label", "my-code"),
                    ("class:prompt", " > "),
                ]
            )
        except KeyboardInterrupt:
            # Ctrl+C — возвращаем пустую строку, цикл обработает
            console.print("╰─")
            raise

        console.print("╰─")
        return user_input.strip()

    def _handle_command(self, command: str) -> None:
        """Обработать системную команду."""
        cmd = command.lower().strip()
        args = cmd.split(maxsplit=1)

        # Голый / без команды — показываем список доступных команд
        if cmd in ("/", "/?"):
            self._print_commands_hint()
            return

        if cmd in ("/exit", "/quit", "/q"):
            self._print_system("👋 До свидания!")
            raise SystemExit(0)

        elif cmd in ("/help", "/h"):
            self._print_help()

        elif cmd in ("/clear", "/cls"):
            self.messages = [self.messages[0]] if self.messages else []
            console.clear()
            self._print_system("🧹 История очищена")

        elif args[0] == "/model":
            if len(args) > 1:
                self.switch_model(args[1])
            else:
                current = self.config.llm.model
                self._print_system(f"Текущая модель: {current}")

        elif args[0] == "/provider":
            if len(args) > 1:
                new_provider = args[1]
                self.config.llm.provider = new_provider  # type: ignore
                self._init_provider()
                self._print_system(f"🔄 Провайдер переключён на: {new_provider}")
            else:
                self._print_system(f"Текущий провайдер: {self.config.llm.provider}")

        elif cmd == "/info":
            self._print_session_info()

        elif cmd == "/tokens":
            self.config.ui.show_tokens = not self.config.ui.show_tokens
            status = "включён" if self.config.ui.show_tokens else "выключен"
            self._print_system(f"📊 Показ токенов {status}")

        elif args[0] == "/tools":
            self._print_tools()

        elif args[0] == "/save":
            self._save_history()

        # === НОВЫЕ КОМАНДЫ ===

        # Git diff
        elif cmd == "/diff":
            self._handle_git_diff()

        # Session diffs (изменения файлов в этой сессии)
        elif cmd == "/diffs":
            self._handle_session_diffs()

        # Git commit
        elif args[0] == "/commit":
            if len(args) > 1:
                self._handle_git_commit(args[1])
            else:
                self._print_error("Укажи сообщение: /commit <message>")

        # Git PR
        elif cmd == "/pr":
            self._handle_git_pr()

        # History
        elif args[0] == "/history":
            self._handle_history(args[1] if len(args) > 1 else "")

        else:
            self._print_system(f"❌ Неизвестная команда: {command}\n  Введите /help для списка команд")

    def _print_welcome(self) -> None:
        """Вывести приветственное сообщение."""
        terminal_width = shutil.get_terminal_size().columns
        tools_count = len(self.tool_registry.tool_names)

        # Список команд для хинта
        commands_hint = "  ".join(SYSTEM_COMMANDS)

        console.print()
        console.print(
            Panel.fit(
                "[bold cyan]🤖 my-code[/] — [italic]local AI coding assistant[/]\n"
                f"[dim]Модель:[/] [green]{self.config.llm.model}[/]  "
                f"[dim]Провайдер:[/] [green]{self.config.llm.provider}[/]\n"
                f"[dim]Инструменты:[/] [green]{tools_count}[/] доступно  "
                f"[dim]Tool calling:[/] [green]✅[/]\n"
                f"[dim]Команды:[/] [cyan]{commands_hint}[/]\n"
                "[dim]Введите [/dim][bold]/[/bold][dim] для подсказки или [/dim][bold]/help[/bold][dim] для справки[/dim]",
                border_style="cyan",
                width=min(terminal_width, 80),
            )
        )
        console.print()

    def _print_help(self) -> None:
        """Вывести справку."""
        table = Table(title="📋 Системные команды", show_header=True, header_style="bold cyan")
        table.add_column("Команда", style="green")
        table.add_column("Описание", style="white")

        table.add_row("/exit, /quit, /q", "Выйти из чата")
        table.add_row("/help, /h", "Показать эту справку")
        table.add_row("/clear, /cls", "Очистить историю чата")
        table.add_row("/model <name>", "Переключить модель (например, /model gpt-4o)")
        table.add_row("/provider <name>", "Переключить провайдера (ollama, openai, openrouter)")
        table.add_row("/tools", "Показать доступные инструменты")
        table.add_row("/info", "Информация о сессии")
        table.add_row("/tokens", "Вкл/выкл показ токенов")
        table.add_row("/save", "Сохранить историю в файл")

        console.print(table)
        console.print()

    def _print_commands_hint(self) -> None:
        """Вывести краткий список команд (при вводе / без команды)."""
        from rich.columns import Columns

        console.print()
        console.print("[bold cyan]📋 Доступные команды:[/]")
        console.print(Columns(SYSTEM_COMMANDS, equal=True, column_first=True))
        console.print("[dim]Введите /help для подробной справки[/]")
        console.print()

    def _print_tools(self) -> None:
        """Вывести список доступных инструментов."""
        table = Table(title="🔧 Доступные инструменты", show_header=True, header_style="bold green")
        table.add_column("Инструмент", style="cyan")
        table.add_column("Описание", style="white", no_wrap=False)

        for name in self.tool_registry.tool_names:
            tool = self.tool_registry.get(name)
            if tool:
                table.add_row(f"/{name}", tool.description[:100])

        console.print(table)
        console.print()

    def _print_thinking(self) -> None:
        """Показать индикатор 'думает'."""
        console.print("[dim]⏳ Думаю...[/dim]")

    def _print_response(self, response: LLMResponse) -> None:
        """Вывести ответ ассистента."""
        content = response.content

        # Статусная строка
        status_parts = []
        if response.model:
            status_parts.append(f"[dim]{response.model}[/]")
        if self.config.ui.show_tokens and response.usage:
            tokens = response.usage.get("total_tokens", 0)
            status_parts.append(f"[dim]⚡ {tokens} токенов[/]")

        # Выводим контент
        if content:
            if self.config.ui.syntax_highlight:
                try:
                    console.print(Markdown(content, code_theme="monokai"))
                except Exception:
                    console.print(content)
            else:
                console.print(content)

        # Статусная строка
        if status_parts:
            console.print(" | ".join(status_parts))

    def _print_system(self, message: str) -> None:
        """Вывести системное сообщение."""
        console.print(f"\n[bold yellow]ℹ️  {message}[/]\n")

    def _print_error(self, message: str) -> None:
        """Вывести сообщение об ошибке."""
        console.print(f"\n[bold red]❌ {message}[/]\n")

    def _print_session_info(self) -> None:
        """Вывести информацию о сессии."""
        llm_config = self.config.llm
        msg_count = len(self.messages)

        table = Table(title="📊 Информация о сессии", show_header=False, border_style="cyan")
        table.add_column("Параметр", style="bold green")
        table.add_column("Значение", style="white")

        table.add_row("Провайдер", llm_config.provider)
        table.add_row("Модель", llm_config.model)
        table.add_row("Инструменты", f"{len(self.tool_registry.tool_names)} доступно")
        table.add_row("Сообщений в истории", str(msg_count))
        table.add_row("Max tokens", str(llm_config.max_tokens))
        table.add_row("Temperature", str(llm_config.temperature))

        if llm_config.base_url:
            table.add_row("Base URL", llm_config.base_url)

        console.print(table)
        console.print()

    def _save_history(self) -> None:
        """Сохранить историю чата в файл."""
        from pathlib import Path

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"chat_history_{timestamp}.json"
        filepath = Path.cwd() / filename

        history_data = []
        for msg in self.messages:
            entry = {
                "role": msg.role,
                "content": msg.content,
                "timestamp": timestamp,
            }
            if msg.tool_calls:
                entry["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": tc.type,
                        "function": {
                            "name": tc.function.name if tc.function else "",
                            "arguments": tc.function.arguments if tc.function else "{}",
                        },
                    }
                    for tc in msg.tool_calls
                ]
            if msg.tool_call_id:
                entry["tool_call_id"] = msg.tool_call_id
            history_data.append(entry)

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(history_data, f, ensure_ascii=False, indent=2)

        self._print_system(f"💾 История сохранена в {filename}")

    # ========================================================================
    # Git-хендлеры
    # ========================================================================

    def _handle_git_diff(self) -> None:
        """Показать git diff (staged + unstaged)."""
        if not self._check_git_repo():
            return

        from my_code.git_commands import get_diff

        diff_result = get_diff()
        if not diff_result.has_changes:
            self._print_system("Нет изменений для показа")
            return

        # Staged diff
        if diff_result.staged:
            console.print(Panel(
                Syntax(diff_result.staged, "diff", theme="monokai"),
                title="💎 Staged changes",
                border_style="green",
            ))

        # Unstaged diff
        if diff_result.unstaged:
            console.print(Panel(
                Syntax(diff_result.unstaged, "diff", theme="monokai"),
                title="📝 Unstaged changes",
                border_style="yellow",
            ))

    def _handle_session_diffs(self) -> None:
        """Показать изменения файлов за текущую сессию."""
        diffs = self.diff_tracker.get_session_diffs()
        if not diffs:
            self._print_system("Нет изменений файлов в этой сессии")
            return

        for diff in diffs:
            panel_text = self.diff_tracker.format_diff_panel(diff)
            console.print(Panel(
                Syntax(diff.diff_text, "diff", theme="monokai")
                if diff.diff_text else panel_text,
                title=f"📝 {diff.file_path} ({diff.tool_name})",
                border_style="cyan",
            ))

        console.print(f"\n[dim]Всего изменений: {len(diffs)}[/]\n")

    def _handle_git_commit(self, message: str) -> None:
        """Сделать git commit с указанным сообщением.

        Args:
            message: Сообщение коммита
        """
        if not self._check_git_repo():
            return

        from my_code.git_commands import create_commit

        console.print(f"[dim]⏳ Коммит: {message}[/]")
        result = create_commit(message)

        if result.success:
            self._print_system(
                f"✅ Коммит создан: {result.commit_hash or '?'}\n"
                f"   {result.message}"
            )
        else:
            self._print_error(f"Ошибка коммита: {result.error or 'неизвестная ошибка'}")

    def _handle_git_pr(self) -> None:
        """Создать Pull Request через gh CLI."""
        if not self._check_git_repo():
            return

        from my_code.git_commands import create_pr

        console.print("[dim]⏳ Создание PR...[/]")
        result = create_pr()

        if result.success and result.url:
            self._print_system(f"✅ Pull Request создан: {result.url}")
        else:
            self._print_error(f"Ошибка создания PR: {result.error or 'неизвестная ошибка'}")

    def _handle_history(self, args: str) -> None:
        """Обработать команду /history.

        Форматы:
            /history          — список последних сессий
            /history list     — список последних сессий
            /history search <query> — поиск по сессиям
            /history load <id> — загрузить сессию
            /history delete <id> — удалить сессию

        Args:
            args: Аргументы команды (всё после /history)
        """
        from my_code.session_history import SessionHistory

        history = SessionHistory()
        parts = args.strip().split(maxsplit=1) if args else []

        if not parts or parts[0] in ("list", "ls"):
            # Список сессий
            sessions = history.list_sessions(limit=20)
            if not sessions:
                self._print_system("Нет сохранённых сессий")
                return

            table = Table(
                title="📚 История сессий",
                show_header=True,
                header_style="bold cyan",
            )
            table.add_column("ID", style="green")
            table.add_column("Дата", style="white")
            table.add_column("Модель", style="yellow")
            table.add_column("Сообщений", style="cyan")
            table.add_column("Превью", style="dim", no_wrap=False)

            for s in sessions:
                table.add_row(
                    s.session_id,
                    s.created_at[:19] if s.created_at else "?",
                    s.model,
                    str(s.message_count),
                    s.preview[:80] if s.preview else "",
                )

            console.print(table)
            console.print()

        elif parts[0] == "search" and len(parts) > 1:
            # Поиск
            query = parts[1]
            results = history.search(query, limit=10)
            if not results:
                self._print_system(f"Ничего не найдено по запросу: {query}")
                return

            self._print_system(f"🔍 Найдено сессий: {len(results)}")
            for r in results:
                console.print(
                    f"  [green]{r.session_id}[/] "
                    f"[dim]{r.created_at[:19] if r.created_at else '?'}[/] "
                    f"[yellow]{r.model}[/] "
                    f"[cyan]{r.message_count}[/] msgs"
                )
                if r.preview:
                    console.print(f"    [dim]{r.preview[:100]}[/]")
            console.print()

        elif parts[0] == "load" and len(parts) > 1:
            # Загрузка сессии
            session_id = parts[1]
            messages = history.load_session(session_id)
            if messages is None:
                self._print_error(f"Сессия не найдена: {session_id}")
                return

            # Заменяем текущую историю (сохраняем system prompt)
            if self.messages and self.messages[0].role == "system":
                self.messages = [self.messages[0]] + messages
            else:
                self.messages = messages

            self._print_system(
                f"📂 Загружена сессия {session_id} "
                f"({len(messages)} сообщений)"
            )

        elif parts[0] == "delete" and len(parts) > 1:
            # Удаление сессии
            session_id = parts[1]
            if history.delete_session(session_id):
                self._print_system(f"🗑️ Сессия удалена: {session_id}")
            else:
                self._print_error(f"Сессия не найдена: {session_id}")

        else:
            self._print_error(
                "Форматы: /history, /history list, "
                "/history search <query>, /history load <id>, "
                "/history delete <id>"
            )

    # ========================================================================
    # Авто-показ diff и сохранение сессии
    # ========================================================================

    def _auto_show_diffs(self) -> None:
        """Автоматически показать diff после изменений (если включено в конфиге)."""
        diffs = self.diff_tracker.get_session_diffs()
        if not diffs:
            return

        # Показываем только последний diff
        last_diff = diffs[-1]
        panel_text = self.diff_tracker.format_diff_panel(last_diff)

        if last_diff.diff_text:
            console.print(Panel(
                Syntax(last_diff.diff_text, "diff", theme="monokai"),
                title=f"📝 Изменено: {last_diff.file_path}",
                border_style="cyan",
            ))
        else:
            console.print(Panel(
                panel_text,
                title=f"📝 Изменено: {last_diff.file_path}",
                border_style="cyan",
            ))

    def _auto_save_session(self) -> None:
        """Автоматически сохранить сессию при завершении."""
        if len(self.messages) <= 1:
            return  # Только system prompt — нечего сохранять

        try:
            from my_code.session_history import SessionHistory

            history = SessionHistory()
            sid = history.save_session(
                messages=self.messages,
                model=self.config.llm.model,
                provider=self.config.llm.provider,
                session_id=self._session_id,
            )
            if sid:
                self._session_id = sid
                console.print(
                    f"\n  [dim]💾 Сессия сохранена: {sid}[/]"
                )
        except Exception as e:
            # Не фатально, просто логируем
            console.print(f"\n  [dim]⚠️ Не удалось сохранить сессию: {e}[/]")

    def _check_git_repo(self) -> bool:
        """Проверить, находимся ли в git-репозитории.

        Returns:
            True если в git-репозитории
        """
        from my_code.git_commands import is_git_repo

        if not is_git_repo():
            self._print_error("Это не git-репозиторий")
            return False
        return True
