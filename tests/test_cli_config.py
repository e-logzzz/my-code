"""Tests for config.py (Config, LLMConfig) and cli.py (create_parser).

Тестирует:
- LLMConfig — значения по умолчанию, валидация полей
- Config.load — загрузка конфигурации, env overrides, типы
- Config.save — сохранение в YAML
- create_parser — аргументы командной строки, типы, choices
"""

from __future__ import annotations

import os
from pathlib import Path
from unittest import mock

import pytest
import yaml

from my_code.cli import create_parser
from my_code.config import Config, LLMConfig


# ============================================================================
# Tests: LLMConfig
# ============================================================================


class TestLLMConfig:
    """LLMConfig — модель настроек LLM-провайдера."""

    def test_default_values(self):
        """Проверка значений по умолчанию."""
        cfg = LLMConfig()
        assert cfg.provider == "ollama"
        assert cfg.model == "qwen3:14b"
        assert cfg.api_key is None
        assert cfg.base_url is None
        assert cfg.max_tokens == 4096
        assert cfg.temperature == 0.1

    def test_custom_values(self):
        """Проверка установки кастомных значений."""
        cfg = LLMConfig(
            provider="openai",
            model="gpt-4o",
            api_key="sk-xxx",
            base_url="https://api.openai.com/v1",
            max_tokens=2048,
            temperature=0.5,
        )
        assert cfg.provider == "openai"
        assert cfg.model == "gpt-4o"
        assert cfg.api_key == "sk-xxx"
        assert cfg.base_url == "https://api.openai.com/v1"
        assert cfg.max_tokens == 2048
        assert cfg.temperature == 0.5

    def test_temperature_validation_ge(self):
        """temperature не может быть меньше 0."""
        with pytest.raises(Exception):
            LLMConfig(temperature=-0.1)

    def test_temperature_validation_le(self):
        """temperature не может быть больше 2."""
        with pytest.raises(Exception):
            LLMConfig(temperature=2.1)

    def test_temperature_boundary_zero(self):
        """temperature = 0 — допустимое значение."""
        cfg = LLMConfig(temperature=0.0)
        assert cfg.temperature == 0.0

    def test_temperature_boundary_two(self):
        """temperature = 2.0 — допустимое значение."""
        cfg = LLMConfig(temperature=2.0)
        assert cfg.temperature == 2.0


# ============================================================================
# Tests: Config defaults
# ============================================================================


class TestConfigDefaults:
    """Config — значения по умолчанию без env и файла."""

    def test_default_llm(self):
        """llm использует LLMConfig по умолчанию."""
        config = Config()
        assert config.llm.provider == "ollama"
        assert config.llm.model == "qwen3:14b"

    def test_default_ui(self):
        """ui использует UIConfig по умолчанию."""
        config = Config()
        assert config.ui.syntax_highlight is True
        assert config.ui.show_tokens is False
        assert config.ui.compact_mode is False

    def test_default_formatting(self):
        """formatting использует FormatConfig по умолчанию."""
        config = Config()
        assert config.formatting.enabled is True
        assert config.formatting.ruff_enabled is True
        assert config.formatting.ruff_args == ""
        assert config.formatting.auto_format_on_write is True
        assert config.formatting.auto_format_on_edit is True

    def test_default_project(self):
        """project использует ProjectConfig по умолчанию."""
        config = Config()
        assert config.project.enabled is True
        assert config.project.filename == "MY_CODE.md"
        assert config.project.max_size == 10_000

    def test_default_git(self):
        """git использует GitConfig по умолчанию."""
        config = Config()
        assert config.git.enabled is True
        assert config.git.auto_summary is False

    def test_default_agent(self):
        """agent использует AgentConfig по умолчанию."""
        config = Config()
        assert config.agent.auto_test is True
        assert "pytest" in config.agent.auto_test_command
        assert config.agent.stream_output is False


# ============================================================================
# Tests: Config.load — env overrides
# ============================================================================


