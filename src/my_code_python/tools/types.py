"""Tool types — ToolCall, ToolCallFunction для сериализации/десериализации.

Перенесено из tools.py, который удалён для избежания конфликта
с пакетом tools/ (Python не может импортировать tools.base если есть tools.py).
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass


@dataclass
class ToolCallFunction:
    """Функция внутри tool_call."""

    name: str
    arguments: str  # JSON string


@dataclass
class ToolCall:
    """Вызов инструмента от LLM."""

    id: str
    type: str = "function"
    function: ToolCallFunction | None = None

    @classmethod
    def from_openai(cls, data: dict) -> ToolCall:
        """Создать из формата OpenAI API tool_calls."""
        func_data = data.get("function", {})
        raw_arguments = func_data.get("arguments", "{}")
        if not isinstance(raw_arguments, str):
            raw_arguments = json.dumps(raw_arguments)

        call_id = data.get("id", "")
        if not call_id:
            call_id = f"call_{uuid.uuid4().hex[:12]}"

        return cls(
            id=call_id,
            type=data.get("type", "function"),
            function=ToolCallFunction(
                name=func_data.get("name", ""),
                arguments=raw_arguments,
            ),
        )
