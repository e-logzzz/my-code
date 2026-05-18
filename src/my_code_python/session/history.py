"""Session History — сохранение и поиск истории сессий.

Автоматически сохраняет каждую сессию в ~/.my-code/projects/<project>/sessions/.
Позволяет искать по содержимому и загружать предыдущие сессии.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from my_code_python.llm import LLMMessage

# Директория для хранения сессий (по умолчанию; может быть переопределён в тестах)
SESSIONS_DIR = Path.home() / ".cache" / "my-code" / "sessions"

# Путь по умолчанию для проектных сессий (замена старому SESSIONS_DIR)
_DEFAULT_SESSIONS_DIR = Path.home() / ".cache" / "my-code" / "sessions"

# Максимум сессий для авт-очистки
MAX_SESSIONS = 100

# Сколько дней хранить сессии
SESSION_TTL_DAYS = 30


@dataclass
class SessionRecord:
    """Мета-информация о сессии."""

    session_id: str
    created_at: str
    message_count: int
    model: str
    provider: str
    preview: str = ""
    tags: list[str] = field(default_factory=list)
    title: str = ""


class SessionHistory:
    """Менеджер истории сессий."""

    def __init__(self) -> None:
        self._project = Path.cwd().name

    def set_project(self, name: str) -> None:
        """Установить имя проекта для хранения сессий."""
        self._project = name

    def sessions_dir(self) -> Path:
        """Директория с сессиями для текущего проекта (создаёт, если нет).

        Если SESSIONS_DIR был переопределён (например, в тестах), использует его.
        Иначе — проектный путь: ~/.my-code/projects/<project>/sessions/.
        """
        # Если SESSIONS_DIR переопределён через monkeypatch (тесты), используем его
        import my_code_python.session.history as _sh_mod
        if _sh_mod.SESSIONS_DIR != _DEFAULT_SESSIONS_DIR:
            _sh_mod.SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
            return _sh_mod.SESSIONS_DIR

        # Новое поведение: проектный путь
        path = Path.home() / ".my-code" / "projects" / self._project / "sessions"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @staticmethod
    def generate_id() -> str:
        """Сгенерировать ID сессии на основе времени (с микросекундами)."""
        return datetime.now().strftime("%Y%m%d_%H%M%S_%f")

    def save_session(
        self,
        messages: list[LLMMessage],
        model: str,
        provider: str,
        session_id: str | None = None,
    ) -> str:
        """Сохранить сессию в файл.

        Args:
            messages: Список сообщений сессии
            model: Название модели
            provider: Провайдер
            session_id: ID сессии (если None — генерируется)

        Returns:
            ID сохранённой сессии
        """
        if not messages:
            return ""

        sid = session_id or self.generate_id()
        session_dir = self.sessions_dir()

        # Извлекаем первое user-сообщение для preview
        preview = ""
        for msg in messages:
            if msg.role == "user" and msg.content:
                preview = msg.content[:200]
                break

        # Формируем данные для сохранения
        serialized = []
        for msg in messages:
            entry: dict[str, Any] = {
                "role": msg.role,
                "content": msg.content,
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
            serialized.append(entry)

        data = {
            "session_id": sid,
            "created_at": datetime.now().isoformat(),
            "model": model,
            "provider": provider,
            "preview": preview,
            "message_count": len(messages),
            "messages": serialized,
        }

        # Сохраняем
        filepath = session_dir / f"{sid}.json"
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        # Авто-очистка старых сессий
        self._cleanup()

        return sid

    def list_sessions(self, limit: int = 20) -> list[SessionRecord]:
        """Список последних сессий (по дате изменения).

        Args:
            limit: Максимум записей

        Returns:
            Список SessionRecord, отсортированных по дате (новые первые)
        """
        session_dir = self.sessions_dir()
        if not session_dir.exists():
            return []

        sessions: list[SessionRecord] = []

        for f in sorted(session_dir.glob("*.json"), key=os.path.getmtime, reverse=True):
            if len(sessions) >= limit:
                break
            try:
                with open(f, encoding="utf-8") as fh:
                    data = json.load(fh)
                sessions.append(
                    SessionRecord(
                        session_id=data.get("session_id", f.stem),
                        created_at=data.get("created_at", ""),
                        message_count=data.get("message_count", 0),
                        model=data.get("model", ""),
                        provider=data.get("provider", ""),
                        preview=data.get("preview", ""),
                        title=data.get("title", ""),
                    )
                )
            except (json.JSONDecodeError, OSError):
                continue

        return sessions

    def load_session(self, session_id: str) -> list[LLMMessage] | None:
        """Загрузить сообщения сессии.

        Args:
            session_id: ID сессии

        Returns:
            Список LLMMessage или None если не найдена
        """
        filepath = self.sessions_dir() / f"{session_id}.json"
        if not filepath.exists():
            return None

        try:
            with open(filepath, encoding="utf-8") as f:
                data = json.load(f)

            messages = []
            for msg in data.get("messages", []):
                llm_msg = LLMMessage(
                    role=msg.get("role", "user"),
                    content=msg.get("content", ""),
                )
                # Восстанавливаем tool_calls
                tool_calls_data = msg.get("tool_calls")
                if tool_calls_data:
                    from my_code_python.tools.types import ToolCall

                    llm_msg.tool_calls = [
                        ToolCall.from_openai(tc) for tc in tool_calls_data
                    ]

                if msg.get("tool_call_id"):
                    llm_msg.tool_call_id = msg["tool_call_id"]

                messages.append(llm_msg)

            return messages

        except (json.JSONDecodeError, OSError):
            return None

    def rename_session(self, session_id: str, title: str) -> bool:
        """Переименовать сессию — установить название (title).

        Args:
            session_id: ID сессии.
            title: Новое название сессии.

        Returns:
            True если переименовано, False если сессия не найдена.
        """
        filepath = self.sessions_dir() / f"{session_id}.json"
        if not filepath.exists():
            return False

        try:
            with open(filepath, encoding="utf-8") as f:
                data = json.load(f)

            data["title"] = title

            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

            return True
        except (json.JSONDecodeError, OSError):
            return False

    def search(self, query: str, limit: int = 10) -> list[SessionRecord]:
        """Поиск по содержимому сессий (grep).

        Args:
            query: Текст для поиска (регистронезависимый)
            limit: Максимум результатов

        Returns:
            Список SessionRecord, где найден query
        """
        session_dir = self.sessions_dir()
        if not session_dir.exists():
            return []

        query_lower = query.lower()
        results: list[SessionRecord] = []

        for f in sorted(session_dir.glob("*.json"), key=os.path.getmtime, reverse=True):
            if len(results) >= limit:
                break
            try:
                with open(f, encoding="utf-8") as fh:
                    content = fh.read()
                if query_lower in content.lower():
                    data = json.loads(content)
                    results.append(
                        SessionRecord(
                            session_id=data.get("session_id", f.stem),
                            created_at=data.get("created_at", ""),
                            message_count=data.get("message_count", 0),
                            model=data.get("model", ""),
                            provider=data.get("provider", ""),
                            preview=data.get("preview", ""),
                        )
                    )
            except (json.JSONDecodeError, OSError):
                continue

        return results

    def delete_session(self, session_id: str) -> bool:
        """Удалить сессию.

        Args:
            session_id: ID сессии

        Returns:
            True если удалена
        """
        filepath = self.sessions_dir() / f"{session_id}.json"
        if filepath.exists():
            filepath.unlink()
            return True
        return False

    def _cleanup(self) -> None:
        """Авто-очистка старых сессий.

        Удаляет сессии старше SESSION_TTL_DAYS.
        Если сессий больше MAX_SESSIONS — удаляет самые старые.
        """
        session_dir = self.sessions_dir()
        if not session_dir.exists():
            return

        now = datetime.now().timestamp()

        # Удаляем старые сессии
        for f in list(session_dir.glob("*.json")):
            try:
                mtime = os.path.getmtime(f)
                age_days = (now - mtime) / 86400
                if age_days > SESSION_TTL_DAYS:
                    f.unlink()
            except OSError:
                continue

        # Если всё ещё больше MAX_SESSIONS — удаляем самые старые
        files = sorted(session_dir.glob("*.json"), key=os.path.getmtime)
        while len(files) > MAX_SESSIONS:
            try:
                files[0].unlink()
                files = files[1:]
            except OSError:
                break

    # ------------------------------------------------------------------ #
    # Checkpoints
    # ------------------------------------------------------------------ #

    def save_checkpoint(self, file_path: str, content: str, session_id: str) -> str:
        """Сохранить снепшот файла перед изменением.

        Args:
            file_path: Путь к файлу.
            content: Содержимое файла.
            session_id: ID сессии.

        Returns:
            Путь к сохранённому чекпоинту.
        """
        checkpoints_dir = self.sessions_dir() / "checkpoints" / session_id
        checkpoints_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%H%M%S%f")
        safe_name = file_path.replace("/", "__").replace("\\", "__")
        cp_file = checkpoints_dir / f"{ts}_{safe_name}"
        cp_file.write_text(content, encoding="utf-8")
        return str(cp_file)

    def restore_checkpoint(self, checkpoint_path: str) -> str | None:
        """Восстановить файл из чекпоинта.

        Args:
            checkpoint_path: Путь к чекпоинту.

        Returns:
            Содержимое файла или None.
        """
        cp = Path(checkpoint_path)
        if cp.exists():
            return cp.read_text(encoding="utf-8")
        return None

    def list_checkpoints(self, session_id: str) -> list[str]:
        """Список чекпоинтов для сессии.

        Args:
            session_id: ID сессии.

        Returns:
            Список путей к чекпоинтам.
        """
        checkpoints_dir = self.sessions_dir() / "checkpoints" / session_id
        if checkpoints_dir.exists():
            return sorted(str(f) for f in sorted(checkpoints_dir.glob("*")))
        return []
