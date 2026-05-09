"""Write tool — создание и перезапись файлов.

Аналог write из Claude Code. Создаёт новый файл или перезаписывает существующий.
Для изменений существующих файлов используй edit.
"""

from __future__ import annotations

from pathlib import Path

from my_code.tools.base import BaseTool, ToolResult
from my_code.tools.read import resolve_safe_path


class WriteTool(BaseTool):
    """Инструмент для создания/перезаписи файлов."""

    @property
    def name(self) -> str:
        return "write"

    @property
    def description(self) -> str:
        return (
            "Создать новый файл или полностью перезаписать существующий. "
            "Для внесения изменений в существующий файл используй edit. "
            "Если файл существует, он будет полностью перезаписан. "
            "Все необходимые директории будут созданы автоматически."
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
                "content": {
                    "type": "string",
                    "description": "Полное содержимое файла",
                },
            },
            "required": ["file_path", "content"],
        }

    def execute(self, file_path: str, content: str) -> ToolResult:
        """Записать файл."""
        safe_path = resolve_safe_path(file_path)
        if safe_path is None:
            return ToolResult(
                tool_call_id="write",
                content=f"❌ Ошибка: путь '{file_path}' вне рабочей директории",
                is_error=True,
            )

        try:
            # Создаём директории
            safe_path.parent.mkdir(parents=True, exist_ok=True)

            # Записываем файл
            safe_path.write_text(content, encoding="utf-8")

            size = len(content.encode("utf-8"))
            return ToolResult(
                tool_call_id="write",
                content=f"✅ Файл записан: {file_path} ({size} bytes, {len(content.splitlines())} строк)",
            )

        except Exception as e:
            return ToolResult(
                tool_call_id="write",
                content=f"❌ Ошибка записи файла: {e}",
                is_error=True,
            )
