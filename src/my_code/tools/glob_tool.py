"""Glob tool — поиск файлов по glob pattern.

Аналог поиска файлов в Claude Code. Использует шаблоны для нахождения файлов.
"""

from __future__ import annotations

import glob as glob_module
from pathlib import Path

from my_code.tools.base import BaseTool, ToolResult


class GlobTool(BaseTool):
    """Инструмент для поиска файлов по glob pattern."""

    @property
    def name(self) -> str:
        return "glob"

    @property
    def description(self) -> str:
        return (
            "Найти файлы по glob pattern. Поддерживает рекурсивный поиск (**). "
            "Примеры: '**/*.py' (все Python файлы), 'src/**/*.ts' (все TS в src/), "
            "'*.toml' (файлы в корне). "
            "Результаты ограничены 100 файлами."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "pattern": {
                    "type": "string",
                    "description": "Glob pattern для поиска (например, '**/*.py')",
                },
                "path": {
                    "type": "string",
                    "description": "Директория для поиска (по умолчанию рабочая директория)",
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

    def execute(self, pattern: str, path: str = ".") -> ToolResult:
        """Найти файлы по glob pattern."""
        search_path = Path(path).resolve()
        cwd = Path.cwd().resolve()

        # Проверка безопасности пути
        try:
            search_path.relative_to(cwd)
        except ValueError:
            return ToolResult(
                tool_call_id="glob",
                content=f"❌ Путь '{path}' вне рабочей директории",
                is_error=True,
            )

        if not search_path.exists() or not search_path.is_dir():
            return ToolResult(
                tool_call_id="glob",
                content=f"❌ Директория не найдена: {path}",
                is_error=True,
            )

        try:
            # Используем pathlib для glob
            # Сначала pathlib, затем fallback на стандартный glob
            matches = []
            for p in (
                search_path.rglob(pattern)
                if "**" in pattern
                else search_path.glob(pattern)
            ):
                if p.is_file():
                    try:
                        rel_path = p.relative_to(cwd)
                        matches.append(str(rel_path))
                    except ValueError:
                        continue

            # Если ничего не найдено, пробуем стандартный glob
            if not matches:
                matches = glob_module.glob(
                    str(search_path / pattern),
                    recursive=True,
                )
                # Делаем пути относительными
                matches = [
                    str(Path(m).relative_to(cwd)) for m in matches if Path(m).is_file()
                ]

            # Сортируем
            matches.sort()

            # Ограничиваем количество
            MAX_RESULTS = 100
            if len(matches) > MAX_RESULTS:
                summary = (
                    f"Найдено {len(matches)} файлов по pattern '{pattern}'.\n"
                    f"Показаны первые {MAX_RESULTS}:\n"
                )
                matches = matches[:MAX_RESULTS]
            else:
                summary = f"Найдено {len(matches)} файлов по pattern '{pattern}':\n"

            if not matches:
                return ToolResult(
                    tool_call_id="glob",
                    content=f"Файлы по pattern '{pattern}' не найдены",
                )

            result = summary + "\n".join(matches)
            return ToolResult(
                tool_call_id="glob",
                content=result,
            )

        except Exception as e:
            return ToolResult(
                tool_call_id="glob",
                content=f"❌ Ошибка поиска: {e}",
                is_error=True,
            )
