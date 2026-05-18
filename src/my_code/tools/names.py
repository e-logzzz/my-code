"""Tool name constants — replaces magic strings throughout the codebase.

Inspired by Claude Code's tool name constants pattern.
"""

from __future__ import annotations

from enum import Enum


class ToolName(str, Enum):
    """Имена всех инструментов my-code.

    Использовать вместо строковых литералов везде, где нужно
    сослаться на имя инструмента.
    """

    THINK = "think"
    READ = "read"
    WRITE = "write"
    EDIT = "edit"
    GLOB = "glob"
    GREP = "grep"
    AST_ANALYZE = "ast_analyze"
    BASH = "bash"
    WEB_FETCH = "web_fetch"
    DOCS_SEARCH = "docs_search"
    MEMORY_SAVE = "memory_save"
    MEMORY_SEARCH = "memory_search"
    MEMORY_DELETE = "memory_delete"
    MEMORY_LIST = "memory_list"
    SUB_AGENT = "sub_agent"
    SKILL = "skill"
    TODO_WRITE = "todo_write"
    TOOL_SEARCH = "tool_search"
    COMPLETE = "complete"

    @classmethod
    def has_value(cls, name: str) -> bool:
        """Проверить, существует ли инструмент с таким именем."""
        try:
            cls(name.lower())
            return True
        except ValueError:
            return False

    @classmethod
    def write_tools(cls) -> set[ToolName]:
        """Инструменты, которые изменяют файлы."""
        return {cls.WRITE, cls.EDIT}

    @classmethod
    def read_only_tools(cls) -> set[ToolName]:
        """Read-only инструменты."""
        return {
            cls.READ, cls.GLOB, cls.GREP, cls.AST_ANALYZE,
            cls.WEB_FETCH, cls.DOCS_SEARCH, cls.MEMORY_SEARCH,
            cls.MEMORY_LIST, cls.THINK,
        }

    @classmethod
    def destructive_tools(cls) -> set[ToolName]:
        """Потенциально опасные инструменты."""
        return {cls.BASH, cls.WRITE, cls.EDIT}
