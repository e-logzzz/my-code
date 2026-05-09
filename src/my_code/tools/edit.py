"""Edit tool — точная замена текста в файлах.

Аналог edit из Claude Code. Выполняет поиск и замену exact string в файле.
Безопаснее write, так как не перезаписывает весь файл.
"""

from __future__ import annotations

from pathlib import Path

from my_code.tools.base import BaseTool, ToolResult
from my_code.tools.read import resolve_safe_path


class EditTool(BaseTool):
    """Инструмент для редактирования файлов (exact string replacement)."""

    @property
    def name(self) -> str:
        return "edit"

    @property
    def description(self) -> str:
        return (
            "Внести изменения в существующий файл. Находит указанный текст "
            "(old_string) и заменяет его на новый (new_string). "
            "Замена работает по exact match — найди уникальный контекст вокруг "
            "изменяемого участка для однозначного совпадения. "
            "Для создания новых файлов используй write."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "Путь к файлу относительно рабочей директории",
                },
                "old_string": {
                    "type": "string",
                    "description": "Текст, который нужно заменить (exact match, включая пробелы и отступы)",
                },
                "new_string": {
                    "type": "string",
                    "description": "Новый текст, который заменит old_string",
                },
            },
            "required": ["file_path", "old_string", "new_string"],
        }

    def execute(self, file_path: str, old_string: str, new_string: str) -> ToolResult:
        """Выполнить замену текста в файле."""
        safe_path = resolve_safe_path(file_path)
        if safe_path is None:
            return ToolResult(
                tool_call_id="edit",
                content=f"❌ Ошибка: путь '{file_path}' вне рабочей директории",
                is_error=True,
            )

        if not safe_path.exists():
            return ToolResult(
                tool_call_id="edit",
                content=f"❌ Файл не найден: {file_path}",
                is_error=True,
            )

        if not old_string:
            return ToolResult(
                tool_call_id="edit",
                content="❌ old_string не может быть пустым",
                is_error=True,
            )

        try:
            content = safe_path.read_text(encoding="utf-8")
        except Exception as e:
            return ToolResult(
                tool_call_id="edit",
                content=f"❌ Ошибка чтения файла: {e}",
                is_error=True,
            )

        if old_string not in content:
            return ToolResult(
                tool_call_id="edit",
                content=(
                    f"❌ Строка для замены не найдена в файле.\n"
                    f"Убедись, что old_string в точности (включая пробелы и "
                    f"отступы) соответствует тексту в файле.\n\n"
                    f"Искомый текст (первые 100 символов):\n{old_string[:100]}"
                ),
                is_error=True,
            )

        count = content.count(old_string)
        if count > 1:
            return ToolResult(
                tool_call_id="edit",
                content=(
                    f"❌ Найдено {count} совпадений. Укажи больше контекста "
                    f"в old_string для однозначного совпадения."
                ),
                is_error=True,
            )

        new_content = content.replace(old_string, new_string, 1)

        try:
            safe_path.write_text(new_content, encoding="utf-8")
        except Exception as e:
            return ToolResult(
                tool_call_id="edit",
                content=f"❌ Ошибка записи файла: {e}",
                is_error=True,
            )

        # Подсчитываем изменения
        old_lines = old_string.count("\n") + 1
        new_lines = new_string.count("\n") + 1
        diff = new_lines - old_lines

        return ToolResult(
            tool_call_id="edit",
            content=(
                f"✅ Файл изменён: {file_path}\n"
                f"   Заменено: {old_lines} строк(и) → {new_lines} строк(и) "
                f"({'+' if diff > 0 else ''}{diff} строк)"
            ),
        )
