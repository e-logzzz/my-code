"""Tool context — unified context object for tool execution.

Inspired by Claude Code's ToolUseContext pattern.
Provides abort signals, file state cache, messages, and options.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional


@dataclass
class ToolContext:
    """Контекст выполнения инструмента.

    Передаётся в каждый вызов инструмента, предоставляя:
    - Сигнал отмены (abort_requested)
    - Кэш состояния файлов (FileStateCache)
    - Текущие сообщения
    - Опции выполнения
    """

    # Сигнал отмены — устанавливается в True для прерывания выполнения
    abort_requested: bool = False

    # Текущие сообщения в сессии (только для чтения)
    messages: list = field(default_factory=list)

    # Путь к рабочей директории
    cwd: str = ""

    # Дополнительные опции
    options: dict = field(default_factory=dict)

    # Коллбэк для обновления прогресса в UI
    on_progress: Optional[Callable[[str, Any], None]] = None

    @property
    def project_root(self) -> str:
        """Корень проекта (из options)."""
        return self.options.get("project_root", self.cwd)

    def abort(self) -> None:
        """Запросить отмену выполнения."""
        self.abort_requested = True

    def report_progress(self, event_type: str, data: Any) -> None:
        """Сообщить о прогрессе выполнения."""
        if self.on_progress:
            self.on_progress(event_type, data)
