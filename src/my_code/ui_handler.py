"""UI Handler — Rich-рендеринг для my-code чата.

Содержит UiHandler с методами для всех Rich-выводов:
welcome, help, commands, session info, tools,
thinking, system, error, response, tool callbacks,
git diff panels, session diff panels, streaming panels.

Вынесен из ChatSession при декомпозиции God-класса.
"""

from __future__ import annotations

import json
import sys
from threading import Thread, Event
from time import sleep
from typing import Any

from rich import box
from rich.columns import Columns
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table

from my_code.config import Config
from my_code.llm import LLMResponse
from my_code.tools import ToolCall, ToolResult

# Список всех системных команд для автодополнения (в алфавитном порядке)
SYSTEM_COMMANDS = [
    "/autotest",
    "/build",
    "/chat",
    "/clear",
    "/cls",
    "/commit",
    "/compact",
    "/diff",
    "/diffs",
    "/exit",
    "/h",
    "/help",
    "/history",
    "/hook",
    "/info",
    "/model",
    "/permissions",
    "/plan",
    "/pr",
    "/provider",
    "/q",
    "/quit",
    "/save",
    "/session",
    "/stream",
    "/tokens",
    "/tools",
]


class UiHandler:
    """Rich-рендеринг для чата my-code.

    Все методы вывода используют self.console (переданный из chat.py),
    чтобы тесты могли патчить my_code.chat.console.print.
    """

    def __init__(self, console: Console, config: Config) -> None:
        self.console = console
        self.config = config
        self._processing_thread: Thread | None = None
        self._processing_stop: Event = Event()

    # ------------------------------------------------------------------ #
    # Приветствие / справка
    # ------------------------------------------------------------------ #

    def _get_mode_label(self) -> str:
        """Получить метку текущего режима для UI."""
        try:
            return self.config.permissions.mode.value
        except Exception:
            return "auto"

    def print_welcome(self, tool_names: list[str]) -> None:
        """Минималистичное приветствие как в Claude Code."""
        from my_code import __version__

        self.console.print()
        self.console.print(
            f"  [bold cyan]my-code[/] [dim]v{__version__}[/] [green]●[/] [dim]ready[/]"
        )
        # Имитация bottom toolbar в приветствии
        model_short = (
            self.config.llm.model.split(":")[0]
            if ":" in self.config.llm.model
            else self.config.llm.model
        )
        mode_label = self._get_mode_label()
        self.console.print(
            f"  [dim]{mode_label}[/] "
            f"[green]{model_short}[/] "
            "[dim]· @tools · /help · Shift+Tab mode[/]"
        )
        self.console.print()

    def print_help(self) -> None:
        """Вывести справку по системным командам."""
        table = Table(
            title="📋 Системные команды",
            show_header=True,
            header_style="bold cyan",
        )
        table.add_column("Команда", style="green")
        table.add_column("Описание", style="white")

        table.add_row("/exit, /quit, /q", "Выйти из чата")
        table.add_row("/help, /h", "Показать эту справку")
        table.add_row("/clear, /cls", "Очистить историю чата")
        table.add_row("/model <name>", "Переключить модель (например, /model gpt-4o)")
        table.add_row(
            "/provider <name>",
            "Переключить провайдера (ollama, openai, openrouter)",
        )
        table.add_row("/tools", "Показать доступные инструменты")
        table.add_row("/info", "Информация о сессии")
        table.add_row("/tokens", "Вкл/выкл показ токенов")
        table.add_row("/stream", "Вкл/выкл потоковый вывод (streaming)")
        table.add_row(
            "/autotest",
            "Вкл/выкл авто-запуск тестов после изменений",
        )
        table.add_row("/diff", "Показать git diff")
        table.add_row("/commit <msg>", "Создать git commit")
        table.add_row("/compact", "Сжать контекст (освободить токены)")
        table.add_row("/pr", "Создать Pull Request")
        table.add_row(
            "/session", "Управление сессиями (list/load/delete/save/rename/checkpoints)"
        )
        table.add_row(
            "/memory", "Управление памятью (list/save/search/delete)"
        )
        table.add_row("/history", "История сессий")
        table.add_row("/diffs", "Изменения файлов за сессию")
        table.add_row("/save", "Сохранить историю в файл")
        table.add_row("/permissions", "Управление разрешениями (mode)")
        table.add_row("/chat", "Переключить в chat mode (только общение)")
        table.add_row("/plan", "Циклически: chat → plan → build → chat")
        table.add_row("/build", "Переключить в build mode (полный доступ + сборка)")
        table.add_row("/hook", "Показать настроенные хуки")

        self.console.print(table)
        self.console.print()

    def print_commands_hint(self) -> None:
        """Вывести краткий список команд (при вводе / без команды)."""
        self.console.print()
        self.console.print("[bold cyan]📋 Доступные команды:[/]")
        self.console.print(Columns(SYSTEM_COMMANDS, equal=True, column_first=True))
        self.console.print("[dim]Введите /help для подробной справки[/]")
        self.console.print()

    # ------------------------------------------------------------------ #
    # Информация / инструменты
    # ------------------------------------------------------------------ #

    def print_session_info(
        self,
        messages_count: int,
        tool_names: list[str],
    ) -> None:
        """Вывести информацию о текущей сессии."""
        llm_config = self.config.llm

        table = Table(
            title="📊 Информация о сессии",
            show_header=False,
            border_style="cyan",
        )
        table.add_column("Параметр", style="bold green")
        table.add_column("Значение", style="white")

        table.add_row("Провайдер", llm_config.provider)
        table.add_row("Модель", llm_config.model)
        table.add_row("Инструменты", f"{len(tool_names)} доступно")
        table.add_row("Сообщений в истории", str(messages_count))
        table.add_row("Max tokens", str(llm_config.max_tokens))
        table.add_row("Temperature", str(llm_config.temperature))
        if llm_config.base_url:
            table.add_row("Base URL", llm_config.base_url)

        self.console.print(table)
        self.console.print()

    def print_tools(self, tool_names: list[str], registry: Any) -> None:
        """Вывести список доступных инструментов."""
        table = Table(
            title="🔧 Доступные инструменты",
            show_header=True,
            header_style="bold green",
        )
        table.add_column("Инструмент", style="cyan")
        table.add_column("Описание", style="white", no_wrap=False)

        for name in tool_names:
            tool = registry.get(name)
            if tool:
                table.add_row(f"/{name}", tool.description[:100])

        self.console.print(table)
        self.console.print()

    # ------------------------------------------------------------------ #
    # Простые сообщения
    # ------------------------------------------------------------------ #

    # ------------------------------------------------------------------ #
    # Terminal echo management (чтобы стрелки не мусорили в вывод)
    # ------------------------------------------------------------------ #

    @staticmethod
    def _disable_echo() -> list | None:
        """Отключить эхо ввода в терминале.

        Returns:
            Предыдущие настройки termios (для восстановления) или None.
        """
        try:
            import termios
            import sys as _sys

            fd = _sys.stdin.fileno()
            old = termios.tcgetattr(fd)
            new = old.copy()
            new[3] = new[3] & ~termios.ECHO  # type: ignore
            termios.tcsetattr(fd, termios.TCSANOW, new)
            return old
        except Exception:
            return None

    @staticmethod
    def _enable_echo(old: list | None) -> None:
        """Восстановить эхо ввода в терминале."""
        if old is None:
            return
        try:
            import termios
            import sys as _sys

            termios.tcsetattr(_sys.stdin.fileno(), termios.TCSANOW, old)
        except Exception:
            pass

    # ------------------------------------------------------------------ #

    def start_processing_animation(self, message: str = "  Processing") -> None:
        """Запуск анимации ● Processing... в фоновом потоке."""
        # Pipe mode: не запускаем ANSI-спиннер, печатаем простой текст
        if not sys.stdout.isatty():
            self.console.print(f"  [dim]⏳ {message}...[/]")
            return

        if self._processing_thread and self._processing_thread.is_alive():
            self.stop_processing_animation()

        # Отключаем эхо терминала — чтобы стрелки не мусорили в вывод
        self._saved_termios = self._disable_echo()

        self._processing_stop = Event()
        self._processing_thread = Thread(
            target=self._animate_processing,
            args=(message,),
            daemon=True,
        )
        self._processing_thread.start()

    def _animate_processing(self, message: str) -> None:
        """Анимация ● Processing... с мерцающим символом.

        Пишет напрямую в sys.stdout (через os.write), чтобы избежать
        race condition с Rich Console.print() в основном потоке.
        """
        import itertools
        import os

        chars = itertools.cycle(["●", "○", "◐", "◑", "◒", "◓"])
        # Ярко-голубой цвет
        CYAN = "\x1b[96m"
        RESET = "\x1b[0m"
        CLEAR = "\x1b[2K"  # Clear entire line
        while not self._processing_stop.is_set():
            symbol = next(chars)
            line = f"\r{CLEAR}{CYAN}  {symbol} {message}...{RESET}"
            os.write(1, line.encode("utf-8"))
            sleep(0.15)

    def stop_processing_animation(self) -> None:
        """Остановка анимации и очистка строки.

        Идемпотентна — очистка строки происходит только при первом вызове.
        """
        # Pipe mode: нивелируем несуществующий спиннер
        if self._processing_thread is None and not sys.stdout.isatty():
            return

        self._processing_stop.set()
        # Включаем эхо обратно
        self._enable_echo(getattr(self, "_saved_termios", None))
        self._saved_termios = None

        if self._processing_thread:
            # Очищаем строку синхронно — пишем напрямую в stdout (без Rich)
            import os

            CLEAR = "\x1b[2K"
            os.write(1, f"\r{CLEAR}\r".encode("utf-8"))
            self._processing_thread = None

    def print_thinking(self) -> None:
        """Старый метод - теперь просто стартует анимацию."""
        self.start_processing_animation()

    def print_system(self, message: str) -> None:
        """Display a system message in a subtle panel."""
        from rich.panel import Panel
        self.console.print(
            Panel(
                f"ℹ️  {message}",
                border_style="blue",
                padding=(0, 1),
                box=box.SIMPLE,
            )
        )

    def print_error(self, message: str) -> None:
        """Display an error message in a red panel."""
        from rich.panel import Panel
        self.console.print(
            Panel(
                f"❌ {message}",
                border_style="red",
                padding=(0, 1),
                box=box.SIMPLE,
            )
        )

    def print_permission_prompt(self, tool_name: str, description: str) -> None:
        """Display a permission prompt in Claude Code style."""
        from rich.panel import Panel

        panel = Panel(
            f"[yellow]🔒 Разрешить[/] [cyan]{tool_name}[/]?\n[dim]{description}[/]",
            border_style="yellow",
            padding=(0, 1),
            box=box.ROUNDED,
        )
        self.console.print(panel)

    # ------------------------------------------------------------------ #
    # Вывод ответа модели
    # ------------------------------------------------------------------ #

    def print_user_message(self, text: str) -> None:
        """Показать сообщение пользователя — минималистичный стиль."""
        panel = Panel(
            Markdown(text, code_theme="monokai"),
            border_style="blue",
            padding=(0, 1),
            box=box.SIMPLE,  # Тонкая рамка для пользователя
        )
        self.console.print(panel)

    def print_assistant_message(self, text: str) -> None:
        """Показать ответ модели — выразительный стиль."""
        panel = Panel(
            Markdown(text, code_theme="monokai"),
            border_style="green",
            title="[bold green]✦ my-code[/]",
            title_align="left",
            padding=(0, 1),
            box=box.ROUNDED,  # Скруглённая рамка для модели — более выразительная
            subtitle="[dim]assistant[/]",
            subtitle_align="right",
        )
        self.console.print(panel)

    def print_response(self, response: LLMResponse) -> None:
        """Вывести ответ ассистента с Markdown/подсветкой синтаксиса."""
        content = response.content

        if content:
            self.print_assistant_message(content)

        # Статус-строка с разделителем
        parts = []
        if self.config.ui.show_tokens and response.usage:
            tokens = response.usage.get("total_tokens", 0)
            parts.append(f"[dim]⚡ {tokens} tokens[/]")
        if response.model:
            parts.append(f"[dim]{response.model}[/]")
        if parts:
            self.console.print()
            self.console.print("[dim]━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━[/]")
            self.console.print("  " + " · ".join(parts))

    # ------------------------------------------------------------------ #
    # Коллбэки для tool calling
    # ------------------------------------------------------------------ #

    def on_tool_call(self, tool_call: ToolCall) -> None:
        """Display tool call in Claude Code style with context."""
        if tool_call.function:
            args = self._parse_tool_args(tool_call)
            name = tool_call.function.name
            if name == "think":
                return

            # Rich display with icon + name + context
            icons = {
                "read": "📖", "write": "✏️", "edit": "🔧",
                "glob": "🔍", "grep": "🔎", "bash": "💻",
                "web_fetch": "🌐", "docs_search": "📚",
                "ast_analyze": "🔬", "memory_save": "💾",
                "memory_search": "🔍", "sub_agent": "🤖",
                "skill": "🧠", "todo_write": "📋", "complete": "✅",
            }
            icon = icons.get(name, "🔧")

            desc = ""
            if name == "bash" and "command" in args:
                cmd = args["command"]
                # Truncate long commands nicely
                if len(cmd) > 60:
                    desc = f" [dim]{cmd[:60]}…[/]"
                else:
                    desc = f" [dim]{cmd}[/]"
            elif name in ("read", "write", "edit") and "file_path" in args:
                desc = f" [dim]{args['file_path']}[/]"
            elif name == "glob" and "pattern" in args:
                desc = f" [dim]{args['pattern']}[/]"
            elif name == "grep" and "pattern" in args:
                pattern = args["pattern"][:40]
                desc = f" [dim]{pattern}[/]"
            elif name == "web_fetch" and "url" in args:
                desc = f" [dim]{args['url'][:50]}[/]"

            self.console.print(f"  {icon} [cyan]{name}[/]{desc}")

    def on_tool_result(self, result: ToolResult) -> None:
        """Display tool result compactly."""
        if result.is_error:
            self.console.print(f"  [red]⛔ {result.content[:80]}[/]")
        else:
            # Show brief success indicator for non-trivial results
            content = result.content.strip()
            if content and len(content) < 100:
                # Short result - show inline
                pass  # Don't clutter with short results
            elif content:
                # Long result - show size indicator
                lines = content.count('\n')
                chars = len(content)
                self.console.print(f"  [dim]✓ {lines} lines, {chars} chars[/]")

    @staticmethod
    def _parse_tool_args(tool_call: ToolCall) -> dict[str, Any]:
        """Парсит arguments из JSON строки в dict."""
        if not tool_call.function:
            return {}
        try:
            args = json.loads(tool_call.function.arguments)
            return args if isinstance(args, dict) else {}
        except (json.JSONDecodeError, TypeError):
            return {}

    def print_tool_progress(self, current: int, total: int, tool_name: str) -> None:
        """Show progress for multi-step tool operations."""
        bar_length = 15
        filled = int(bar_length * current / total) if total > 0 else 0
        bar = "━" * filled + "─" * (bar_length - filled)
        pct = int(100 * current / total) if total > 0 else 0
        self.console.print(
            f"  [cyan]▸[/] [{bar}] {pct}% [dim]{tool_name}[/]",
        )

    # ------------------------------------------------------------------ #
    # Панели для git / session diffs
    # ------------------------------------------------------------------ #

    def print_git_diff_panel(self, staged: str, unstaged: str) -> None:
        """Показать git diff (staged + unstaged) в Rich-панелях."""
        if staged:
            self.console.print(
                Panel(
                    Syntax(staged, "diff", theme="monokai"),
                    title="💎 Staged changes",
                    border_style="green",
                )
            )
        if unstaged:
            self.console.print(
                Panel(
                    Syntax(unstaged, "diff", theme="monokai"),
                    title="📝 Unstaged changes",
                    border_style="yellow",
                )
            )

    def print_session_diff_panel(
        self,
        diff_text: str,
        file_path: str,
        tool_name: str,
    ) -> None:
        """Показать изменения файла за сессию."""
        self.console.print(
            Panel(
                Syntax(diff_text, "diff", theme="monokai") if diff_text else diff_text,
                title=f"📝 {file_path} ({tool_name})",
                border_style="cyan",
            )
        )

    def print_auto_diff_panel(
        self,
        diff_text: str,
        file_path: str,
        formatted_panel: str = "",
    ) -> None:
        """Показать автоматический diff после изменений."""
        if diff_text:
            content: Any = Syntax(diff_text, "diff", theme="monokai")
        else:
            content = formatted_panel

        self.console.print(
            Panel(
                content,
                title=f"📝 Изменено: {file_path}",
                border_style="cyan",
            )
        )

    # ------------------------------------------------------------------ #
    # Статические утилиты для стриминга / tool call info
    # ------------------------------------------------------------------ #

    @staticmethod
    def format_tool_call_info(tool_call: ToolCall) -> str:
        """Форматировать информацию о tool call для отображения."""
        if not tool_call.function:
            return "?"
        name = tool_call.function.name
        try:
            args = json.loads(tool_call.function.arguments)
        except (json.JSONDecodeError, TypeError):
            args = {}

        desc = ""
        if name == "bash" and "command" in args:
            cmd = args["command"][:60]
            desc = f" `{cmd}{'...' if len(args['command']) > 60 else ''}`"
        elif name in ("read", "write", "edit") and "file_path" in args:
            desc = f" `{args['file_path']}`"
        elif name == "glob" and "pattern" in args:
            desc = f" `{args['pattern']}`"
        elif name == "grep" and "pattern" in args:
            desc = f" `{args['pattern']}`"

        return f"{name}{desc}"

    @staticmethod
    def make_stream_panel(content: str) -> Panel:
        """Создать Panel для потокового вывода."""
        return Panel(
            content[-2000:] if len(content) > 2000 else content,
            title="💭 Генерация...",
            border_style="cyan",
        )
