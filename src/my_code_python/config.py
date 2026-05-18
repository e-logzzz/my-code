"""Minimal Config stub for session modules.

Полноценный Config будет в Go-ядре (Viper).
Здесь только то, что нужно для сохранения сессий.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class MemoryConfig:
    consolidation_enabled: bool = False


@dataclass
class LLMConfig:
    provider: str = "ollama"
    model: str = "qwen3.5:9b"


@dataclass
class Config:
    """Минимальный конфиг для Python sidecar."""

    llm: LLMConfig = field(default_factory=LLMConfig)
    memory: MemoryConfig = field(default_factory=MemoryConfig)
