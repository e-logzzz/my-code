"""MCP configuration loader — загрузка конфигурации из .mcp.json.

Поддерживает:
- Загрузку из .mcp.json в текущей и родительских директориях
- Расширение переменных окружения ${VAR_NAME}
- Поиск конфига вверх по дереву директорий (как Claude Code)

Референс: claude-code-references/codeaashu-claude-code/src/services/mcp/config.ts
"""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Any

from my_code_python.mcp.types import McpJsonConfig

logger = logging.getLogger(__name__)

# Паттерн для ${VAR_NAME} — расширение переменных окружения
_ENV_VAR_PATTERN = re.compile(r"\$\{([^}]+)\}")


# ============================================================================
# Environment variable expansion
# ============================================================================


def _expand_env_vars_in_string(value: str) -> str:
    """Расширить ${VAR_NAME} переменные в строке.

    Если переменная не установлена — оставляет ${VAR_NAME} как есть
    (незаметно для пользователя, но логирует предупреждение).

    Args:
        value: Строка, возможно содержащая ${VAR_NAME}.

    Returns:
        Строка с расширенными переменными.
    """

    def _replace(match: re.Match) -> str:
        var_name = match.group(1)
        env_value = os.environ.get(var_name)
        if env_value is None:
            logger.warning(
                "MCP config: environment variable %s is not set, "
                "keeping literal '%s'",
                var_name,
                match.group(0),
            )
            return match.group(0)
        return env_value

    return _ENV_VAR_PATTERN.sub(_replace, value)


def _expand_env_vars_in_config(data: dict[str, Any]) -> dict[str, Any]:
    """Рекурсивно расширить переменные окружения в конфиге.

    Обрабатывает все строковые значения, включая вложенные структуры.
    """

    def _expand(value: Any) -> Any:
        if isinstance(value, str):
            return _expand_env_vars_in_string(value)
        if isinstance(value, dict):
            return {k: _expand(v) for k, v in value.items()}
        if isinstance(value, list):
            return [_expand(item) for item in value]
        return value

    return _expand(data)


# ============================================================================
# Config file discovery & loading
# ============================================================================


def find_mcp_json(start_path: str | Path | None = None) -> Path | None:
    """Найти .mcp.json, начиная от start_path вверх по дереву.

    Args:
        start_path: Начальная директория поиска (по умолчанию CWD).

    Returns:
        Path к .mcp.json или None, если файл не найден.
    """
    if start_path is None:
        start_path = Path.cwd()
    else:
        start_path = Path(start_path).resolve()

    current = start_path
    while True:
        candidate = current / ".mcp.json"
        if candidate.is_file():
            return candidate
        # Поднимаемся на уровень выше
        if current.parent == current:
            break
        current = current.parent

    return None


def load_config_from_path(
    file_path: str | Path,
    expand_env: bool = True,
) -> McpJsonConfig | None:
    """Загрузить MCP-конфиг из конкретного файла.

    Args:
        file_path: Путь к .mcp.json.
        expand_env: Расширять ли ${VAR_NAME} переменные окружения.

    Returns:
        McpJsonConfig или None, если файл не существует или невалиден.
    """
    path = Path(file_path)
    if not path.is_file():
        logger.debug("MCP config file not found: %s", path)
        return None

    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, PermissionError) as e:
        logger.error("Failed to read MCP config %s: %s", path, e)
        return None

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        logger.error("Invalid JSON in MCP config %s: %s", path, e)
        return None

    if not isinstance(data, dict):
        logger.error("MCP config %s: root must be a JSON object", path)
        return None

    if expand_env:
        data = _expand_env_vars_in_config(data)

    try:
        return McpJsonConfig.from_dict(data)
    except Exception as e:
        logger.error("Failed to parse MCP config %s: %s", path, e)
        return None


def load_config(
    search_up: bool = True,
    expand_env: bool = True,
    start_path: str | Path | None = None,
) -> McpJsonConfig:
    """Загрузить MCP-конфиг с поиском вверх по дереву.

    Args:
        search_up: Искать .mcp.json в родительских директориях.
        expand_env: Расширять ли ${VAR_NAME}.
        start_path: Начальная директория поиска (по умолчанию CWD).

    Returns:
        McpJsonConfig (может быть пустым, если конфиг не найден).
    """
    if search_up:
        found = find_mcp_json(start_path)
        if found is not None:
            result = load_config_from_path(found, expand_env=expand_env)
            if result is not None:
                return result
        return McpJsonConfig()

    # Загружаем только из конкретного пути
    if start_path is None:
        start_path = Path.cwd()
    path = Path(start_path) / ".mcp.json"
    result = load_config_from_path(path, expand_env=expand_env)
    return result or McpJsonConfig()


def load_config_from_dict(
    data: dict[str, Any],
    expand_env: bool = True,
) -> McpJsonConfig:
    """Загрузить MCP-конфиг из словаря (для тестов и динамических конфигов).

    Args:
        data: Словарь в формате {"mcpServers": {...}}.
        expand_env: Расширять ли ${VAR_NAME} переменные окружения.

    Returns:
        McpJsonConfig.
    """
    if expand_env:
        data = _expand_env_vars_in_config(data)
    return McpJsonConfig.from_dict(data)
