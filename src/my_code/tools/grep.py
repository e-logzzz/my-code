"""Grep tool — поиск содержимого в файлах по regex.

Аналог поиска по содержимому в Claude Code.
"""

from __future__ import annotations

import re
from pathlib import Path

from my_code.tools.base import BaseTool, ToolResult


class GrepTool(BaseTool):
    """Инструмент для поиска содержимого в файлах."""

    @property
    def name(self) -> str:
        return "grep"

    @property
    def description(self) -> str:
        return (
            "Искать текст в файлах по регулярному выражению. "
            "Поддерживает фильтрацию по include (какие файлы искать) "
            "и exclude (какие исключить). "
            "Результаты: file:line:content. "
            "Максимум 50 результатов."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "pattern": {
                    "type": "string",
                    "description": "Регулярное выражение для поиска",
                },
                "include": {
                    "type": "string",
                    "description": "Glob pattern для включения файлов (например, '*.py', 'src/**/*.ts')",
                    "default": "*",
                },
                "path": {
                    "type": "string",
                    "description": "Директория для поиска (по умолчанию рабочая)",
                    "default": ".",
                },
            },
            "required": ["pattern"],
        }

    @property
    def read_only(self) -> bool:
        return True

    @property
    def concurrent_safe(self) -> bool:
        return True

    @property
    def cacheable(self) -> bool:
        return True

    def execute(self, pattern: str, include: str = "*", path: str = ".") -> ToolResult:
        """Выполнить поиск по содержимому."""
        search_path = Path(path).resolve()
        cwd = Path.cwd().resolve()

        try:
            search_path.relative_to(cwd)
        except ValueError:
            return ToolResult(
                tool_call_id="grep",
                content=f"❌ Путь '{path}' вне рабочей директории",
                is_error=True,
            )

        if not search_path.exists():
            return ToolResult(
                tool_call_id="grep",
                content=f"❌ Директория не найдена: {path}",
                is_error=True,
            )

        try:
            regex = re.compile(pattern, re.IGNORECASE)
        except re.error as e:
            return ToolResult(
                tool_call_id="grep",
                content=f"❌ Ошибка в регулярном выражении: {e}",
                is_error=True,
            )

        results = []
        MAX_RESULTS = 50
        # Максимальный размер файла для поиска (1MB)
        MAX_FILE_SIZE = 1024 * 1024

        try:
            # Собираем файлы
            files_to_search = []
            include_pattern = include

            for p in (
                search_path.rglob(include_pattern)
                if "**" in include_pattern
                else search_path.glob(include_pattern)
            ):
                if p.is_file() and p.stat().st_size <= MAX_FILE_SIZE:
                    # Исключаем бинарные файлы и .git
                    if ".git" in p.parts:
                        continue
                    try:
                        # Проверка: текстовый ли файл
                        with open(p, "rb") as f:
                            chunk = f.read(1024)
                            if b"\x00" in chunk:  # бинарный
                                continue
                    except Exception:
                        continue
                    files_to_search.append(p)

            for file_path in files_to_search:
                if len(results) >= MAX_RESULTS:
                    break

                try:
                    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                        for line_num, line in enumerate(f, 1):
                            if regex.search(line):
                                try:
                                    rel_path = str(file_path.relative_to(cwd))
                                except ValueError:
                                    rel_path = str(file_path)

                                line_stripped = line.rstrip("\n\r")
                                results.append(f"{rel_path}:{line_num}:{line_stripped}")

                                if len(results) >= MAX_RESULTS:
                                    break
                except Exception:
                    continue

            if not results:
                return ToolResult(
                    tool_call_id="grep",
                    content=f"Ничего не найдено по pattern '{pattern}' в '{include}'",
                )

            result = (
                f"Результаты поиска '{pattern}' в '{include}':\n"
                f"(показано {len(results)} из {len(results)})\n\n" + "\n".join(results)
            )

            return ToolResult(
                tool_call_id="grep",
                content=result,
            )

        except Exception as e:
            return ToolResult(
                tool_call_id="grep",
                content=f"❌ Ошибка поиска: {e}",
                is_error=True,
            )
