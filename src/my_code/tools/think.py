"""Think tool — внутренний монолог модели.

Позволяет LLM "подумать" перед тем, как действовать.
Не имеет сайд-эффектов, просто возвращает подтверждение.
"""

from __future__ import annotations

from my_code.tools.base import BaseTool, ToolResult


class ThinkTool(BaseTool):
    """Инструмент для внутреннего монолога модели."""

    @property
    def name(self) -> str:
        return "think"

    @property
    def description(self) -> str:
        return (
            "Используй этот инструмент, чтобы подумать перед тем, как действовать. "
            "Опиши свои рассуждения, план действий и ожидаемые результаты. "
            "Это безопасный инструмент без сайд-эффектов."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "thought": {
                    "type": "string",
                    "description": "Твои рассуждения, план действий и анализ.",
                }
            },
            "required": ["thought"],
        }

    @property
    def read_only(self) -> bool:
        return True

    @property
    def concurrent_safe(self) -> bool:
        return True

    @property
    def cacheable(self) -> bool:
        return False

    def execute(self, thought: str = "") -> ToolResult:
        """Выполнить thinking."""
        return ToolResult(
            tool_call_id="think",
            content=f"✅ Записано размышление ({len(thought)} символов)",
        )
