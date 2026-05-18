"""MCP Manager — фасад для работы с MCP (Model Context Protocol).

Предоставляет единую точку входа для:
- Загрузки конфигурации из .mcp.json
- Подключения к MCP-серверам (stdio transport)
- Регистрации MCP-инструментов в ToolRegistry
- Управления жизненным циклом подключений
- Graceful shutdown

Использование:
    from my_code_python.mcp import MCPManager
    from my_code_python.tools import ToolRegistry

    manager = MCPManager()
    config = manager.load_config()
    manager.connect_all(config)
    manager.register_with(tool_registry)
    # ... работа ...
    manager.shutdown()

Формат имени MCP-инструментов:
    mcp__{server}__{tool}
    Например: mcp__filesystem__read_file
"""

from __future__ import annotations

import logging
from typing import Any

from my_code_python.mcp.client import AsyncLoopManager
from my_code_python.mcp.connection_manager import ConnectionManager
from my_code_python.mcp.normalization import build_mcp_tool_name
from my_code_python.mcp.registry import McpRegistry
from my_code_python.mcp.server_config import load_config as _load_config
from my_code_python.mcp.tool_adapter import McpToolAdapter
from my_code_python.mcp.types import (
    McpJsonConfig,
    McpServerConfig,
    McpServerStatus,
    McpToolDef,
)

# Re-export ключевых типов
__all__ = [
    "MCPManager",
    "McpServerConfig",
    "McpServerStatus",
    "McpToolDef",
    "McpJsonConfig",
    "build_mcp_tool_name",
]

logger = logging.getLogger(__name__)


