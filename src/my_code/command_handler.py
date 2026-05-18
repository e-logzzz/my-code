"""Command Handler — обработка всех /команд my-code.

Содержит CommandHandler с методами для:
/exit, /quit, /q, /help, /h, /clear, /cls, /model, /provider,
/info, /tokens, /tools, /save, /diff, /diffs, /commit, /pr,
/history (list/search/load/delete), /autotest, /stream, /compact.

Вынесен из ChatSession при декомпозиции God-класса.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from rich.table import Table

from my_code.chat_controller import ChatController
from my_code.config import Config
from my_code.file_diff import DiffTracker
from my_code.llm import LLMMessage
from my_code.permissions import PermissionMode
from my_code.ui_handler import UiHandler


class CommandHandler:
    """Обработчик системных команд (/exit, /help, /diff, /history и др.).

    Метод handle(command, messages, session_id) → str — главный диспетчер.
    Возвращает "exit" для команд выхода, иначе None.
    """

    def __init__(
        self,
        config: Config,
        diff_tracker: DiffTracker,
        ui: UiHandler,
        controller: ChatController,
        tool_registry: Any,
    ) -> None:
        self.config = config
        self.diff_tracker = diff_tracker
        self.ui = ui
        self.controller = controller
        self.tool_registry = tool_registry

    # ------------------------------------------------------------------ #
    # Главный диспетчер
    # ------------------------------------------------------------------ #

    def handle(
        self,
        command: str,
        messages: list,
        session_id: str | None = None,
    ) -> str | None:
        """Обработать системную команду.

        Args:
            command: Введённая команда (начинается с /).
            messages: Список сообщений (мутируется для /clear, /history load).
            session_id: Текущий ID сессии.

        Returns:
            "exit" если нужно завершить чат, иначе None.
        """
        cmd = command.lower().strip()
        args = cmd.split(maxsplit=1)

        # Голый / без команды
        if cmd in ("/", "/?"):
            self.ui.print_commands_hint()
            return None

        # Выход
        if cmd in ("/exit", "/quit", "/q"):
            self.ui.print_system("👋 До свидания!")
            return "exit"

        # Справка
        if cmd in ("/help", "/h"):
            self.ui.print_help()
            return None

        # Очистка истории
        if cmd in ("/clear", "/cls"):
            self._handle_clear(messages)
            return None

        # Модель
        if args[0] == "/model":
            self._handle_model(args)
            return None

        # Провайдер
        if args[0] == "/provider":
            self._handle_provider(args)
            return None

        # Информация
        if cmd == "/info":
            self.ui.print_session_info(
                len(messages),
                self.tool_registry.tool_names,
            )
            return None

        # Токены
        if cmd == "/tokens":
            self.config.ui.show_tokens = not self.config.ui.show_tokens
            status = "включён" if self.config.ui.show_tokens else "выключен"
            self.ui.print_system(f"📊 Показ токенов {status}")
            return None

        # Инструменты
        if args[0] == "/tools":
            self.ui.print_tools(
                self.tool_registry.tool_names,
                self.tool_registry,
            )
            return None

        # Сохранить историю
        if args[0] == "/save":
            self._handle_save(messages)
            return None

        # Git diff
        if cmd == "/diff":
            self._handle_git_diff()
            return None

        # Session diffs
        if cmd == "/diffs":
            self._handle_session_diffs()
            return None

        # Git commit
        if args[0] == "/commit":
            if len(args) > 1:
                self._handle_git_commit(args[1])
            else:
                self.ui.print_error("Укажи сообщение: /commit <message>")
            return None

        # Git PR
        if cmd == "/pr":
            self._handle_git_pr()
            return None

        # История сессий
        if args[0] == "/history":
            self._handle_history(args[1] if len(args) > 1 else "", messages)
            return None

        # Авто-тесты
        if cmd == "/autotest":
            self.config.agent.auto_test = not self.config.agent.auto_test
            status = "включён" if self.config.agent.auto_test else "выключен"
            self.ui.print_system(f"🧪 Авто-запуск тестов {status}")
            return None

        # Streaming
        if cmd == "/stream":
            self.config.agent.stream_output = not self.config.agent.stream_output
            status = "включён" if self.config.agent.stream_output else "выключен"
            self.ui.print_system(f"🔴 Потоковый вывод {status}")
            return None

        # Memory management
        if args[0] == "/memory":
            self._handle_memory(command, messages)
            return None

        # Session management (используем command из параметров, не user_input)
        if args[0] == "/session":
            args_str = (
                command[len("/session") :].strip()
                if len(command) > len("/session")
                else ""
            )
            if not args_str or args_str == "list":
                self._handle_session_list_new(messages)
                return None
            elif args_str.startswith("restore "):
                sid = self._handle_session_restore_new(args_str[8:], messages)
                return sid
            elif args_str.startswith("rename "):
                rename_args = args_str[7:].strip()
                self._handle_session_rename_new(rename_args)
                return None
            else:
                session_args = args_str.split(maxsplit=1) if args_str else []
                self._handle_session(
                    ["/session"] + session_args, messages, session_id
                )
                return None

        # Permissions
        if args[0] == "/permissions":
            self._handle_permissions(args)
            return None

        # Plan mode (цикл: chat → plan → build → chat)
        if cmd == "/plan":
            self._handle_plan()
            return None

        # Chat mode
        if cmd == "/chat":
            self._handle_chat()
            return None

        # Build mode
        if cmd == "/build":
            self._handle_build()
            return None

        # Hook info
        if args[0] == "/hook":
            self._handle_hook(args)
            return None

        # Compact context
        if cmd == "/compact":
            return self._handle_compact(messages)

        # Неизвестная команда
        self.ui.print_system(
            f"❌ Неизвестная команда: {command}\n  Введите /help для списка команд"
        )
        return None

    # ------------------------------------------------------------------ #
    # Приватные хендлеры
    # ------------------------------------------------------------------ #

    def _handle_clear(self, messages: list) -> None:
        """Обработать /clear или /cls."""
        system_msg = messages[0] if messages and messages[0].role == "system" else None
        messages.clear()
        if system_msg:
            messages.append(system_msg)
        self.ui.console.clear()
        self.ui.print_system("🧹 История очищена")

    def _handle_model(self, args: list[str]) -> None:
        """Обработать /model."""
        if len(args) > 1:
            self.controller.switch_model(args[1])
        else:
            current = self.config.llm.model
            self.ui.print_system(f"Текущая модель: {current}")

    def _handle_provider(self, args: list[str]) -> None:
        """Обработать /provider."""
        if len(args) > 1:
            new_provider = args[1]
            self.config.llm.provider = new_provider  # type: ignore
            self.controller.init_provider()
            self.ui.print_system(f"🔄 Провайдер переключён на: {new_provider}")
        else:
            self.ui.print_system(f"Текущий провайдер: {self.config.llm.provider}")

    def _handle_save(self, messages: list) -> None:
        """Обработать /save — сохранить историю в файл."""
        from my_code.session_manager import SessionManager

        mgr = SessionManager(self.config)
        filename = mgr.save_history_to_file(messages)
        self.ui.print_system(f"💾 История сохранена в {filename}")

    # ------------------------------------------------------------------ #
    # Git-хендлеры
    # ------------------------------------------------------------------ #

    def _check_git_repo(self) -> bool:
        """Проверить, находимся ли в git-репозитории."""
        from my_code.git_commands import is_git_repo

        if not is_git_repo():
            self.ui.print_error("Это не git-репозиторий")
            return False
        return True

    def _handle_git_diff(self) -> None:
        """Показать git diff (staged + unstaged)."""
        if not self._check_git_repo():
            return

        from my_code.git_commands import get_diff

        diff_result = get_diff()
        if not diff_result.has_changes:
            self.ui.print_system("Нет изменений для показа")
            return

        self.ui.print_git_diff_panel(diff_result.staged, diff_result.unstaged)

    def _handle_session_diffs(self) -> None:
        """Показать изменения файлов за текущую сессию."""
        diffs = self.diff_tracker.get_session_diffs()
        if not diffs:
            self.ui.print_system("Нет изменений файлов в этой сессии")
            return

        for diff in diffs:
            self.ui.print_session_diff_panel(
                diff_text=diff.diff_text or "",
                file_path=diff.file_path,
                tool_name=diff.tool_name,
            )

        self.ui.console.print(f"\n[dim]Всего изменений: {len(diffs)}[/]\n")

    def _handle_git_commit(self, message: str) -> None:
        """Сделать git commit с указанным сообщением."""
        if not self._check_git_repo():
            return

        from my_code.git_commands import create_commit

        self.ui.console.print(f"[dim]⏳ Коммит: {message}[/]")
        result = create_commit(message)

        if result.success:
            self.ui.print_system(
                f"✅ Коммит создан: {result.commit_hash or '?'}\n   {result.message}"
            )
        else:
            self.ui.print_error(
                f"Ошибка коммита: {result.error or 'неизвестная ошибка'}"
            )

    def _handle_git_pr(self) -> None:
        """Создать Pull Request через gh CLI."""
        if not self._check_git_repo():
            return

        from my_code.git_commands import create_pr

        self.ui.console.print("[dim]⏳ Создание PR...[/]")
        result = create_pr()

        if result.success and result.url:
            self.ui.print_system(f"✅ Pull Request создан: {result.url}")
        else:
            self.ui.print_error(
                f"Ошибка создания PR: {result.error or 'неизвестная ошибка'}"
            )

    # ------------------------------------------------------------------ #
    # History
    # ------------------------------------------------------------------ #

    def _handle_history(self, args: str, messages: list) -> None:
        """Обработать команду /history.

        Форматы:
            /history          — список последних сессий
            /history list     — список последних сессий
            /history search <query> — поиск по сессиям
            /history load <id> — загрузить сессию
            /history delete <id> — удалить сессию
        """
        # Импорт внутри метода для поддержки monkeypatch в тестах
        from my_code.session_history import SessionHistory

        history = SessionHistory()
        parts = args.strip().split(maxsplit=1) if args else []

        if not parts or parts[0] in ("list", "ls"):
            self._history_list(history)
        elif parts[0] == "search" and len(parts) > 1:
            self._history_search(history, parts[1])
        elif parts[0] == "load" and len(parts) > 1:
            self._history_load(history, parts[1], messages)
        elif parts[0] == "delete" and len(parts) > 1:
            self._history_delete(history, parts[1])
        else:
            self.ui.print_error(
                "Форматы: /history, /history list, "
                "/history search <query>, /history load <id>, "
                "/history delete <id>"
            )

    def _history_list(self, history: Any) -> None:
        """Показать список последних сессий."""
        sessions = history.list_sessions(limit=20)
        if not sessions:
            self.ui.print_system("Нет сохранённых сессий")
            return

        table = Table(
            title="📚 История сессий",
            show_header=True,
            header_style="bold cyan",
        )
        table.add_column("ID", style="green")
        table.add_column("Название", style="white")
        table.add_column("Дата", style="white")
        table.add_column("Модель", style="yellow")
        table.add_column("Сообщений", style="cyan")
        table.add_column("Превью", style="dim", no_wrap=False)

        for s in sessions:
            created = s.created_at[:19] if s.created_at else "?"
            title = s.title or ""
            table.add_row(
                s.session_id,
                title,
                created,
                s.model,
                str(s.message_count),
                s.preview[:80] if s.preview else "",
            )

        self.ui.console.print(table)
        self.ui.console.print()

    def _history_search(self, history: Any, query: str) -> None:
        """Поиск по сессиям."""
        results = history.search(query, limit=10)
        if not results:
            self.ui.print_system(f"Ничего не найдено по запросу: {query}")
            return

        self.ui.print_system(f"🔍 Найдено сессий: {len(results)}")
        for r in results:
            created = r.created_at[:19] if r.created_at else "?"
            title = f"[green]{r.title}[/] " if r.title else ""
            self.ui.console.print(
                f"  [green]{r.session_id}[/] "
                f"{title}"
                f"[dim]{created}[/] "
                f"[yellow]{r.model}[/] "
                f"[cyan]{r.message_count}[/] msgs"
            )
            if r.preview:
                self.ui.console.print(f"    [dim]{r.preview[:100]}[/]")
        self.ui.console.print()

    def _history_load(
        self,
        history: Any,
        session_id: str,
        messages: list,
    ) -> None:
        """Загрузить сессию."""
        loaded = history.load_session(session_id)
        if loaded is None:
            self.ui.print_error(f"Сессия не найдена: {session_id}")
            return

        # Заменяем текущую историю (сохраняем system prompt)
        system_msg = messages[0] if messages and messages[0].role == "system" else None
        messages.clear()
        if system_msg:
            messages.append(system_msg)
        messages.extend(loaded)

        self.ui.print_system(
            f"📂 Загружена сессия {session_id} ({len(loaded)} сообщений)"
        )

    def _history_delete(self, history: Any, session_id: str) -> None:
        """Удалить сессию."""
        if history.delete_session(session_id):
            self.ui.print_system(f"🗑️ Сессия удалена: {session_id}")
        else:
            self.ui.print_error(f"Сессия не найдена: {session_id}")

    # ------------------------------------------------------------------ #
    # Session management (/session)
    # ------------------------------------------------------------------ #

    def _handle_session(
        self, args: list[str], messages: list, session_id: str | None
    ) -> None:
        """Обработать команду /session.

        Форматы:
            /session — информация о текущей сессии
            /session list — список последних сессий
            /session load <id> — загрузить сессию
            /session delete <id> — удалить сессию
            /session save — принудительно сохранить сессию
            /session checkpoints — список чекпоинтов
            /session restore <checkpoint> — восстановить из чекпоинта
        """
        from my_code.session_history import SessionHistory

        history = SessionHistory()

        if len(args) == 1:
            # Информация о текущей сессии
            if session_id:
                self.ui.print_system(f"📂 Текущая сессия: {session_id}")
            else:
                self.ui.print_system("Нет активной сессии")
            self.ui.console.print(f"  Сообщений: {len(messages)}")
            self.ui.console.print(f"  Проект: {Path.cwd().name}")
            self.ui.console.print()
            return

        sub = args[1]

        if sub in ("list", "ls"):
            self._handle_session_list(history)
        elif sub == "load" and len(args) > 2:
            self._handle_session_load(history, args[2], messages)
        elif sub == "delete" and len(args) > 2:
            self._handle_session_delete(history, args[2])
        elif sub == "save":
            self._handle_session_save(messages, session_id)
        elif sub == "checkpoints":
            self._handle_session_checkpoints(history, session_id)
        elif sub == "restore" and len(args) > 2:
            self._handle_session_restore(history, args[2])
        elif sub == "rename" and len(args) > 2:
            self._handle_session_rename(history, args[2])
        else:
            self.ui.print_error(
                "Форматы: /session, /session list, /session load <id>, "
                "/session delete <id>, /session save, "
                "/session checkpoints, /session restore <checkpoint>, "
                "/session rename <id> — переименовать сессию"
            )

    def _handle_session_list(self, history: Any) -> None:
        """Показать список сессий."""
        self._history_list(history)

    def _handle_session_load(
        self, history: Any, session_id: str, messages: list
    ) -> None:
        """Загрузить сессию."""
        self._history_load(history, session_id, messages)

    def _handle_session_delete(self, history: Any, session_id: str) -> None:
        """Удалить сессию."""
        self._history_delete(history, session_id)

    def _handle_session_save(self, messages: list, session_id: str | None) -> None:
        """Принудительно сохранить сессию."""
        from my_code.session_manager import SessionManager

        mgr = SessionManager(self.config)
        new_sid = mgr.auto_save_session(messages, session_id)
        if new_sid:
            self.ui.print_system(f"💾 Сессия сохранена: {new_sid}")
        else:
            self.ui.print_system("Нечего сохранять (только system prompt)")

    def _handle_session_checkpoints(self, history: Any, session_id: str | None) -> None:
        """Показать чекпоинты сессии."""
        if not session_id:
            self.ui.print_system("Нет активной сессии")
            return
        cps = history.list_checkpoints(session_id)
        if not cps:
            self.ui.print_system(f"Нет чекпоинтов для сессии {session_id}")
            return
        self.ui.print_system(f"📋 Чекпоинты ({len(cps)}):")
        for cp in cps:
            self.ui.console.print(f"  [dim]{cp}[/]")
        self.ui.console.print()

    def _handle_session_restore(self, history: Any, checkpoint_path: str) -> None:
        """Восстановить файл из чекпоинта."""
        content = history.restore_checkpoint(checkpoint_path)
        if content is None:
            self.ui.print_error(f"Чекпоинт не найден: {checkpoint_path}")
            return
        # Извлекаем путь из имени чекпоинта (формат: ts__path)
        cp_name = Path(checkpoint_path).name
        if "__" in cp_name:
            parts = cp_name.split("__", 1)
            if len(parts) == 2:
                original_path = parts[1].replace("__", "/")
                self.ui.print_system(f"📄 Содержимое чекпоинта для {original_path}:")
                self.ui.console.print(content[:2000])
                self.ui.console.print()
                return
        self.ui.print_system("Содержимое чекпоинта:")
        self.ui.console.print(content[:2000])
        self.ui.console.print()

    def _handle_session_list_new(self, messages: list[LLMMessage]) -> None:
        """Показать список сохранённых сессий."""
        from my_code.session_history import SessionHistory

        history = SessionHistory()
        sessions = history.list_sessions(limit=20)

        if not sessions:
            self.ui.print_system("📂 Нет сохранённых сессий.")
            return

        self.ui.console.print("\n[bold]📂 Сохранённые сессии:[/]\n")
        for s in sessions:
            sid = s.session_id
            date = s.created_at[:19] if s.created_at else "?"
            title = s.title or ""
            preview = s.preview or ""

            if title:
                self.ui.console.print(
                    f"  [bold]{sid}[/] — [green]{title}[/]"
                )
            else:
                self.ui.console.print(f"  [bold]{sid}[/] — {date}")
            if preview:
                self.ui.console.print(f"      {preview[:80]}...")
        self.ui.console.print()
        self.ui.console.print("[dim]  /session restore <id> — восстановить сессию[/]")
        self.ui.console.print("[dim]  /session rename <id> <название> — переименовать[/]")

    def _handle_session_restore_new(self, args: str, messages: list) -> str | None:
        """Восстановить сессию по ID."""
        from my_code.session_manager import restore_session

        sid = args.strip()
        if not sid:
            self.ui.print_error("Укажи ID сессии: /session restore <id>")
            return None

        restored = restore_session(
            messages=messages,
            session_id=sid,
            project_name=self.config.project.filename,
        )
        if restored:
            self.ui.print_system(f"📂 Сессия восстановлена: {sid}")
            return sid
        else:
            self.ui.print_error(f"❌ Сессия не найдена: {sid}")
            return None

    def _handle_session_rename_new(self, args: str) -> None:
        """Обработать /session rename <id> <name>."""
        from my_code.session_history import SessionHistory

        parts = args.strip().split(maxsplit=1)
        if len(parts) < 2:
            self.ui.print_error(
                "Формат: /session rename <id> <название>\n"
                "  Пример: /session rename 20260513_210204_242257 \"Моя кофейня\""
            )
            return

        sid, title = parts[0], parts[1]
        history = SessionHistory()
        if history.rename_session(sid, title):
            self.ui.print_system(f"📝 Сессия переименована: {sid} → «{title}»")
        else:
            self.ui.print_error(f"❌ Сессия не найдена: {sid}")

    # ------------------------------------------------------------------ #
    # Memory management (/memory)
    # ------------------------------------------------------------------ #

    def _handle_memory(self, command: str, messages: list) -> None:
        """Обработать команду /memory.

        Форматы:
            /memory list                    — список воспоминаний
            /memory save <name> <desc> <content> — сохранить воспоминание
            /memory search <query>          — поиск воспоминаний
            /memory delete <name>           — удалить воспоминание
            /memory consolidate             — запустить консолидацию
            /memory prune [days]            — очистить старые воспоминания
            /memory stats                   — статистика по памяти
        """
        from my_code.memory.store import (
            MemoryEntry,
            delete_memory,
            load_index,
            save_memory,
            search_memory,
        )

        args_str = (
            command[len("/memory") :].strip()
            if len(command) > len("/memory")
            else ""
        )
        parts = args_str.split(maxsplit=1) if args_str else []

        if not parts or parts[0] in ("list", "ls"):
            # Список воспоминаний
            entries = load_index("all")
            if not entries:
                self.ui.print_system("📭 Нет сохранённых воспоминаний.")
                return

            self.ui.console.print("\n[bold]📚 Воспоминания:[/]\n")
            for entry in entries:
                scope_icon = "👤" if entry.scope == "user" else "📁"
                self.ui.console.print(
                    f"  {scope_icon} [bold]{entry.name}[/] "
                    f"([cyan]{entry.type}[/], {entry.scope})"
                )
                if entry.description:
                    self.ui.console.print(f"     {entry.description}")
            self.ui.console.print()

        elif parts[0] == "search" and len(parts) > 1:
            query = parts[1]
            results = search_memory(query)
            if not results:
                self.ui.print_system(f"🔍 Ничего не найдено по запросу: {query}")
                return

            self.ui.print_system(f"🔍 Найдено: {len(results)}")
            for entry in results:
                self.ui.console.print(
                    f"  [bold]{entry.name}[/] — {entry.description}"
                )
                if entry.content:
                    self.ui.console.print(f"     {entry.content[:200]}")

        elif parts[0] == "delete" and len(parts) > 1:
            name = parts[1]
            if delete_memory(name, "user") or delete_memory(name, "project"):
                self.ui.print_system(f"🗑️ Воспоминание удалено: {name}")
            else:
                self.ui.print_error(f"❌ Воспоминание не найдено: {name}")

        elif parts[0] == "save" and len(parts) > 1:
            # Сохраняем весь остаток строки как name | description | content
            save_args = parts[1].split("|", maxsplit=2)
            if len(save_args) < 3:
                self.ui.print_error(
                    "Формат: /memory save <имя> | <описание> | <содержание>\n"
                    "  Пример: /memory save coffee-shop | Цветовая схема кофейни | "
                    "Основной цвет #4a3728, акцент #d4a574"
                )
                return
            name = save_args[0].strip()
            desc = save_args[1].strip()
            content = save_args[2].strip()

            entry = MemoryEntry(
                name=name,
                description=desc,
                content=content,
                type="user",
                scope="user",
            )
            save_memory(entry, "user")
            self.ui.print_system(f"✅ Воспоминание сохранено: {name}")

        elif parts[0] == "consolidate":
            # Запустить консолидацию памяти (Dream system)
            self._handle_memory_consolidate()

        elif parts[0] == "prune":
            # Очистить старые/противоречивые воспоминания
            max_age = 90
            if len(parts) > 1:
                try:
                    max_age = int(parts[1])
                except ValueError:
                    pass
            self._handle_memory_prune(max_age)

        elif parts[0] == "stats":
            # Статистика по памяти
            self._handle_memory_stats()

        else:
            self.ui.print_error(
                "Форматы:\n"
                "  /memory list — список воспоминаний\n"
                "  /memory save <имя> | <описание> | <содержание> — сохранить\n"
                "  /memory search <query> — поиск\n"
                "  /memory delete <имя> — удалить\n"
                "  /memory consolidate — консолидировать память\n"
                "  /memory prune [дней] — очистить старые\n"
                "  /memory stats — статистика"
            )

    def _handle_memory_consolidate(self) -> None:
        """Запустить консолидацию памяти (Dream system)."""
        from my_code.memory.consolidator import MemoryConsolidator

        try:
            with self.ui.console.status(
                "[dim]🧠 Consolidating memories...[/]",
                spinner="dots",
            ):
                consolidator = MemoryConsolidator()
                result = consolidator.consolidate()

            self.ui.console.print()
            self.ui.print_system(result.summary)
        except Exception as exc:
            self.ui.print_error(f"❌ Consolidation failed: {exc}")
            logger = __import__("logging").getLogger(__name__)
            logger.exception("Consolidation error")

    def _handle_memory_prune(self, max_age_days: int = 90) -> None:
        """Очистить старые и противоречивые воспоминания."""
        from my_code.memory.consolidator import MemoryPruner

        try:
            pruner = MemoryPruner()

            old_removed = pruner.prune_old(
                max_age_days=max_age_days, scope="all"
            )
            contradictions = pruner.prune_contradictions(scope="all")
            low_conf = pruner.prune_low_confidence(
                min_confidence=0.2, scope="all"
            )

            lines = [
                f"🧹 Memory pruning completed (> {max_age_days}d):",
                f"   Old memories removed: {old_removed}",
                f"   Contradictions resolved: {len(contradictions)}",
                f"   Low-confidence removed: {low_conf}",
            ]

            for line in lines:
                self.ui.console.print(f"  [dim]{line}[/]")
            self.ui.console.print()
        except Exception as exc:
            self.ui.print_error(f"❌ Prune failed: {exc}")

    def _handle_memory_stats(self) -> None:
        """Показать статистику по памяти."""
        from my_code.memory.consolidator import MemoryPruner

        try:
            pruner = MemoryPruner()
            stats = pruner.get_stats(scope="all")

            self.ui.console.print("\n[bold]📊 Memory Statistics:[/]\n")
            self.ui.console.print(f"  Total entries: [cyan]{stats.total_entries}[/]")

            if stats.by_type:
                self.ui.console.print("\n  [bold]By type:[/]")
                for mtype, count in sorted(stats.by_type.items()):
                    self.ui.console.print(f"    {mtype}: {count}")

            if stats.by_scope:
                self.ui.console.print("\n  [bold]By scope:[/]")
                for sc, count in sorted(stats.by_scope.items()):
                    self.ui.console.print(f"    {sc}: {count}")

            if stats.by_source:
                self.ui.console.print("\n  [bold]By source:[/]")
                for src, count in sorted(stats.by_source.items()):
                    self.ui.console.print(f"    {src}: {count}")

            self.ui.console.print(
                f"\n  Oldest entry: {stats.oldest_entry_days:.0f} days"
            )
            self.ui.console.print(
                f"  Newest entry: {stats.newest_entry_days:.0f} days"
            )
            self.ui.console.print(
                f"  Average confidence: {stats.average_confidence:.2f}"
            )
            self.ui.console.print()

            # Show consolidation info
            from my_code.memory.consolidator import MemoryConsolidator

            consolidator = MemoryConsolidator()
            hours_since = consolidator.hours_since_last_consolidation
            if hours_since == float("inf"):
                self.ui.console.print(
                    "  [dim]Last consolidation: never[/]"
                )
            else:
                self.ui.console.print(
                    f"  [dim]Last consolidation: {hours_since:.1f}h ago[/]"
                )
            self.ui.console.print()

        except Exception as exc:
            self.ui.print_error(f"❌ Stats failed: {exc}")

    # ------------------------------------------------------------------ #
    # Permissions (/permissions, /plan)
    # ------------------------------------------------------------------ #

    def _handle_permissions(self, args: list[str]) -> None:
        """Обработать /permissions."""
        perm = self.config.permissions
        if len(args) == 1:
            # Показать текущий режим
            table = Table(
                title="🔒 Permissions", show_header=True, header_style="bold cyan"
            )
            table.add_column("Параметр", style="green")
            table.add_column("Значение", style="white")
            table.add_row("Mode", perm.mode.value)
            table.add_row("Rules count", str(len(perm.rules)))
            self.ui.console.print(table)
            if perm.rules:
                self.ui.console.print("\n[bold]Rules:[/]")
                for r in perm.rules:
                    icon = "✅" if r.allow else "⛔"
                    self.ui.console.print(f"  {icon} {r.tool}")
            self.ui.console.print()
        elif args[1] == "mode" and len(args) > 2:
            try:
                perm.mode = PermissionMode(args[2])
                self.ui.print_system(f"🔒 Режим permissions: {perm.mode.value}")
            except ValueError:
                self.ui.print_error(
                    f"Неверный режим: {args[2]}. "
                    f"Доступны: {', '.join(m.value for m in PermissionMode)}"
                )
        else:
            self.ui.print_error("Форматы: /permissions, /permissions mode <mode>")

    def _cycle_mode(self) -> PermissionMode:
        """Циклически переключить режим: auto → manual → plan → accept-all → auto."""
        pc = self.tool_registry.permission_checker
        if not pc:
            return PermissionMode.AUTO
        cycle = {
            PermissionMode.AUTO: PermissionMode.MANUAL,
            PermissionMode.MANUAL: PermissionMode.PLAN,
            PermissionMode.PLAN: PermissionMode.ACCEPT_ALL,
            PermissionMode.ACCEPT_ALL: PermissionMode.AUTO,
        }
        return cycle.get(pc.mode, PermissionMode.AUTO)

    def _handle_plan(self) -> None:
        """Переключить режим циклически (auto → manual → plan → accept-all → auto)."""
        pc = self.tool_registry.permission_checker
        if not pc:
            self.ui.print_error("Permission checker не настроен")
            return
        new_mode = self._cycle_mode()
        pc.mode = new_mode
        labels = {
            PermissionMode.AUTO: "🔒 Auto mode: read-only разрешено, write/edit/bash спрашиваем",
            PermissionMode.MANUAL: "🔒 Manual mode: каждое действие спрашиваем",
            PermissionMode.PLAN: "🔒 Plan mode: только чтение + запись plan file",
            PermissionMode.ACCEPT_ALL: "🔨 Accept-all: всё разрешено",
        }
        self.ui.print_system(labels.get(new_mode, f"Режим: {new_mode.value}"))

    def _handle_chat(self) -> None:
        """Переключить в auto mode (бывший chat mode)."""
        pc = self.tool_registry.permission_checker
        if pc:
            pc.mode = PermissionMode.AUTO
        self.ui.print_system("🔒 Auto mode: read-only разрешено, write/edit/bash спрашиваем")

    def _handle_build(self) -> None:
        """Переключить в accept-all mode (бывший build mode)."""
        pc = self.tool_registry.permission_checker
        if pc:
            pc.mode = PermissionMode.ACCEPT_ALL
        msg = "🔨 Accept-all: всё разрешено"
        if self.config.build.enabled and self.config.build.command:
            msg += f" (+ сборка: {self.config.build.command})"
        self.ui.print_system(msg)

    # ------------------------------------------------------------------ #
    # Hook info (/hook)
    # ------------------------------------------------------------------ #

    def _handle_hook(self, args: list[str]) -> None:
        """Показать/управлять хуками."""
        hooks = self.config.hooks
        if len(args) == 1:
            # Показать все хуки
            if not hooks.pre_tool_use and not hooks.post_tool_use:
                self.ui.print_system(
                    "Нет настроенных хуков. Добавь их в ~/.config/my-code/config.yaml"
                )
                return

            table = Table(title="⚡ Hooks", show_header=True, header_style="bold cyan")
            table.add_column("Тип", style="green")
            table.add_column("Matcher", style="yellow")
            table.add_column("Команда", style="white")

            for h in hooks.pre_tool_use:
                block = "⛔" if h.blocking else "  "
                table.add_row(f"Pre {block}", h.matcher, h.command[:60])
            for h in hooks.post_tool_use:
                table.add_row("Post  ", h.matcher, h.command[:60])

            self.ui.console.print(table)
            self.ui.console.print()
        else:
            self.ui.print_error(
                "Форматы: /hook — показать хуки. Редактирование через config.yaml"
            )

    # ------------------------------------------------------------------ #
    # Compact (/compact)
    # ------------------------------------------------------------------ #

    def _handle_compact(self, messages: list) -> str | None:
        """Обработать /compact — ручная компактизация контекста."""
        from my_code.agent.compaction import maybe_compact, estimate_tokens

        before_count = len(messages)
        before_tokens = estimate_tokens(messages)

        model_name = getattr(self.config.agent, "model", "unknown")

        result = maybe_compact(messages, model_name=model_name)

        after_count = len(messages)
        after_tokens = estimate_tokens(messages)

        if result:
            saved = before_tokens - after_tokens
            self.ui.print_system(
                f"🌀 Контекст сжат: {before_count} → {after_count} сообщений, "
                f"~{before_tokens} → ~{after_tokens} токенов "
                f"(сэкономлено ~{saved} токенов)"
            )
        else:
            self.ui.print_system(
                f"📏 Компактизация не требуется: "
                f"{before_count} сообщений, ~{before_tokens} токенов "
                f"(ниже порога 75%)"
            )
        return None

    # ------------------------------------------------------------------ #
    # Авто-показ последнего diff
    # ------------------------------------------------------------------ #

    def auto_show_diffs(self) -> None:
        """Автоматически показать последний diff (если включено в конфиге)."""
        diffs = self.diff_tracker.get_session_diffs()
        if not diffs:
            return

        last_diff = diffs[-1]
        panel_text = self.diff_tracker.format_diff_panel(last_diff)

        self.ui.print_auto_diff_panel(
            diff_text=last_diff.diff_text or "",
            file_path=last_diff.file_path,
            formatted_panel=panel_text,
        )
