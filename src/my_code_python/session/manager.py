"""Session Manager — управление сохранением сессий.

Содержит SessionManager для:
- Автосохранения сессии через SessionHistory
- Экспорта истории в JSON-файл

Вынесен из ChatSession при декомпозиции God-класса.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from my_code_python.config import Config
from my_code_python.llm import LLMMessage


class SessionManager:
    """Управление сохранением и экспортом сессий."""

    def __init__(self, config: Config) -> None:
        self.config = config

    def auto_restore(self, messages: list, sid: str | None) -> str | None:
        """Авто-восстановление последней сессии для текущего проекта.

        Args:
            messages: Список сообщений (мутируется — добавляются загруженные).
            sid: Текущий ID сессии.

        Returns:
            ID восстановленной сессии или sid.
        """
        from my_code_python.session_history import SessionHistory

        history = SessionHistory()
        sessions = history.list_sessions(limit=1)
        if sessions:
            loaded = history.load_session(sessions[0].session_id)
            if loaded:
                # Сохраняем system prompt
                system = (
                    messages[0] if messages and messages[0].role == "system" else None
                )
                messages.clear()
                if system:
                    messages.append(system)
                messages.extend(loaded)
                return sessions[0].session_id
        return sid

    def auto_save_session(
        self,
        messages: list[LLMMessage],
        session_id: str | None = None,
        console_print: Any = None,
    ) -> str | None:
        """Автоматически сохранить сессию при завершении.

        Args:
            messages: Список сообщений сессии.
            session_id: Текущий ID сессии (если есть).
            console_print: Функция console.print (для вывода статуса).

        Returns:
            Новый session_id или None.
        """
        if len(messages) <= 1:
            return None  # Только system prompt — нечего сохранять

        try:
from my_code_python.session.history import SessionHistory

            history = SessionHistory()
            sid = history.save_session(
                messages=messages,
                model=self.config.llm.model,
                provider=self.config.llm.provider,
                session_id=session_id,
            )
            if sid and console_print is not None:
                console_print(f"\n  [dim]💾 Сессия сохранена: {sid}[/]")

            # Trigger consolidation check after session save
            if sid:
                self._maybe_consolidate(messages, sid, console_print)

            return sid
        except Exception as e:
            if console_print is not None:
                console_print(f"\n  [dim]⚠️ Не удалось сохранить сессию: {e}[/]")
            return None

    def _maybe_consolidate(
        self,
        messages: list[LLMMessage],
        session_id: str,
        console_print: Any = None,
    ) -> None:
        """Проверить, нужна ли консолидация, и запустить если да.

        Запускается после сохранения сессии. Использует MemoryConsolidator,
        чтобы проверить условия (время, количество сообщений, новые сессии).
        """
        # Only if memory consolidation is enabled
        if not getattr(self.config.memory, "consolidation_enabled", False):
            return

        try:
            from my_code_python.memory.consolidator import MemoryConsolidator

            consolidator = MemoryConsolidator.from_config(self.config.memory)

            # Check if consolidation is needed
            if consolidator.suggest_consolidation(
                current_message_count=len(messages)
            ):
                if console_print is not None:
                    console_print(
                        "\n  [dim]🧠 Consolidating memories...[/]"
                    )
                result = consolidator.consolidate()
                if console_print is not None:
                    summary_lines = result.summary.split("\n")
                    for line in summary_lines[:3]:
                        if line.strip():
                            console_print(f"  [dim]{line}[/]")
        except Exception as e:
            # Best-effort: don't fail the session save
            if console_print is not None:
                console_print(
                    f"\n  [dim]⚠️ Consolidation check failed: {e}[/]"
                )

    def save_history_to_file(self, messages: list[LLMMessage]) -> str:
        """Сохранить историю чата в JSON-файл.

        Args:
            messages: Список сообщений для экспорта.

        Returns:
            Имя созданного файла.
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"chat_history_{timestamp}.json"
        filepath = Path.cwd() / filename

        history_data: list[dict[str, Any]] = []
        for msg in messages:
            entry: dict[str, Any] = {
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

        return filename


def list_sessions(
    project_name: str | None = None,
    base_dir: str | Path | None = None,
) -> list[tuple[str, str, str]]:
    """Получить список сохранённых сессий.

    Args:
        project_name: Имя проекта для фильтрации.
        base_dir: Директория с историей.

    Returns:
        Список кортежей (session_id, date, preview).
    """
    from my_code_python.session_history import SessionHistory

    history = SessionHistory()
    # Примечание: base_dir пока не поддерживается SessionHistory
    sessions = history.list_sessions(limit=20)

    result = []
    for s in sessions:
        created = s.created_at[:19] if s.created_at else "?"
        preview = s.preview or ""
        result.append((s.session_id, created, preview))
    return result


def restore_session(
    messages: list[LLMMessage],
    session_id: str,
    project_name: str | None = None,
    base_dir: str | Path | None = None,
) -> bool:
    """Восстановить сессию по ID.

    Args:
        messages: Список сообщений (мутируется).
        session_id: ID сессии для восстановления.
        project_name: Имя проекта.
        base_dir: Директория с историей.

    Returns:
        True если сессия восстановлена, False если не найдена.
    """
    from my_code_python.session_history import SessionHistory

    history = SessionHistory()
    # Примечание: base_dir пока не поддерживается SessionHistory
    loaded = history.load_session(session_id)

    if loaded is None:
        return False

    # Сохраняем system prompt
    system_msg = messages[0] if messages and messages[0].role == "system" else None
    messages.clear()
    if system_msg:
        messages.append(system_msg)
    messages.extend(loaded)

    return True
