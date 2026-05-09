"""Чат-цикл my-code с поддержкой tool calling.

Отвечает за:
- Цикл ввода-вывода с пользователем
- Управление историей сообщений
- Форматирование ответов (Markdown, подсветка кода)
- Обработку системных команд (/exit, /help, /clear, /model)
- Запуск AgentLoop для tool calling
- Автодополнение команд (подсказки при вводе /)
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
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.rule import Rule
from rich.syntax import Syntax
from rich.table import Table

from my_code.agent import AgentLoop
from my_code.config import Config
from my_code.llm import (
    BaseLLMProvider,
    LLMMessage,
    LLMResponse,
    OpenAICompatibleProvider,
    OllamaProvider,
)
from my_code.tools import (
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
    "/exit",
    "/h",
    "/help",
    "/info",
    "/model",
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


def create_tool_registry() -> ToolRegistry:
    """Создать и настроить реестр инструментов."""
    registry = ToolRegistry()
    registry.register(ThinkTool())
    registry.register(ReadTool())
    registry.register(WriteTool())
    registry.register(EditTool())
    registry.register(GlobTool())
    registry.register(GrepTool())
    registry.register(BashTool())
    return registry


class ChatSession:
    """Сессия чата с историей сообщений и tool calling."""

    # Максимальное количество сообщений в истории (системный промпт не считаем)
    MAX_HISTORY_MESSAGES = 100

    def __init__(self, config: Config):
        self.config = config
        self.messages: list[LLMMessage] = []
        self.provider: BaseLLMProvider | None = None
        self.tool_registry = create_tool_registry()
        self._prompt_session: PromptSession | None = None
        self._init_provider()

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
            complete_style="multi_column",  # Показывать в несколько колонок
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
        self._print_welcome()
        self.messages.append(LLMMessage(role="system", content=SYSTEM_PROMPT))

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
            else:
                self._print_error("Не удалось получить ответ от модели")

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

        else:
            self._print_system(f"❌ Неизвестная команда: {command}\n  Введите /help для списка команд")

    def _print_welcome(self) -> None:
        """Вывести приветственное сообщение."""
        terminal_width = shutil.get_terminal_size().columns
        tools_count = len(self.tool_registry.tool_names)
        console.print()
        console.print(
            Panel.fit(
                "[bold cyan]🤖 my-code[/] — [italic]local AI coding assistant[/]\n"
                f"[dim]Модель:[/] [green]{self.config.llm.model}[/]  "
                f"[dim]Провайдер:[/] [green]{self.config.llm.provider}[/]\n"
                f"[dim]Инструменты:[/] [green]{tools_count}[/] доступно  "
                f"[dim]Tool calling:[/] [green]✅[/]\n"
                "[dim]Введите [/dim][bold]/help[/bold][dim] для списка команд[/dim]",
                border_style="cyan",
                width=min(terminal_width, 60),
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
