"""Connection Manager — управление подключениями к MCP-серверам.

Фичи:
- Пул подключений к нескольким серверам
- Exponential backoff при переподключении
- Graceful shutdown всех клиентов
- Мониторинг статуса подключений

Референс: claude-code-references/codeaashu-claude-code/src/services/mcp/useManageMCPConnections.ts
"""

from __future__ import annotations

import asyncio
import logging

from my_code_python.mcp.client import AsyncLoopManager, McpClient
from my_code_python.mcp.types import (
    McpServerConfig,
    McpServerStatus,
    McpToolDef,
)

logger = logging.getLogger(__name__)

# Константы reconnection backoff (как в Claude Code)
_MAX_RECONNECT_ATTEMPTS = 5
_INITIAL_BACKOFF_SEC = 1.0
_MAX_BACKOFF_SEC = 30.0


class ConnectionManager:
    """Менеджер подключений к MCP-серверам.

    Управляет жизненным циклом McpClient для каждого сервера.
    Поддерживает автоматическое переподключение с exponential backoff.
    """

    def __init__(
        self,
        loop_manager: AsyncLoopManager | None = None,
    ) -> None:
        """
        Args:
            loop_manager: Менеджер event loop (по умолчанию глобальный).
        """
        self._loop_manager = loop_manager or AsyncLoopManager.get_instance()
        self._clients: dict[str, McpClient] = {}
        self._statuses: dict[str, McpServerStatus] = {}
        self._reconnect_counters: dict[str, int] = {}
        self._server_configs: dict[str, McpServerConfig] = {}

    # ---- Публичные методы ----

    def connect(
        self,
        config: McpServerConfig,
    ) -> list[McpToolDef]:
        """Подключиться к серверу.

        Если сервер уже подключён — возвращает существующие инструменты.

        Args:
            config: Конфигурация сервера.

        Returns:
            Список инструментов сервера.

        Raises:
            ConnectionError: Если подключение не удалось.
        """
        name = config.name

        # Уже подключён
        if name in self._clients and self._clients[name].connected:
            return self._clients[name].tools

        self._set_status(name, McpServerStatus.CONNECTING)
        self._server_configs[name] = config

        try:
            client = McpClient(config, loop_manager=self._loop_manager)
            tools = client.connect()
            self._clients[name] = client
            self._reconnect_counters[name] = 0
            self._set_status(name, McpServerStatus.CONNECTED)
            logger.info(
                "MCP server '%s' connected (%d tools)",
                name,
                len(tools),
            )
            return tools
        except Exception as e:
            self._set_status(name, McpServerStatus.FAILED)
            logger.error("MCP server '%s' connection failed: %s", name, e)
            raise ConnectionError(
                f"Failed to connect to MCP server '{name}': {e}"
            ) from e

    def disconnect(self, name: str) -> None:
        """Отключиться от сервера.

        Args:
            name: Имя сервера.
        """
        client = self._clients.get(name)
        if client is None:
            return

        try:
            client.disconnect()
        except Exception as e:
            logger.warning("MCP disconnect '%s': %s", name, e)
        finally:
            self._clients.pop(name, None)
            self._server_configs.pop(name, None)
            self._reconnect_counters.pop(name, None)
            self._set_status(name, McpServerStatus.DISCONNECTED)

    def disconnect_all(self) -> None:
        """Отключиться от всех серверов (graceful shutdown)."""
        names = list(self._clients.keys())
        for name in names:
            self.disconnect(name)
        self._statuses.clear()

    def reconnect(self, name: str) -> bool:
        """Переподключиться к серверу с exponential backoff.

        При неудаче делает до _MAX_RECONNECT_ATTEMPTS попыток
        с экспоненциально растущей задержкой.

        Args:
            name: Имя сервера.

        Returns:
            True если переподключение удалось, иначе False.
        """
        config = self._server_configs.get(name)
        if config is None:
            logger.warning("MCP reconnect: no config for '%s'", name)
            return False

        attempt = self._reconnect_counters.get(name, 0)

        while attempt < _MAX_RECONNECT_ATTEMPTS:
            attempt += 1
            self._reconnect_counters[name] = attempt
            self._set_status(name, McpServerStatus.CONNECTING)

            logger.info(
                "MCP reconnecting '%s' (attempt %d/%d)",
                name,
                attempt,
                _MAX_RECONNECT_ATTEMPTS,
            )

            try:
                # Отключаем старый клиент (если есть)
                old_client = self._clients.get(name)
                if old_client and old_client.connected:
                    old_client.disconnect()

                # Подключаемся заново
                client = McpClient(config, loop_manager=self._loop_manager)
                tools = client.connect()
                self._clients[name] = client
                self._reconnect_counters[name] = 0
                self._set_status(name, McpServerStatus.CONNECTED)
                logger.info(
                    "MCP reconnected '%s' (%d tools)",
                    name,
                    len(tools),
                )
                return True

            except Exception as e:
                logger.warning(
                    "MCP reconnect '%s' attempt %d failed: %s",
                    name,
                    attempt,
                    e,
                )

                if attempt >= _MAX_RECONNECT_ATTEMPTS:
                    self._set_status(name, McpServerStatus.FAILED)
                    logger.error(
                        "MCP reconnect '%s' exhausted %d attempts",
                        name,
                        _MAX_RECONNECT_ATTEMPTS,
                    )
                    return False

                # Exponential backoff
                delay = min(
                    _INITIAL_BACKOFF_SEC * (2 ** (attempt - 1)),
                    _MAX_BACKOFF_SEC,
                )
                logger.debug(
                    "MCP reconnect '%s' backing off %.1fs",
                    name,
                    delay,
                )
                self._loop_manager.run(asyncio.sleep(delay))

        return False

    def reconnect_all(self) -> dict[str, bool]:
        """Переподключиться ко всем упавшим серверам.

        Returns:
            Словарь: имя сервера -> успех операции.
        """
        results: dict[str, bool] = {}
        names = list(self._clients.keys())
        for name in names:
            if self.get_status(name) in (
                McpServerStatus.FAILED,
                McpServerStatus.DISCONNECTED,
            ):
                results[name] = self.reconnect(name)
        return results

    # ---- Статусы ----

    def get_status(self, name: str) -> McpServerStatus:
        """Получить статус сервера.

        Args:
            name: Имя сервера.

        Returns:
            Текущий статус (или DISCONNECTED если не найден).
        """
        return self._statuses.get(name, McpServerStatus.DISCONNECTED)

    def get_client(self, name: str) -> McpClient | None:
        """Получить клиент по имени сервера.

        Args:
            name: Имя сервера.

        Returns:
            McpClient или None.
        """
        return self._clients.get(name)

    @property
    def names(self) -> list[str]:
        """Список имён всех зарегистрированных серверов."""
        return list(self._clients.keys())

    @property
    def connected_names(self) -> list[str]:
        """Список имён подключённых серверов."""
        return [
            name
            for name, client in self._clients.items()
            if client.connected
        ]

    @property
    def all_status(self) -> dict[str, McpServerStatus]:
        """Статусы всех серверов."""
        return dict(self._statuses)

    # ---- Приватные методы ----

    def _set_status(self, name: str, status: McpServerStatus) -> None:
        """Установить статус сервера."""
        self._statuses[name] = status
        logger.debug("MCP server '%s' status: %s", name, status.value)

    def __repr__(self) -> str:
        connected = len(self.connected_names)
        total = len(self._clients)
        return (
            f"ConnectionManager(servers={total}, "
            f"connected={connected})"
        )
