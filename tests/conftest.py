"""Shared fixtures for tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from my_code.llm import OllamaProvider
from my_code.tools import (
    BashTool,
    EditTool,
    GlobTool,
    GrepTool,
    ReadTool,
    ThinkTool,
    ToolRegistry,
    WriteTool,
)


@pytest.fixture(scope="session")
def glm_provider() -> OllamaProvider:
    """Fixture: Ollama provider с glm-4.7-flash."""
    return OllamaProvider(
        model="glm-4.7-flash",
        base_url="http://127.0.0.1:11434/v1",
        max_tokens=4096,
        temperature=0.1,
    )


@pytest.fixture(scope="session")
def glm_provider_2() -> OllamaProvider:
    """Fixture: второй Ollama provider с glm-4.7-flash (альтернативная температура)."""
    return OllamaProvider(
        model="glm-4.7-flash",
        base_url="http://127.0.0.1:11434/v1",
        max_tokens=4096,
        temperature=0.3,
    )


@pytest.fixture
def tool_registry() -> ToolRegistry:
    """Fixture: реестр с 7 инструментами."""
    registry = ToolRegistry()
    registry.register(ThinkTool())
    registry.register(ReadTool())
    registry.register(WriteTool())
    registry.register(EditTool())
    registry.register(GlobTool())
    registry.register(GrepTool())
    registry.register(BashTool())
    return registry


@pytest.fixture
def test_dir(tmp_path: Path) -> Path:
    """Fixture: временная директория для тестов."""
    return tmp_path
