"""Minimal stub для agent — AgentLoop.

Полноценная реализация будет в Go-ядре.
"""

from __future__ import annotations

from typing import Any


class AgentLoop:
    """Заглушка AgentLoop. Реальная реализация в Go."""

    def __init__(self, **kwargs: Any) -> None:
        pass

    async def run(self, **kwargs: Any) -> Any:
        return None