class TestConfigLoad:
    """Config.load — загрузка конфигурации с env overrides."""

    def _mock_no_config_file(self, monkeypatch, tmp_path: Path) -> Path:
        """Подменяем DEFAULT_CONFIG_FILE на несуществующий файл."""
        import my_code.config as cfg_mod
        fake_path = tmp_path / "nonexistent" / "config.yaml"
        monkeypatch.setattr(cfg_mod, "DEFAULT_CONFIG_FILE", fake_path)
        return fake_path

    def test_load_defaults_when_no_file_and_no_env(self, monkeypatch, tmp_path):
        """Без файла и без env Config.load возвращает конфиг по умолчанию."""
        self._mock_no_config_file(monkeypatch, tmp_path)
        config = Config.load()
        assert config.llm.provider == "ollama"

    def test_env_provider_override(self, monkeypatch, tmp_path):
        """MY_CODE_PROVIDER переопределяет provider."""
        self._mock_no_config_file(monkeypatch, tmp_path)
        monkeypatch.setenv("MY_CODE_PROVIDER", "openai")
        config = Config.load()
        assert config.llm.provider == "openai"

    def test_env_model_override(self, monkeypatch, tmp_path):
        """MY_CODE_MODEL переопределяет model."""
        self._mock_no_config_file(monkeypatch, tmp_path)
        monkeypatch.setenv("MY_CODE_MODEL", "gpt-4o")
        config = Config.load()
        assert config.llm.model == "gpt-4o"

    def test_env_api_key_override(self, monkeypatch, tmp_path):
        """MY_CODE_API_KEY переопределяет api_key."""
        self._mock_no_config_file(monkeypatch, tmp_path)
        monkeypatch.setenv("MY_CODE_API_KEY", "sk-test-key")
        config = Config.load()
        assert config.llm.api_key == "sk-test-key"

    def test_env_base_url_override(self, monkeypatch, tmp_path):
        """MY_CODE_BASE_URL переопределяет base_url."""
        self._mock_no_config_file(monkeypatch, tmp_path)
        monkeypatch.setenv("MY_CODE_BASE_URL", "http://localhost:8080")
        config = Config.load()
        assert config.llm.base_url == "http://localhost:8080"

    def test_env_max_tokens_int_conversion(self, monkeypatch, tmp_path):
        """MY_CODE_MAX_TOKENS конвертируется в int."""
        self._mock_no_config_file(monkeypatch, tmp_path)
        monkeypatch.setenv("MY_CODE_MAX_TOKENS", "8192")
        config = Config.load()
        assert config.llm.max_tokens == 8192
        assert isinstance(config.llm.max_tokens, int)

    def test_env_temperature_float_conversion(self, monkeypatch, tmp_path):
        """MY_CODE_TEMPERATURE конвертируется в float."""
        self._mock_no_config_file(monkeypatch, tmp_path)
        monkeypatch.setenv("MY_CODE_TEMPERATURE", "0.3")
        config = Config.load()
        assert config.llm.temperature == 0.3
        assert isinstance(config.llm.temperature, float)

    def test_env_partial_override(self, monkeypatch, tmp_path):
        """Частичное переопределение через env не сбрасывает другие секции."""
        self._mock_no_config_file(monkeypatch, tmp_path)
        monkeypatch.setenv("MY_CODE_PROVIDER", "openai")
        monkeypatch.setenv("MY_CODE_MODEL", "gpt-4o")
        monkeypatch.setenv("MY_CODE_MAX_TOKENS", "100000")
        monkeypatch.setenv("MY_CODE_TEMPERATURE", "0.5")
        monkeypatch.setenv("MY_CODE_API_KEY", "sk-test")
        monkeypatch.setenv("MY_CODE_BASE_URL", "https://api.openai.com")

        config = Config.load()
        # LLM-поля установлены из env
        assert config.llm.provider == "openai"
        assert config.llm.model == "gpt-4o"
        assert config.llm.max_tokens == 100000
        assert config.llm.temperature == 0.5
        assert config.llm.api_key == "sk-test"
        assert config.llm.base_url == "https://api.openai.com"
        # UI-секция НЕ затрагивается MY_CODE_* env-переменными
        assert config.ui.syntax_highlight is True  # default
        assert config.ui.show_tokens is False  # default
        assert config.ui.compact_mode is False  # default

    def test_env_empty_string_overrides(self, monkeypatch, tmp_path):
        """Пустая строка в env переопределяет значение (т.к. "" is not None).

        ВНИМАНИЕ: Это текущее поведение кода — пустая строка считается
        валидным значением и перезаписывает default. Если нужно иное
        поведение — требуется изменение в config.py.
        """
        self._mock_no_config_file(monkeypatch, tmp_path)
        monkeypatch.setenv("MY_CODE_MODEL", "")
        config = Config.load()
        assert config.llm.model == ""  # пустая строка перезаписывает default

    def test_multiple_env_overrides(self, monkeypatch, tmp_path):
        """Несколько env-переменных применяются одновременно."""
        self._mock_no_config_file(monkeypatch, tmp_path)
        monkeypatch.setenv("MY_CODE_PROVIDER", "openrouter")
        monkeypatch.setenv("MY_CODE_MODEL", "claude-3-opus")
        monkeypatch.setenv("MY_CODE_MAX_TOKENS", "100000")
        monkeypatch.setenv("MY_CODE_TEMPERATURE", "1.0")
        monkeypatch.setenv("MY_CODE_API_KEY", "sk-or-key")
        monkeypatch.setenv("MY_CODE_BASE_URL", "https://openrouter.ai/api/v1")

        config = Config.load()
        assert config.llm.provider == "openrouter"
        assert config.llm.model == "claude-3-opus"
        assert config.llm.max_tokens == 100000
        assert config.llm.temperature == 1.0
        assert config.llm.api_key == "sk-or-key"
        assert config.llm.base_url == "https://openrouter.ai/api/v1"


