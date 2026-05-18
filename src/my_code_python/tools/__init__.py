"""Minimal stub для tools — ToolRegistry.

Полноценная реализация будет в Go-ядре.
"""

from __future__ import annotations

from my_code_python.tools.base import BaseTool, ToolResult


class ToolRegistry:
    """Заглушка ToolRegistry. Реальная реализация в Go."""

    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> BaseTool | None:
        return self._tools.get(name)

    def execute(self, tool_call: object) -> ToolResult:
        return ToolResult(content="stub: not implemented in sidecar", is_error=True)


# Re-export для обратной совместимости
__all__ = ["BaseTool", "ToolResult", "ToolRegistry"]
