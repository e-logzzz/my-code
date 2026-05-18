"""Stub for LLM types used by session modules.

Содержит только data classes, без LLM-провайдеров.
Полноценный LLM-слой будет в Go-ядре.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any


@dataclass
class LLMResponse:
    """Ответ от LLM (используется только как тип данных)."""

    content: str = ""
    model: str = ""
    provider: str = ""
    tool_calls: list[Any] | None = None
    usage: dict | None = None

    @property
    def has_tool_calls(self) -> bool:
        return bool(self.tool_calls)


@dataclass
class LLMMessage:
    """Сообщение в истории чата."""

    role: str  # "system", "user", "assistant", "tool"
    content: str = ""
    tool_calls: list[Any] | None = None
    tool_call_id: str | None = None
    name: str | None = None
