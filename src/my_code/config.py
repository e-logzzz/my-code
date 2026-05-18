"""Configuration for my-code.

Содержит:
- Config — главный класс конфигурации с YAML-загрузкой
- PermissionMode — режимы доступа (auto/accept-all/manual/plan)
- Вложенные конфиги: LLMConfig, UIConfig, AgentConfig, MemoryConfig, …
- Загрузка: YAML → ENV → CLI (приоритет возрастает)
"""

from __future__ import annotations

import enum
import logging
import os
from dataclasses import dataclass, field, fields, asdict
from pathlib import Path
from typing import Any, Optional

import yaml

from my_code.permissions import PermissionMode


logger = logging.getLogger(__name__)


# ============================================================================
# Helper: safe dict → dataclass (игнорирует неизвестные ключи)
# ============================================================================


def _from_dataclass(cls: type, data: dict[str, Any] | None = None) -> Any:
    """Создать dataclass из dict, игнорируя неизвестные ключи.

    Если data is None или пустой dict — возвращаются значения по умолчанию.
    Неизвестные поля логируются через warnings.
    """
    if not data:
        return cls()
    valid = {f.name for f in fields(cls)}
    filtered = {k: v for k, v in data.items() if k in valid}
    ignored = set(data.keys()) - valid
    if ignored:
        logger.warning(
            "Ignoring unknown fields for %s: %s", cls.__name__, sorted(ignored)
        )
    return cls(**filtered)


def _dataclass_to_dict(obj: Any) -> dict[str, Any]:
    """Конвертировать dataclass в dict с обработкой Enum → str."""
    raw = asdict(obj)
    return _enum_to_str(raw)


