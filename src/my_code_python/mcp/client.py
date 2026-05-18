"""MCP Client — подключение к MCP-серверу через stdio-транспорт.

Использует MCP Python SDK (mcp) для:
- Запуска MCP-сервера как subprocess (stdio transport)
- Инициализации сессии (initialize)
- Получения списка инструментов (list_tools)
- Вызова инструментов (call_tool)
- Graceful shutdown

Async → Sync bridge: все async-операции MCP SDK выполняются
на выделенном event loop в фоновом daemon-треде.

Референс: claude-code-references/codeaashu-claude-code/src/services/mcp/client.ts
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
from concurrent.futures import Future, TimeoutError as FutureTimeoutError
from contextlib import AsyncExitStack
from typing import Any

from mcp import types as mcp_types
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from my_code_python.mcp.types import McpServerConfig, McpToolDef

logger = logging.getLogger(__name__)

# Таймауты по умолчанию
_DEFAULT_CONNECT_TIMEOUT = 30.0  # секунд
_DEFAULT_TOOL_TIMEOUT = 100.0  # секунд (MCP spec: ~27 часов, но для CLI меньше)
_DEFAULT_SHUTDOWN_TIMEOUT = 5.0  # секунд


# ============================================================================
# Async Loop Manager — выделенный event loop в daemon-треде
# ============================================================================


class AsyncLoopManager:
    """Управление выделенным asyncio event loop в фоновом треде.

    Все async-операции MCP SDK выполняются на этом loop.
    Поток daemon — не блокирует завершение Python-процесса.
    """

    _instance: AsyncLoopManager | None = None
    _lock: threading.Lock = threading.Lock()

    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop = asyncio.new_event_loop()
        self._thread = threading.Thread(
            target=self._run_loop,
            args=(self._loop,),
            daemon=True,
            name="mcp-async-loop",
        )
        self._thread.start()
        self._shutdown_requested = False

    @classmethod
    def get_instance(cls) -> AsyncLoopManager:
        """Получить или создать глобальный экземпляр AsyncLoopManager."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def _run_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Запустить event loop в фоновом треде."""
        asyncio.set_event_loop(loop)
        try:
            loop.run_forever()
        except Exception:
            logger.exception("MCP async loop crashed")
        finally:
            # Очистка: закрываем все pending tasks
            try:
                pending = asyncio.all_tasks(loop)
                for task in pending:
                    task.cancel()
                if pending:
                    loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            except Exception:
                pass
            try:
                loop.close()
            except Exception:
                pass

    def run(self, coro: Any, timeout: float | None = None) -> Any:
        """Выполнить корутину синхронно (блокируя вызвавший тред).

        Args:
            coro: Асинхронная корутина.
            timeout: Таймаут в секундах (по умолчанию None — бесконечно).

        Returns:
            Результат корутины.

        Raises:
            TimeoutError: Если корутина не завершилась за timeout.
            Exception: Любое исключение из корутины.
        """
        if self._shutdown_requested:
            raise RuntimeError("AsyncLoopManager is shutting down")

        future: Future = asyncio.run_coroutine_threadsafe(coro, self._loop)

        try:
            return future.result(timeout=timeout)
        except FutureTimeoutError:
            # Отменяем задачу, чтобы не висела в памяти
            future.cancel()
            raise TimeoutError(f"Async operation timed out after {timeout}s")

    def run_async(self, coro: Any) -> Future:
        """Запланировать корутину на выполнение (неблокирующее).

        Returns:
            Future, из которой можно получить результат позже.
        """
        if self._shutdown_requested:
            raise RuntimeError("AsyncLoopManager is shutting down")
        return asyncio.run_coroutine_threadsafe(coro, self._loop)

    def stop(self) -> None:
        """Остановить event loop."""
        self._shutdown_requested = True
        self._loop.call_soon_threadsafe(self._loop.stop)

    @property
    def loop(self) -> asyncio.AbstractEventLoop:
        return self._loop


# ============================================================================
# McpClient
# ============================================================================


