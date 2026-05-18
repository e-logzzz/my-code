"""McpRegistry — реестр MCP-серверов и их инструментов.

Хранит:
- Состояние всех MCP-серверов (подключён/отключён/ошибка)
- Список всех инструментов, полученных от серверов
- Маппинг: нормализованное имя → оригинальный инструмент

Референс: Часть функциональности из
claude-code-references/codeaashu-claude-code/src/services/mcp/utils.ts
"""

from __future__ import annotations

import logging

from my_code_python.mcp.normalization import build_mcp_tool_name
from my_code_python.mcp.types import McpServerStatus, McpToolDef

logger = logging.getLogger(__name__)


class McpRegistry:
    """Реестр MCP-серверов и инструментов.

    Позволяет:
    - Регистрировать серверы с их статусом
    - Регистрировать инструменты от серверов
    - Искать инструменты по нормализованному имени
    - Получать списки для передачи в ToolRegistry
    """

    def __init__(self) -> None:
        # Нормализованное имя -> McpToolDef
        self._tools: dict[str, McpToolDef] = {}
        # Имя сервера -> статус
        self._server_statuses: dict[str, McpServerStatus] = {}
        # Имя сервера -> список нормализованных имён инструментов
        self._server_tools: dict[str, list[str]] = {}

    # ---- Регистрация ----

    def register_server(
        self,
        name: str,
        status: McpServerStatus = McpServerStatus.DISCONNECTED,
    ) -> None:
        """Зарегистрировать сервер или обновить его статус.

        Args:
            name: Имя сервера.
            status: Текущий статус.
        """
        old_status = self._server_statuses.get(name)
        self._server_statuses[name] = status
        if name not in self._server_tools:
            self._server_tools[name] = []

        if old_status != status:
            logger.debug(
                "MCP registry: server '%s' status: %s -> %s",
                name,
                old_status.value if old_status else "none",
                status.value,
            )

    def register_tool(self, tool_def: McpToolDef) -> str:
        """Зарегистрировать инструмент от MCP-сервера.

        Args:
            tool_def: Определение инструмента.

        Returns:
            Нормализованное имя инструмента (для ToolRegistry).
        """
        normalized_name = build_mcp_tool_name(
            tool_def.server_name,
            tool_def.name,
        )
        self._tools[normalized_name] = tool_def

        # Сохраняем в списке инструментов сервера
        server_tools = self._server_tools.setdefault(
            tool_def.server_name, []
        )
        if normalized_name not in server_tools:
            server_tools.append(normalized_name)

        return normalized_name

    def register_tools(
        self,
        server_name: str,
        tool_defs: list[McpToolDef],
    ) -> list[str]:
        """Зарегистрировать несколько инструментов от сервера.

        Args:
            server_name: Имя сервера.
            tool_defs: Список определений инструментов.

        Returns:
            Список нормализованных имён.
        """
        names: list[str] = []
        for td in tool_defs:
            name = self.register_tool(td)
            names.append(name)
        return names

    def unregister_server(self, name: str) -> None:
        """Удалить сервер и все его инструменты.

        Args:
            name: Имя сервера.
        """
        # Удаляем инструменты сервера
        server_tools = self._server_tools.pop(name, [])
        for normalized_name in server_tools:
            self._tools.pop(normalized_name, None)

        # Удаляем статус
        self._server_statuses.pop(name, None)

        logger.debug(
            "MCP registry: unregistered server '%s' (%d tools removed)",
            name,
            len(server_tools),
        )

    # ---- Поиск и получение ----

    def get_tool_def(self, normalized_name: str) -> McpToolDef | None:
        """Получить определение инструмента по нормализованному имени.

        Args:
            normalized_name: Имя вида 'mcp__server__tool'.

        Returns:
            McpToolDef или None, если не найден.
        """
        return self._tools.get(normalized_name)

    def get_server_tools(
        self,
        server_name: str,
    ) -> list[McpToolDef]:
        """Получить все инструменты указанного сервера.

        Args:
            server_name: Имя сервера.

        Returns:
            Список инструментов сервера.
        """
        normalized_names = self._server_tools.get(server_name, [])
        result: list[McpToolDef] = []
        for nn in normalized_names:
            td = self._tools.get(nn)
            if td is not None:
                result.append(td)
        return result

    def get_server_status(self, name: str) -> McpServerStatus:
        """Получить статус сервера.

        Args:
            name: Имя сервера.

        Returns:
            Статус сервера (DISCONNECTED, если не найден).
        """
        return self._server_statuses.get(name, McpServerStatus.DISCONNECTED)

    # ---- Свойства ----

    @property
    def all_tool_defs(self) -> list[McpToolDef]:
        """Все зарегистрированные инструменты."""
        return list(self._tools.values())

    @property
    def all_normalized_names(self) -> list[str]:
        """Все нормализованные имена инструментов."""
        return list(self._tools.keys())

    @property
    def server_names(self) -> list[str]:
        """Имена всех зарегистрированных серверов."""
        return list(self._server_statuses.keys())

    @property
    def connected_servers(self) -> list[str]:
        """Имена подключённых серверов."""
        return [
            name
            for name, status in self._server_statuses.items()
            if status == McpServerStatus.CONNECTED
        ]

    @property
    def failed_servers(self) -> list[str]:
        """Имена серверов с ошибкой."""
        return [
            name
            for name, status in self._server_statuses.items()
            if status == McpServerStatus.FAILED
        ]

    @property
    def status_summary(self) -> dict[str, McpServerStatus]:
        """Статусы всех серверов (копия)."""
        return dict(self._server_statuses)

    def __repr__(self) -> str:
        return (
            f"McpRegistry(servers={len(self._server_statuses)}, "
            f"tools={len(self._tools)})"
        )
