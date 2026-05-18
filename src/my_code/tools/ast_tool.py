"""AST Analyze Tool — инструмент для LLM для анализа Python кода.

Позволяет модели запрашивать структурированный анализ Python файлов:
функции, классы, импорты, cyclomatic complexity, проблемы.
"""

from __future__ import annotations

from pathlib import Path

from my_code.ast_analyzer import PythonASTAnalyzer
from my_code.tools.base import BaseTool, ToolResult


class AstAnalyzeTool(BaseTool):
    """Инструмент для AST-анализа Python файлов."""

    @property
    def name(self) -> str:
        return "ast_analyze"

    @property
    def description(self) -> str:
        return (
            "Проанализировать Python файл и получить его структуру: "
            "функции с аргументами, классы с методами, импорты, "
            "цикломатическую сложность, потенциальные проблемы. "
            "Полезно для рефакторинга, code review и понимания кода."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "Путь к .py файлу для анализа",
                },
            },
            "required": ["file_path"],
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

    def execute(self, file_path: str) -> ToolResult:
        """Выполнить AST-анализ файла."""
        path = Path(file_path)
        if not path.exists():
            return ToolResult(
                tool_call_id="ast_analyze",
                content=f"❌ Файл не найден: {file_path}",
                is_error=True,
            )
        if path.suffix != ".py":
            return ToolResult(
                tool_call_id="ast_analyze",
                content=f"❌ AST-анализ поддерживает только .py файлы: {file_path}",
                is_error=True,
            )

        analyzer = PythonASTAnalyzer()
        result = analyzer.analyze(file_path)

        if result.error:
            return ToolResult(
                tool_call_id="ast_analyze",
                content=f"❌ {result.error}",
                is_error=True,
            )

        text = analyzer.format_for_llm(result)
        return ToolResult(
            tool_call_id="ast_analyze",
            content=text,
        )
