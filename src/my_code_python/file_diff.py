"""Diff Tracker — отслеживание изменений файлов в сессии.

Сохраняет снимки файлов до изменений (write/edit) и
позволяет просмотреть diff сделанных изменений.
"""

from __future__ import annotations

import difflib
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass
class FileSnapshot:
    """Снимок состояния файла до изменений."""

    path: Path
    content: str
    timestamp: float


@dataclass
class DiffRecord:
    """Запись об изменении файла."""

    file_path: str
    old_content: str
    new_content: str
    diff_text: str
    lines_changed: int
    tool_name: str  # "write" или "edit"
    timestamp: float


class DiffTracker:
    """Отслеживает изменения файлов внутри сессии."""

    def __init__(self):
        self._snapshots: dict[str, FileSnapshot] = {}
        self._diffs: list[DiffRecord] = []

    def snapshot_before(self, file_path: str) -> None:
        """Сохранить снимок файла до изменений.

        Вызывается перед write/edit инструментом.
        """
        path = Path(file_path)
        if path.exists():
            try:
                content = path.read_text(encoding="utf-8")
                self._snapshots[file_path] = FileSnapshot(
                    path=path,
                    content=content,
                    timestamp=time.time(),
                )
            except OSError:
                pass

    def record_change(
        self,
        file_path: str,
        new_content: str,
        tool_name: str,
    ) -> DiffRecord | None:
        """Записать diff после изменения файла.

        Args:
            file_path: Путь к изменённому файлу
            new_content: Новое содержимое
            tool_name: Имя инструмента ("write" или "edit")

        Returns:
            DiffRecord или None, если нет изменений
        """
        snapshot = self._snapshots.pop(file_path, None)
        old_content = snapshot.content if snapshot else ""

        if old_content == new_content:
            return None

        # Вычисляем diff
        old_lines = old_content.splitlines(keepends=True)
        new_lines = new_content.splitlines(keepends=True)
        diff_lines = list(
            difflib.unified_diff(
                old_lines,
                new_lines,
                fromfile=f"a/{file_path}",
                tofile=f"b/{file_path}",
            )
        )
        diff_text = "".join(diff_lines)

        # Считаем количество изменённых строк
        lines_changed = (
            sum(
                1 for line in diff_lines if line.startswith("+") or line.startswith("-")
            )
            - 2
        )  # минус заголовки a/ b/

        record = DiffRecord(
            file_path=file_path,
            old_content=old_content,
            new_content=new_content,
            diff_text=diff_text,
            lines_changed=max(0, lines_changed),
            tool_name=tool_name,
            timestamp=time.time(),
        )
        self._diffs.append(record)
        return record

    def get_session_diffs(self) -> list[DiffRecord]:
        """Все изменения за текущую сессию."""
        return self._diffs.copy()

    def format_diff_panel(self, diff: DiffRecord, max_lines: int = 50) -> str:
        """Форматировать diff для отображения.

        Args:
            diff: Запись об изменении
            max_lines: Максимум строк diff для показа

        Returns:
            Текст diff для панели
        """
        header = (
            f"📝 {diff.file_path} ({diff.tool_name})\n"
            f"   Изменено строк: {diff.lines_changed}\n"
        )

        if not diff.diff_text:
            return header + "   Новый файл"

        lines = diff.diff_text.split("\n")
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            lines.append(
                f"   ... и ещё {len(diff.diff_text.splitlines()) - max_lines} строк"
            )

        return header + "\n".join(lines)

    def clear(self) -> None:
        """Очистить историю diff-ов."""
        self._snapshots.clear()
        self._diffs.clear()
