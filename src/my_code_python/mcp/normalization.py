"""Normalization utilities for MCP names.

Формат MCP-инструментов в my-code: mcp__{server}__{tool}

Правила нормализации (как в Claude Code):
- Все символы кроме [a-zA-Z0-9_-] заменяются на '_'
- Серии подряд идущих '_' схлопываются в один
- Начальные и концевые '_' обрезаются
- Имя сервера и инструмента нормализуются отдельно

Референс: claude-code-references/codeaashu-claude-code/src/services/mcp/normalization.ts
"""

from __future__ import annotations

import re

# Паттерн для удаления недопустимых символов
_INVALID_CHARS_PATTERN = re.compile(r"[^a-zA-Z0-9_-]")
# Паттерн для схлопывания множественных подчёркиваний
_MULTI_UNDERSCORE_PATTERN = re.compile(r"_+")


def normalize_name_for_mcp(name: str) -> str:
    """Нормализовать имя для использования в MCP-контексте.

    Заменяет любые символы, не входящие в [a-zA-Z0-9_-], на '_',
    схлопывает множественные '_', обрезает начальные и концевые '_'.

    Args:
        name: Исходное имя (сервера или инструмента).

    Returns:
        Нормализованное имя, пригодное для использования в MCP-префиксах.

    Examples:
        >>> normalize_name_for_mcp("My Server!")
        'My_Server'
        >>> normalize_name_for_mcp("github.com/my-tool")
        'github_com_my_tool'
        >>> normalize_name_for_mcp("hello__world")
        'hello_world'
    """
    # Замена недопустимых символов на '_'
    normalized = _INVALID_CHARS_PATTERN.sub("_", name)
    # Схлопывание множественных '_'
    normalized = _MULTI_UNDERSCORE_PATTERN.sub("_", normalized)
    # Обрезка начальных и концевых '_'
    normalized = normalized.strip("_")
    return normalized


def build_mcp_tool_name(server_name: str, tool_name: str) -> str:
    """Построить полное имя MCP-инструмента.

    Формат: mcp__{normalized_server}__{normalized_tool}

    Args:
        server_name: Оригинальное имя сервера (до нормализации).
        tool_name: Оригинальное имя инструмента (до нормализации).

    Returns:
        Полное имя для регистрации в ToolRegistry.

    Examples:
        >>> build_mcp_tool_name("my-server", "read_file")
        'mcp__my_server__read_file'
        >>> build_mcp_tool_name("GitHub Tools", "create-issue")
        'mcp__GitHub_Tools__create_issue'
    """
    ns = normalize_name_for_mcp(server_name)
    nt = normalize_name_for_mcp(tool_name)
    return f"mcp__{ns}__{nt}"


def get_mcp_prefix(server_name: str) -> str:
    """Получить префикс для всех инструментов данного сервера.

    Args:
        server_name: Имя сервера.

    Returns:
        Префикс вида 'mcp__{server}__'.

    Examples:
        >>> get_mcp_prefix("my-server")
        'mcp__my_server__'
    """
    return f"mcp__{normalize_name_for_mcp(server_name)}__"


def mcp_info_from_string(tool_name: str) -> dict | None:
    """Извлечь информацию о сервере и инструменте из полного имени.

    Работает как обратная операция к build_mcp_tool_name().

    Args:
        tool_name: Полное имя инструмента (mcp__server__tool).

    Returns:
        Словарь {'server_name': str, 'tool_name': str} или None,
        если имя не соответствует формату MCP.

    Examples:
        >>> mcp_info_from_string("mcp__my_server__read_file")
        {'server_name': 'my_server', 'tool_name': 'read_file'}
        >>> mcp_info_from_string("think")
        None
    """
    if not tool_name.startswith("mcp__"):
        return None
    parts = tool_name.split("__")
    # parts[0] = "mcp", parts[1] = server, parts[2:] = tool (может содержать __)
    if len(parts) < 3:
        return None
    server_name = parts[1]
    tool_name_only = "__".join(parts[2:]) if len(parts) > 2 else ""
    if not tool_name_only:
        return None
    return {"server_name": server_name, "tool_name": tool_name_only}