class McpClient:
    """Клиент для подключения к одному MCP-серверу через stdio.

    Управляет жизненным циклом подключения:
    - connect: запуск процесса, инициализация, получение инструментов
    - call_tool: вызов инструмента
    - disconnect: graceful shutdown процесса
    """

    def __init__(
        self,
        config: McpServerConfig,
        loop_manager: AsyncLoopManager | None = None,
    ) -> None:
        """
        Args:
            config: Конфигурация MCP-сервера.
            loop_manager: Менеджер event loop (по умолчанию глобальный).
        """
        self.config = config
        self._loop_manager = loop_manager or AsyncLoopManager.get_instance()

        # Async-ресурсы (живут на event loop)
        self._session: ClientSession | None = None
        self._exit_stack: AsyncExitStack | None = None
        self._read_stream: Any = None
        self._write_stream: Any = None

        # Состояние
        self._tools: list[McpToolDef] = []
        self._connected = False
        self._server_info: dict[str, str] | None = None

    # ---- Публичные синхронные методы ----

    @property
    def connected(self) -> bool:
        """Клиент подключён к серверу."""
        return self._connected

    @property
    def tools(self) -> list[McpToolDef]:
        """Список инструментов, полученных от сервера."""
        return list(self._tools)

    def connect(self) -> list[McpToolDef]:
        """Подключиться к MCP-серверу (синхронно).

        Returns:
            Список инструментов, предоставляемых сервером.

        Raises:
            ConnectionError: Если подключение не удалось.
            TimeoutError: Если превышен таймаут подключения.
        """
        return self._loop_manager.run(
            self._connect_async(),
            timeout=_DEFAULT_CONNECT_TIMEOUT,
        )

    def call_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
        timeout: float | None = _DEFAULT_TOOL_TIMEOUT,
    ) -> mcp_types.CallToolResult:
        """Вызвать инструмент на сервере (синхронно).

        Args:
            tool_name: Имя инструмента (оригинальное, от сервера).
            arguments: Аргументы вызова.
            timeout: Таймаут выполнения.

        Returns:
            CallToolResult от MCP SDK.

        Raises:
            RuntimeError: Если клиент не подключён.
            TimeoutError: Если превышен таймаут.
        """
        if not self._connected or not self._session:
            raise RuntimeError(
                f"MCP client '{self.config.name}' is not connected. "
                f"Call connect() first."
            )
        return self._loop_manager.run(
            self._call_tool_async(tool_name, arguments),
            timeout=timeout,
        )

    def disconnect(self) -> None:
        """Отключиться от сервера (синхронно).

        Безопасно вызывает повторно (идемпотентно).
        """
        if not self._connected:
            return
        try:
            self._loop_manager.run(
                self._disconnect_async(),
                timeout=_DEFAULT_SHUTDOWN_TIMEOUT,
            )
        except Exception as e:
            logger.warning(
                "MCP disconnect %s: %s", self.config.name, e
            )
        finally:
            self._connected = False
            self._session = None
            self._exit_stack = None
            self._read_stream = None
            self._write_stream = None
            self._tools = []

    @property
    def server_info(self) -> dict[str, str] | None:
        """Информация о сервере (имя, версия)."""
        return self._server_info

    # ---- Асинхронные внутренние методы ----

    async def _connect_async(self) -> list[McpToolDef]:
        """Асинхронное подключение к серверу."""
        exit_stack = AsyncExitStack()

        try:
            # 1. Создаём параметры stdio-процесса
            merged_env: dict[str, str] = {}
            merged_env.update(os.environ)
            if self.config.env:
                merged_env.update(self.config.env)

            params = StdioServerParameters(
                command=self.config.command,
                args=self.config.args,
                env=merged_env,
                cwd=os.getcwd(),
            )

            # 2. Запускаем процесс и открываем транспорт
            transport = await exit_stack.enter_async_context(
                stdio_client(params)
            )
            read_stream, write_stream = transport

            # 3. Создаём клиентскую сессию
            session = await exit_stack.enter_async_context(
                ClientSession(read_stream, write_stream)
            )

            # 4. Инициализация (handshake с сервером)
            init_result = await session.initialize()
            self._server_info = {
                "name": init_result.serverInfo.name,
                "version": init_result.serverInfo.version or "unknown",
            }
            logger.info(
                "MCP connected to '%s' (server=%s v=%s)",
                self.config.name,
                self._server_info["name"],
                self._server_info["version"],
            )

            # 5. Получаем список инструментов
            tools_result = await session.list_tools()

            tool_defs: list[McpToolDef] = []
            for t in tools_result.tools:
                # Определяем read_only из annotations
                read_only = False
                if t.annotations and t.annotations.readOnlyHint is not None:
                    read_only = t.annotations.readOnlyHint

                tool_defs.append(
                    McpToolDef(
                        name=t.name,
                        description=t.description,
                        input_schema=t.inputSchema,
                        server_name=self.config.name,
                        read_only=read_only,
                    )
                )

            # Сохраняем состояние
            self._session = session
            self._exit_stack = exit_stack
            self._read_stream = read_stream
            self._write_stream = write_stream
            self._tools = tool_defs
            self._connected = True

            logger.info(
                "MCP server '%s' provides %d tools",
                self.config.name,
                len(tool_defs),
            )
            return tool_defs

        except Exception as e:
            # При ошибке закрываем exit_stack
            await exit_stack.aclose()
            raise ConnectionError(
                f"Failed to connect to MCP server '{self.config.name}': {e}"
            ) from e

    async def _call_tool_async(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None,
    ) -> mcp_types.CallToolResult:
        """Асинхронный вызов инструмента."""
        if not self._session:
            raise RuntimeError("Not connected")

        try:
            result = await self._session.call_tool(tool_name, arguments or {})
            return result
        except Exception as e:
            logger.error(
                "MCP tool call '%s' on '%s' failed: %s",
                tool_name,
                self.config.name,
                e,
            )
            raise

    async def _disconnect_async(self) -> None:
        """Асинхронное отключение."""
        if self._exit_stack:
            try:
                await self._exit_stack.aclose()
            except Exception as e:
                logger.debug("MCP exit_stack close: %s", e)
        self._connected = False
        self._session = None
        self._exit_stack = None
        self._read_stream = None
        self._write_stream = None

    def __repr__(self) -> str:
        status = "connected" if self._connected else "disconnected"
        return (
            f"McpClient(name='{self.config.name}', "
            f"command='{self.config.command}', "
            f"status={status})"
        )
