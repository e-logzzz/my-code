"""Configuration management for my-code.

Порядок применения настроек (от низшего приоритета к высшему):
1. YAML-файл конфигурации (~/.config/my-code/config.yaml)
2. Переменные окружения (MY_CODE_*)
3. Аргументы командной строки
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field

# Типы поддерживаемых провайдеров
ProviderName = Literal["openai", "anthropic", "ollama", "openrouter"]

DEFAULT_CONFIG_DIR = Path.home() / ".config" / "my-code"
DEFAULT_CONFIG_FILE = DEFAULT_CONFIG_DIR / "config.yaml"


class LLMConfig(BaseModel):
    """Настройки LLM-провайдера."""

    provider: ProviderName = Field(
        default="ollama",
        description="Провайдер LLM (ollama, openai, anthropic, openrouter)",
    )
    model: str = Field(
        default="qwen3.5:9b",
        description="Модель по умолчанию",
    )
    api_key: str | None = Field(
        default=None,
        description="API ключ (можно задать через переменную окружения)",
    )
    base_url: str | None = Field(
        default=None,
        description="Базовый URL для API (например, для OpenRouter или локального сервера)",
    )
    max_tokens: int = Field(
        default=4096,
        description="Максимальное количество токенов в ответе",
    )
    temperature: float = Field(
        default=0.7,
        description="Температура генерации (0.0 — 2.0)",
        ge=0.0,
        le=2.0,
    )


class UIConfig(BaseModel):
    """Настройки интерфейса."""

    syntax_highlight: bool = Field(default=True, description="Подсветка синтаксиса в выводе")
    show_tokens: bool = Field(default=False, description="Показывать количество токенов")
    compact_mode: bool = Field(default=False, description="Компактный режим (без лишних отступов)")


class FormatConfig(BaseModel):
    """Настройки авто-форматирования."""

    enabled: bool = Field(default=True, description="Включить авто-форматирование")
    ruff_enabled: bool = Field(default=True, description="Форматирование Python через ruff")
    ruff_args: str = Field(default="", description="Дополнительные аргументы ruff format")
    auto_format_on_write: bool = Field(default=True, description="Форматировать после write")
    auto_format_on_edit: bool = Field(default=True, description="Форматировать после edit")


class ProjectConfig(BaseModel):
    """Настройки контекста проекта."""

    enabled: bool = Field(default=True, description="Авто-загрузка MY_CODE.md")
    filename: str = Field(default="MY_CODE.md", description="Имя файла контекста")
    max_size: int = Field(default=10_000, description="Максимальный размер файла контекста (символов)")


class GitConfig(BaseModel):
    """Настройки git-интеграции."""

    enabled: bool = Field(default=True, description="Включить git-команды (/diff, /commit, /pr)")
    auto_summary: bool = Field(default=False, description="Показывать diff после изменений")


class Config(BaseModel):
    """Главная конфигурация my-code."""

    llm: LLMConfig = Field(default_factory=LLMConfig)
    ui: UIConfig = Field(default_factory=UIConfig)
    formatting: FormatConfig = Field(default_factory=FormatConfig)
    project: ProjectConfig = Field(default_factory=ProjectConfig)
    git: GitConfig = Field(default_factory=GitConfig)

    @classmethod
    def load(cls) -> "Config":
        """Загрузить конфигурацию из файла и переменных окружения."""
        config = cls()

        # 1. Загрузка из YAML файла
        if DEFAULT_CONFIG_FILE.exists():
            try:
                with open(DEFAULT_CONFIG_FILE) as f:
                    data = yaml.safe_load(f)
                if data:
                    config = cls.model_validate(data)
            except Exception as e:
                print(f"⚠️  Ошибка загрузки конфигурации {DEFAULT_CONFIG_FILE}: {e}")

        # 2. Переменные окружения (переопределяют YAML)
        env_overrides = {
            ("llm", "provider"): os.environ.get("MY_CODE_PROVIDER"),
            ("llm", "model"): os.environ.get("MY_CODE_MODEL"),
            ("llm", "api_key"): os.environ.get("MY_CODE_API_KEY"),
            ("llm", "base_url"): os.environ.get("MY_CODE_BASE_URL"),
            ("llm", "max_tokens"): os.environ.get("MY_CODE_MAX_TOKENS"),
            ("llm", "temperature"): os.environ.get("MY_CODE_TEMPERATURE"),
        }

        for (section, field), value in env_overrides.items():
            if value is not None:
                section_config = getattr(config, section)
                # Преобразование типов
                field_type = section_config.model_fields[field].annotation
                if field_type is int:
                    value = int(value)
                elif field_type is float:
                    value = float(value)
                elif field_type is bool:
                    value = value.lower() in ("true", "1", "yes")
                setattr(section_config, field, value)

        return config

    def save(self, path: Path | None = None) -> None:
        """Сохранить конфигурацию в YAML файл."""
        path = path or DEFAULT_CONFIG_FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            yaml.dump(self.model_dump(), f, default_flow_style=False)
        print(f"✅ Конфигурация сохранена в {path}")


def get_api_key(provider: ProviderName) -> str | None:
    """Получить API ключ для провайдера."""
    env_keys = {
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "openrouter": "OPENROUTER_API_KEY",
        "ollama": None,  # Ollama не требует ключа
    }
    key_name = env_keys.get(provider)
    if key_name:
        return os.environ.get(key_name)
    return None