class MCPManager:
    """Фасад для управления MCP-серверами и инструментами.

    Объединяет:
    - Загрузку конфига (server_config)
    - Пул подключений (ConnectionManager)
    - Реестр серверов/инструментов (McpRegistry)
    - Адаптацию инструментов (McpToolAdapter)
    """

    def __init__(
        self,
        loop_manager: AsyncLoopManager | None = None,
    ) -> None:
        """
        Args:
            loop_manager: Менеджер event loop для async operations.
                Если не указан, используется глобальный экземпляр.
        """
        self._loop_manager = loop_manager or AsyncLoopManager.get_instance()
        self._connection_manager = ConnectionManager(
            loop_manager=self._loop_manager,
        )
        self._registry = McpRegistry()
        self._adapters: list[McpToolAdapter] = []
        self._initialized = False

    # ---- Загрузка конфигурации ----

    def load_config(
        self,
        search_up: bool = True,
        expand_env: bool = True,
        start_path: str | None = None,
    ) -> McpJsonConfig:
        """Загрузить конфигурацию MCP-серверов из .mcp.json.

        Args:
            search_up: Искать .mcp.json в родительских директориях.
            expand_env: Расширять ${VAR_NAME} переменные окружения.
            start_path: Начальная директория поиска.

        Returns:
            McpJsonConfig с найденными серверами.
        """
        return _load_config(
            search_up=search_up,
            expand_env=expand_env,
            start_path=start_path,
        )

    def load_config_from_dict(self, data: dict[str, Any]) -> McpJsonConfig:
        """Загрузить конфигурацию из словаря (для тестов).

        Args:
            data: Словарь в формате {"mcpServers": {...}}.

        Returns:
            McpJsonConfig.
        """
        from my_code_python.mcp.server_config import load_config_from_dict
        return load_config_from_dict(data)

    # ---- Подключение к серверам ----

    def connect_server(self, config: McpServerConfig) -> list[McpToolDef]:
        """Подключиться к одному MCP-серверу.

        Args:
            config: Конфигурация сервера.

        Returns:
            Список инструментов сервера.

        Raises:
            ConnectionError: Если подключение не удалось.
        """
        # Регистрируем сервер как подключающийся
        self._registry.register_server(
            config.name,
            McpServerStatus.CONNECTING,
        )

        # Подключаемся
        tools = self._connection_manager.connect(config)

        # Регистрируем инструменты
        self._registry.register_tools(config.name, tools)
        self._registry.register_server(
            config.name,
            McpServerStatus.CONNECTED,
        )

        return tools

    def connect_all(
        self,
        config: McpJsonConfig,
    ) -> dict[str, list[McpToolDef]]:
        """Подключиться ко всем серверам из конфига.

        Args:
            config: Конфигурация со списком серверов.

        Returns:
            Словарь: имя сервера -> список инструментов.
        """
        results: dict[str, list[McpToolDef]] = {}

        for server_name, server_cfg in config.mcp_servers.items():
            try:
                tools = self.connect_server(server_cfg)
                results[server_name] = tools
            except Exception as e:
                logger.error(
                    "Failed to connect MCP server '%s': %s",
                    server_name,
                    e,
                )
                self._registry.register_server(
                    server_name,
                    McpServerStatus.FAILED,
                )
                results[server_name] = []

        return results

    def initialize_sync(
        self,
        config_path: str | None = None,
    ) -> int:
        """Полная синхронная инициализация MCP.

        1. Загружает конфиг из .mcp.json
        2. Подключается ко всем серверам
        3. Регистрирует инструменты в реестре

        Args:
            config_path: Путь к .mcp.json (если None — ищет вверх по дереву).

        Returns:
            Количество подключённых серверов.
        """
        if self._initialized:
            logger.warning("MCPManager already initialized, skipping")
            return len(self._connection_manager.connected_names)

        # Загружаем конфиг
        if config_path:
            from my_code_python.mcp.server_config import load_config_from_path
            from pathlib import Path
            config = load_config_from_path(Path(config_path))
            if config is None:
                logger.warning("MCP config not found at: %s", config_path)
                return 0
        else:
            config = self.load_config()

        if not config.mcp_servers:
            logger.info("No MCP servers configured (empty .mcp.json)")
            return 0

        logger.info(
            "Initializing MCP with %d server(s): %s",
            len(config.mcp_servers),
            ", ".join(config.mcp_servers.keys()),
        )

        # Подключаемся ко всем серверам
        self.connect_all(config)
        self._initialized = True

        connected = len(self._connection_manager.connected_names)
        logger.info(
            "MCP initialized: %d/%d servers connected, %d tools total",
            connected,
            len(config.mcp_servers),
            len(self._registry.all_tool_defs),
        )
        return connected

    # ---- Регистрация инструментов в ToolRegistry ----

    def register_with(self, tool_registry: Any) -> int:
        """Зарегистрировать все MCP-инструменты в ToolRegistry.

        Для каждого инструмента MCP-сервера создаётся McpToolAdapter
        и регистрируется в переданном ToolRegistry.

        Args:
            tool_registry: Экземпляр ToolRegistry (from my_code_python.tools).

        Returns:
            Количество зарегистрированных инструментов.
        """
        count = 0
        self._adapters.clear()

        for tool_def in self._registry.all_tool_defs:
            client = self._connection_manager.get_client(
                tool_def.server_name,
            )
            if client is None:
                logger.warning(
                    "MCP: no client for server '%s', skipping tool '%s'",
                    tool_def.server_name,
                    tool_def.name,
                )
                continue

            adapter = McpToolAdapter(
                client=client,
                tool_def=tool_def,
                loop_manager=self._loop_manager,
            )
            try:
                tool_registry.register(adapter)
                self._adapters.append(adapter)
                count += 1
            except ValueError as e:
                # Инструмент с таким именем уже зарегистрирован
                logger.warning(
                    "MCP: duplicate tool '%s': %s",
                    adapter.name,
                    e,
                )

        logger.info(
            "Registered %d MCP tools in ToolRegistry",
            count,
        )
        return count

    # ---- Управление подключениями ----

    def reconnect_server(self, name: str) -> bool:
        """Переподключиться к серверу.

        Args:
            name: Имя сервера.

        Returns:
            True если удалось переподключиться.
        """
        success = self._connection_manager.reconnect(name)
        if success:
            self._registry.register_server(
                name,
                McpServerStatus.CONNECTED,
            )
        else:
            self._registry.register_server(
                name,
                McpServerStatus.FAILED,
            )
        return success

    def disconnect_server(self, name: str) -> None:
        """Отключиться от сервера.

        Args:
            name: Имя сервера.
        """
        self._connection_manager.disconnect(name)
        self._registry.register_server(
            name,
            McpServerStatus.DISCONNECTED,
        )

    # ---- Статусы и информация ----

    def get_status(self, server_name: str) -> McpServerStatus:
        """Получить статус сервера.

        Args:
            server_name: Имя сервера.

        Returns:
            Статус сервера.
        """
        return self._registry.get_server_status(server_name)

    @property
    def status_summary(self) -> dict[str, McpServerStatus]:
        """Статусы всех серверов."""
        return dict(self._registry.status_summary)

    @property
    def total_servers(self) -> int:
        """Общее количество серверов."""
        return len(self._registry.server_names)

    @property
    def total_tools(self) -> int:
        """Общее количество MCP-инструментов."""
        return len(self._registry.all_tool_defs)

    @property
    def connected_servers(self) -> list[str]:
        """Список подключённых серверов."""
        return self._registry.connected_servers

    @property
    def failed_servers(self) -> list[str]:
        """Список серверов с ошибкой."""
        return self._registry.failed_servers

    @property
    def is_initialized(self) -> bool:
        """MCPManager проинициализирован."""
        return self._initialized

    # ---- Shutdown ----

    def shutdown(self) -> None:
        """Graceful shutdown всех MCP-подключений.

        Отключает все серверы и освобождает ресурсы.
        Безопасно вызывать повторно (идемпотентно).
        """
        if not self._initialized and not self._connection_manager.names:
            return

        logger.info(
            "Shutting down MCP (%d servers)...",
            len(self._connection_manager.names),
        )

        # Отключаем все серверы
        self._connection_manager.disconnect_all()

        # Очищаем реестр
        for name in self._registry.server_names:
            self._registry.unregister_server(name)

        self._adapters.clear()
        self._initialized = False

        logger.info("MCP shutdown complete")

    def __enter__(self) -> MCPManager:
        """Контекстный менеджер для использования with."""
        return self

    def __exit__(
        self,
        exc_type: type | None,
        exc_val: Exception | None,
        exc_tb: Any,
    ) -> None:
        """Автоматический shutdown при выходе из контекста."""
        self.shutdown()

    def __repr__(self) -> str:
        return (
            f"MCPManager(servers={self.total_servers}, "
            f"tools={self.total_tools}, "
            f"connected={len(self.connected_servers)})"
        )
