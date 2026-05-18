"""Minimal stub для tools.base — BaseTool, ToolResult.

Полноценная реализация будет в Go-ядре.
Здесь только для совместимости импортов в memory/skill/mcp.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolResult:
    """Результат выполнения инструмента."""

    tool_call_id: str = ""
    content: str = ""
    is_error: bool = False


class BaseTool:
    """Заглушка BaseTool. Реальная реализация в Go."""

    name: str = ""
    description: str = ""
    read_only: bool = True
    concurrent_safe: bool = False

    def __init__(self) -> None:
        pass

    def parameters(self) -> dict[str, Any]:
        return {"type": "object", "properties": {}}

    def execute(self, args: dict[str, Any]) -> ToolResult:
        return ToolResult(content="stub: not implemented in sidecar")