# ============================================================================
# Tests: Config.save
# ============================================================================


class TestConfigSave:
    """Config.save — сохранение в YAML."""

    def test_save_writes_to_file(self, tmp_path: Path):
        """save() записывает YAML-файл."""
        config = Config()
        save_path = tmp_path / "config.yaml"
        config.save(path=save_path)
        assert save_path.exists()
        content = save_path.read_text()
        assert "llm:" in content
        assert "ollama" in content.lower()

    def test_save_content_is_valid_yaml(self, tmp_path: Path):
        """Сохранённый YAML можно прочитать и получить те же данные."""
        config = Config()
        config.llm.provider = "openai"
        config.llm.model = "gpt-4o"

        save_path = tmp_path / "config.yaml"
        config.save(path=save_path)

        with open(save_path) as f:
            data = yaml.safe_load(f)
        assert data["llm"]["provider"] == "openai"
        assert data["llm"]["model"] == "gpt-4o"

    def test_save_creates_parent_dir(self, tmp_path: Path):
        """save() создаёт родительскую директорию если её нет."""
        config = Config()
        deep_path = tmp_path / "sub" / "dir" / "config.yaml"
        config.save(path=deep_path)
        assert deep_path.exists()

    def test_save_and_load_roundtrip(self, tmp_path: Path, monkeypatch):
        """Сохранённый конфиг можно загрузить через model_validate."""
        config = Config()
        config.llm.provider = "anthropic"
        config.llm.model = "claude-opus-4"

        save_path = tmp_path / "config.yaml"
        config.save(path=save_path)

        # Загружаем через прямой вызов
        with open(save_path) as f:
            data = yaml.safe_load(f)
        loaded = Config.model_validate(data)
        assert loaded.llm.provider == "anthropic"
        assert loaded.llm.model == "claude-opus-4"


# ============================================================================
# Tests: Config.load — file loading (with mock)
# ============================================================================