def _enum_to_str(value: Any) -> Any:
    """Рекурсивно конвертировать Enum → str для YAML-сериализации."""
    if isinstance(value, enum.Enum):
        return value.value
    if isinstance(value, dict):
        return {k: _enum_to_str(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_enum_to_str(v) for v in value]
    return value


# ============================================================================
# Nested config models (dataclass)
# ============================================================================


@dataclass
class LLMConfig:
    """Настройки LLM-провайдера."""

    provider: str = "ollama"
    model: str = "qwen3:14b"
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    max_tokens: int = 4096
    temperature: float = 0.1
    num_ctx: int = 4096
    num_gpu: int = -1
    num_thread: int = 4
    preload_model: bool = True
    main_gpu: int = -1

    def __post_init__(self) -> None:
        """Валидация полей."""
        if self.temperature < 0 or self.temperature > 2:
            raise ValueError(
                f"temperature must be between 0 and 2, got {self.temperature}"
            )


@dataclass
class UIConfig:
    """Настройки UI (подсветка, токены, компактный режим)."""

    syntax_highlight: bool = True
    show_tokens: bool = False
    compact_mode: bool = False


@dataclass
class FormattingConfig:
    """Настройки авто-форматирования."""

    enabled: bool = True
    ruff_enabled: bool = True
    ruff_args: str = ""
    auto_format_on_write: bool = True
    auto_format_on_edit: bool = True


@dataclass
class ProjectConfig:
    """Настройки проектного файла (MY_CODE.md)."""

    enabled: bool = True
    filename: str = "MY_CODE.md"
    max_size: int = 10_000


@dataclass
class GitConfig:
    """Настройки git-интеграции."""

    enabled: bool = True
    auto_summary: bool = False


@dataclass
class AgentConfig:
    """Настройки агента (автотесты, стриминг, раунды)."""

    auto_test: bool = True
    auto_test_command: str = "pytest {path} -x --timeout=30 2>&1 || true"
    stream_output: bool = False
    max_rounds: int = 20
    max_tools_per_round: int = 5


@dataclass
class PermissionsConfig:
    """Настройки разрешений для инструментов."""

    mode: PermissionMode = PermissionMode.AUTO
    rules: list = field(default_factory=list)

    def __post_init__(self) -> None:
        """Backward compat: старые значения chat/build → manual/accept-all."""
        if isinstance(self.mode, str):
            try:
                self.mode = PermissionMode(self.mode)
            except ValueError:
                _OLD_MAP = {
                    "chat": PermissionMode.MANUAL,
                    "build": PermissionMode.ACCEPT_ALL,
                }
                self.mode = _OLD_MAP.get(self.mode, PermissionMode.AUTO)


@dataclass
class BuildConfig:
    """Настройки сборки проекта."""

    enabled: bool = False
    command: str = ""
    timeout: int = 120


@dataclass
class HookConfig:
    """Один хук (pre/post tool use)."""

    matcher: str = ""
    command: str = ""
    blocking: bool = False


@dataclass
class HooksConfig:
    """Настройки хуков (до и после вызова инструментов)."""

    pre_tool_use: list[HookConfig] = field(default_factory=list)
    post_tool_use: list[HookConfig] = field(default_factory=list)


# ============================================================================
# New config sections
# ============================================================================


@dataclass
class MemoryConfig:
    """Настройки управления памятью/контекстом."""

    enabled: bool = False
    provider: str = "file"
    max_context_size: int = 2000

    # Consolidation (Dream system)
    consolidation_enabled: bool = True
    consolidation_min_hours: int = 24  # Min hours between full consolidation runs
    consolidation_min_sessions: int = 5  # Min new sessions to trigger consolidation
    consolidation_min_messages: int = 20  # New messages threshold for auto-suggest
    consolidation_max_candidates: int = 10  # Max candidates per session scan
    prune_max_age_days: int = 90  # Max age for pruning old memories
    prune_auto: bool = True  # Auto-prune during consolidation


@dataclass
class SkillsConfig:
    """Настройки кастомных скиллов."""

    enabled: bool = False
    user_dir: str = "~/.my-code/skills"
    project_dir: str = ".my-code/skills"


@dataclass
class SubAgentConfig:
    """Настройки саб-агентов (делегирование задач)."""

    enabled: bool = False
    max_concurrent: int = 5
    max_depth: int = 3
    worktree_isolation: bool = False


# ============================================================================
# Main Config
# ============================================================================

# Путь к файлу конфигурации по умолчанию (можно переопределить в тестах)
DEFAULT_CONFIG_FILE: Path | None = None


class Config:
    """Главная конфигурация my-code. Загружается из YAML + env + CLI.

    Приоритет (от низкого к высокому):
        YAML-файл < переменные окружения MY_CODE_* < аргументы CLI
    """

    def __init__(self, **kwargs: Any) -> None:
        # Вложенные конфиги — безопасно извлекаем dict-секции
        self.llm: LLMConfig = _from_dataclass(LLMConfig, kwargs.pop("llm", None))
        self.ui: UIConfig = _from_dataclass(UIConfig, kwargs.pop("ui", None))
        self.formatting: FormattingConfig = _from_dataclass(
            FormattingConfig, kwargs.pop("formatting", None)
        )
        self.project: ProjectConfig = _from_dataclass(
            ProjectConfig, kwargs.pop("project", None)
        )
        self.git: GitConfig = _from_dataclass(GitConfig, kwargs.pop("git", None))
        self.agent: AgentConfig = _from_dataclass(
            AgentConfig, kwargs.pop("agent", None)
        )
        self.permissions: PermissionsConfig = _from_dataclass(
            PermissionsConfig, kwargs.pop("permissions", None)
        )
        self.build: BuildConfig = _from_dataclass(
            BuildConfig, kwargs.pop("build", None)
        )
        # Новые секции
        self.memory: MemoryConfig = _from_dataclass(
            MemoryConfig, kwargs.pop("memory", None)
        )
        self.skills: SkillsConfig = _from_dataclass(
            SkillsConfig, kwargs.pop("skills", None)
        )
        self.subagent: SubAgentConfig = _from_dataclass(
            SubAgentConfig, kwargs.pop("subagent", None)
        )

        # Hooks (специальная обработка)
        hooks_data = kwargs.pop("hooks", None) or {}
        if not isinstance(hooks_data, dict):
            hooks_data = {}
        raw_pre = hooks_data.pop("pre_tool_use", []) or []
        raw_post = hooks_data.pop("post_tool_use", []) or []
        pre_tool_use = [_from_dataclass(HookConfig, h) for h in raw_pre]
        post_tool_use = [_from_dataclass(HookConfig, h) for h in raw_post]
        self.hooks = HooksConfig(pre_tool_use=pre_tool_use, post_tool_use=post_tool_use)

        # Прямые атрибуты для HookManager (совместимость)
        self.pre_tool_use: list[HookConfig] = self.hooks.pre_tool_use
        self.post_tool_use: list[HookConfig] = self.hooks.post_tool_use

        # Лог предупреждение о неизвестных секциях
        if kwargs:
            logger.warning("Ignoring unknown config sections: %s", set(kwargs.keys()))

    # ------------------------------------------------------------------ #
    # Factory methods
    # ------------------------------------------------------------------ #

    @classmethod
    def from_yaml(cls, path: str | Path | None = None) -> Config:
        """Загрузить конфиг из YAML-файла.

        Если файл не найден — возвращается конфиг по умолчанию.
        """
        path = path or _resolve_config_path()
        if path and Path(path).exists():
            try:
                with open(path, encoding="utf-8") as f:
                    raw = yaml.safe_load(f) or {}
            except (yaml.YAMLError, OSError) as exc:
                logger.warning("Failed to load config from %s: %s", path, exc)
                raw = {}
        else:
            raw = {}
        return cls(**raw)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Config:
        """Создать Config из dict (для тестов)."""
        return cls(**data)

    @classmethod
    def load(cls, path: str | Path | None = None) -> Config:
        """Загрузить конфиг из YAML-файла + переменные окружения.

        Приоритет: YAML < env.
        Для override через CLI вызывайте merge_cli() отдельно.
        """
        config = cls.from_yaml(path)
        config.merge_env()
        return config

    @classmethod
    def default(cls) -> Config:
        """Конфиг со значениями по умолчанию (без YAML, без env)."""
        return cls()

    @classmethod
    def model_validate(cls, data: dict[str, Any]) -> Config:
        """Псевдоним from_dict для обратной совместимости с pydantic-стилем."""
        return cls.from_dict(data)

    # ------------------------------------------------------------------ #
    # Merge: ENV
    # ------------------------------------------------------------------ #

    def merge_env(self) -> None:
        """Переопределить секции из MY_CODE_* переменных окружения.

        Поддерживаемые переменные (все маппятся в llm секцию):
            MY_CODE_PROVIDER, MY_CODE_MODEL, MY_CODE_API_KEY,
            MY_CODE_BASE_URL, MY_CODE_MAX_TOKENS, MY_CODE_TEMPERATURE
        """
        llm = self.llm

        provider = os.environ.get("MY_CODE_PROVIDER")
        if provider is not None:
            llm.provider = provider

        model = os.environ.get("MY_CODE_MODEL")
        if model is not None:
            llm.model = model

        api_key = os.environ.get("MY_CODE_API_KEY")
        if api_key is not None:
            llm.api_key = api_key

        base_url = os.environ.get("MY_CODE_BASE_URL")
        if base_url is not None:
            llm.base_url = base_url

        max_tokens_str = os.environ.get("MY_CODE_MAX_TOKENS")
        if max_tokens_str is not None:
            try:
                llm.max_tokens = int(max_tokens_str)
            except (ValueError, TypeError):
                logger.warning("Invalid MY_CODE_MAX_TOKENS value: %r", max_tokens_str)

        temperature_str = os.environ.get("MY_CODE_TEMPERATURE")
        if temperature_str is not None:
            try:
                llm.temperature = float(temperature_str)
            except (ValueError, TypeError):
                logger.warning("Invalid MY_CODE_TEMPERATURE value: %r", temperature_str)

    # ------------------------------------------------------------------ #
    # Merge: CLI
    # ------------------------------------------------------------------ #

    def merge_cli(self, args: Any) -> None:
        """Переопределить конфиг из argparse Namespace.

        Вызывается после merge_env(), имеет наивысший приоритет.
        """
        # LLM args
        llm = self.llm
        for cli_attr, target_attr in [
            ("provider", "provider"),
            ("model", "model"),
            ("api_key", "api_key"),
            ("base_url", "base_url"),
            ("max_tokens", "max_tokens"),
            ("temperature", "temperature"),
        ]:
            value = getattr(args, cli_attr, None)
            if value is not None:
                setattr(llm, target_attr, value)

        # UI args
        if getattr(args, "no_syntax", False):
            self.ui.syntax_highlight = False
        if getattr(args, "show_tokens", False):
            self.ui.show_tokens = True
        if getattr(args, "compact", False):
            self.ui.compact_mode = True

    # ------------------------------------------------------------------ #
    # Сохранение
    # ------------------------------------------------------------------ #

    def save(self, path: str | Path | None = None) -> None:
        """Сохранить конфиг в YAML-файл.

        Создаёт родительскую директорию если её нет.
        """
        path = path or self._resolve_save_path()
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = self._to_dict()
        with open(path, "w", encoding="utf-8") as f:
            yaml.dump(data, f, default_flow_style=False, allow_unicode=True)

    def _to_dict(self) -> dict[str, Any]:
        """Конвертировать Config в плоский dict для YAML."""
        result: dict[str, Any] = {}
        sections = [
            "llm",
            "ui",
            "formatting",
            "project",
            "git",
            "agent",
            "permissions",
            "build",
            "memory",
            "skills",
            "subagent",
        ]
        for name in sections:
            sub = getattr(self, name, None)
            if sub is not None:
                result[name] = _dataclass_to_dict(sub)

        # Hooks — особая сериализация
        result["hooks"] = {
            "pre_tool_use": [_dataclass_to_dict(h) for h in self.hooks.pre_tool_use],
            "post_tool_use": [_dataclass_to_dict(h) for h in self.hooks.post_tool_use],
        }
        return result

    @staticmethod
    def _resolve_save_path() -> Path:
        """Определить путь для сохранения конфига."""
        if DEFAULT_CONFIG_FILE:
            return DEFAULT_CONFIG_FILE
        return _default_config_path()


# ============================================================================
# Helper functions
# ============================================================================


def _resolve_config_path() -> Path | None:
    """Определить путь к конфигу: DEFAULT_CONFIG_FILE или ~/.config/my-code/config.yaml."""
    if DEFAULT_CONFIG_FILE:
        return DEFAULT_CONFIG_FILE
    path = _default_config_path()
    if path.exists():
        return path
    return None


def _default_config_path() -> Path:
    """~/.config/my-code/config.yaml"""
    return Path.home() / ".config" / "my-code" / "config.yaml"


def get_api_key(provider: str) -> str | None:
    """Получить API-ключ для провайдера из переменной окружения.

    Поддерживаемые переменные:
    - OPENAI_API_KEY, ANTHROPIC_API_KEY, GEMINI_API_KEY
    - LLM_API_KEY (универсальный fallback)
    """
    env_map = {
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "gemini": "GEMINI_API_KEY",
        "ollama": None,  # Ollama не требует ключа
    }
    env_var = env_map.get(provider.lower())
    if env_var:
        return os.environ.get(env_var) or os.environ.get("LLM_API_KEY")
    return os.environ.get("LLM_API_KEY")