class TestConfigLoadFromFile:
    """Config.load — загрузка из YAML-файла (с моком)."""

    def test_load_from_yaml_file(self, monkeypatch, tmp_path: Path):
        """Если файл существует, данные загружаются из него."""
        yaml_content = {
            "llm": {
                "provider": "anthropic",
                "model": "claude-3-opus",
                "max_tokens": 100000,
            },
            "ui": {"syntax_highlight": False, "compact_mode": True},
        }
        config_file = tmp_path / "config.yaml"
        with open(config_file, "w") as f:
            yaml.dump(yaml_content, f)

        # Подменяем DEFAULT_CONFIG_FILE
        import my_code.config as cfg_mod
        monkeypatch.setattr(cfg_mod, "DEFAULT_CONFIG_FILE", config_file)

        config = Config.load()
        assert config.llm.provider == "anthropic"
        assert config.llm.model == "claude-3-opus"
        assert config.llm.max_tokens == 100000
        assert config.ui.syntax_highlight is False
        assert config.ui.compact_mode is True

    def test_load_from_yaml_with_env_override(self, monkeypatch, tmp_path: Path):
        """Env-переменные переопределяют YAML-файл."""
        yaml_content = {
            "llm": {
                "provider": "ollama",
                "model": "glm-4.7-flash",
                "max_tokens": 4096,
            },
        }
        config_file = tmp_path / "config.yaml"
        with open(config_file, "w") as f:
            yaml.dump(yaml_content, f)

        import my_code.config as cfg_mod
        monkeypatch.setattr(cfg_mod, "DEFAULT_CONFIG_FILE", config_file)
        monkeypatch.setenv("MY_CODE_MAX_TOKENS", "16000")
        monkeypatch.setenv("MY_CODE_PROVIDER", "anthropic")

        config = Config.load()
        # Из YAML
        assert config.llm.model == "glm-4.7-flash"
        # Из env (переопределяет YAML)
        assert config.llm.provider == "anthropic"
        assert config.llm.max_tokens == 16000

    def test_load_from_invalid_yaml_uses_defaults(self, monkeypatch, tmp_path: Path):
        """Если YAML-файл битый, загружаются defaults (ошибка логируется)."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text("{{{ invalid yaml {{{")
        assert config_file.exists()

        import my_code.config as cfg_mod
        monkeypatch.setattr(cfg_mod, "DEFAULT_CONFIG_FILE", config_file)

        # Не должно падать
        config = Config.load()
        assert config.llm.provider == "ollama"


# ============================================================================
# Tests: create_parser
# ============================================================================


class TestCreateParserBasic:
    """create_parser — базовые аргументы."""

    def test_parser_created(self):
        """create_parser возвращает ArgumentParser."""
        parser = create_parser()
        assert parser is not None
        assert parser.prog == "my-code"

    def test_provider_argument(self):
        """--provider принимает значение."""
        parser = create_parser()
        args = parser.parse_args(["--provider", "openai"])
        assert args.provider == "openai"

    def test_provider_default(self):
        """--provider по умолчанию None."""
        parser = create_parser()
        args = parser.parse_args([])
        assert args.provider is None

    def test_provider_choices(self):
        """--provider принимает только допустимые значения."""
        parser = create_parser()
        with pytest.raises(SystemExit):
            parser.parse_args(["--provider", "invalid_provider"])

    def test_model_argument(self):
        """--model принимает значение."""
        parser = create_parser()
        args = parser.parse_args(["--model", "gpt-4o"])
        assert args.model == "gpt-4o"

    def test_api_key_argument(self):
        """--api-key принимает значение."""
        parser = create_parser()
        args = parser.parse_args(["--api-key", "sk-xxx"])
        assert args.api_key == "sk-xxx"

    def test_base_url_argument(self):
        """--base-url принимает значение."""
        parser = create_parser()
        args = parser.parse_args(["--base-url", "http://localhost:8080"])
        assert args.base_url == "http://localhost:8080"

    def test_max_tokens_argument(self):
        """--max-tokens принимает int."""
        parser = create_parser()
        args = parser.parse_args(["--max-tokens", "8192"])
        assert args.max_tokens == 8192
        assert isinstance(args.max_tokens, int)

    def test_temperature_argument(self):
        """--temperature принимает float."""
        parser = create_parser()
        args = parser.parse_args(["--temperature", "0.5"])
        assert args.temperature == 0.5
        assert isinstance(args.temperature, float)


class TestCreateParserFlags:
    """create_parser — флаги (action='store_true')."""

    def test_no_auto_start_default(self):
        """--no-auto-start по умолчанию False."""
        parser = create_parser()
        args = parser.parse_args([])
        assert args.no_auto_start is False

    def test_no_auto_start_set(self):
        """--no-auto-start устанавливается в True."""
        parser = create_parser()
        args = parser.parse_args(["--no-auto-start"])
        assert args.no_auto_start is True

    def test_auto_pull_default(self):
        """--auto-pull по умолчанию False."""
        parser = create_parser()
        args = parser.parse_args([])
        assert args.auto_pull is False

    def test_auto_pull_set(self):
        """--auto-pull устанавливается в True."""
        parser = create_parser()
        args = parser.parse_args(["--auto-pull"])
        assert args.auto_pull is True

    def test_no_syntax_default(self):
        """--no-syntax по умолчанию False."""
        parser = create_parser()
        args = parser.parse_args([])
        assert args.no_syntax is False

    def test_no_syntax_set(self):
        """--no-syntax устанавливается в True."""
        parser = create_parser()
        args = parser.parse_args(["--no-syntax"])
        assert args.no_syntax is True

    def test_show_tokens_default(self):
        """--show-tokens по умолчанию False."""
        parser = create_parser()
        args = parser.parse_args([])
        assert args.show_tokens is False

    def test_show_tokens_set(self):
        """--show-tokens устанавливается в True."""
        parser = create_parser()
        args = parser.parse_args(["--show-tokens"])
        assert args.show_tokens is True

    def test_compact_default(self):
        """--compact по умолчанию False."""
        parser = create_parser()
        args = parser.parse_args([])
        assert args.compact is False

    def test_compact_set(self):
        """--compact устанавливается в True."""
        parser = create_parser()
        args = parser.parse_args(["--compact"])
        assert args.compact is True


class TestCreateParserPrompt:
    """create_parser — prompt (-p / --prompt)."""

    def test_prompt_argument(self):
        """-p принимает строку промпта."""
        parser = create_parser()
        args = parser.parse_args(["-p", "refactor this"])
        assert args.prompt == "refactor this"

    def test_prompt_long_form(self):
        """--prompt принимает строку промпта."""
        parser = create_parser()
        args = parser.parse_args(["--prompt", "hello"])
        assert args.prompt == "hello"

    def test_prompt_default(self):
        """--prompt по умолчанию None."""
        parser = create_parser()
        args = parser.parse_args([])
        assert args.prompt is None


class TestCreateParserVersion:
    """create_parser — --version."""

    def test_version_exits_zero(self):
        """--version вызывает выход с кодом 0."""
        parser = create_parser()
        with pytest.raises(SystemExit) as exc:
            parser.parse_args(["--version"])
        assert exc.value.code == 0

    def test_auto_start_timeout_default(self):
        """--auto-start-timeout по умолчанию 30."""
        parser = create_parser()
        args = parser.parse_args([])
        assert args.auto_start_timeout == 30

    def test_auto_start_timeout_custom(self):
        """--auto-start-timeout принимает кастомное значение."""
        parser = create_parser()
        args = parser.parse_args(["--auto-start-timeout", "60"])
        assert args.auto_start_timeout == 60


class TestCreateParserCombined:
    """create_parser — комбинированные аргументы."""

    def test_multiple_args(self):
        """Несколько аргументов передаются одновременно."""
        parser = create_parser()
        args = parser.parse_args([
            "--provider", "ollama",
            "--model", "llama3",
            "--temperature", "0.1",
            "--no-syntax",
            "--compact",
            "-p", "test",
        ])
        assert args.provider == "ollama"
        assert args.model == "llama3"
        assert args.temperature == 0.1
        assert args.no_syntax is True
        assert args.compact is True
        assert args.prompt == "test"
