"""McpToolAdapter — адаптация MCP-инструментов к BaseTool.

McpToolAdapter реализует интерфейс BaseTool из tools/base.py,
позволяя MCP-инструментам регистрироваться в ToolRegistry
и вызываться через стандартный механизм ToolCall → execute().

Асинхронный вызов MCP SDK транслируется в синхронный через
AsyncLoopManager (выделенный event loop в daemon-треде).
"""

from __future__ import annotations

import json
import logging
from typing import Any

from my_code_python.mcp.client import AsyncLoopManager, McpClient
from my_code_python.mcp.normalization import build_mcp_tool_name
from my_code_python.mcp.types import McpToolDef
from my_code_python.tools.base import BaseTool, ToolResult

logger = logging.getLogger(__name__)


class McpToolAdapter(BaseTool):
    """Адаптер MCP-инструмента к интерфейсу BaseTool.

    Позволяет инструментам из MCP-серверов выглядеть как родные
    инструменты my-code: регистрируются в ToolRegistry, вызываются
    через ToolCall.execute(), возвращают ToolResult.

    Имя инструмента: mcp__{server}__{tool} (нормализованное).
    """

    def __init__(
        self,
        client: McpClient,
        tool_def: McpToolDef,
        loop_manager: AsyncLoopManager | None = None,
    ) -> None:
        """
        Args:
            client: Подключённый McpClient к серверу.
            tool_def: Определение инструмента от сервера.
            loop_manager: Менеджер event loop (по умолчанию глобальный).
        """
        self._client = client
        self._tool_def = tool_def
        self._loop_manager = loop_manager or AsyncLoopManager.get_instance()
        self._normalized_name = build_mcp_tool_name(
            tool_def.server_name,
            tool_def.name,
        )

    @property
    def name(self) -> str:
        """Нормализованное имя: mcp__{server}__{tool}."""
        return self._normalized_name

    @property
    def description(self) -> str:
        """Описание инструмента от MCP-сервера."""
        return self._tool_def.description or ""

    @property
    def parameters(self) -> dict[str, Any]:
        """JSON Schema параметров (inputSchema из MCP Tool).

        Приводит MCP-формат к формату, ожидаемому BaseTool.
        MCP использует поле 'inputSchema', BaseTool — 'parameters'.
        """
        return self._tool_def.input_schema

    @property
    def read_only(self) -> bool:
        """True если MCP-сервер пометил инструмент как read-only."""
        return self._tool_def.read_only

    @property
    def concurrent_safe(self) -> bool:
        """MCP-инструменты по умолчанию concurrent-safe.

        Если сервер не поддерживает параллелизм — можно переопределить
        в конфигурации сервера.
        """
        return True

    @property
    def cacheable(self) -> bool:
        """Кэшируем только read-only инструменты."""
        return self._tool_def.read_only

    @property
    def original_name(self) -> str:
        """Оригинальное имя инструмента (от MCP-сервера)."""
        return self._tool_def.name

    @property
    def server_name(self) -> str:
        """Имя MCP-сервера."""
        return self._tool_def.server_name

    def execute(self, **kwargs: Any) -> ToolResult:
        """Выполнить MCP-инструмент (синхронно, через async bridge).

        Args:
            **kwargs: Параметры вызова (из ToolCall.arguments).

        Returns:
            ToolResult с результатом или ошибкой.
        """
        tool_call_id = self._normalized_name

        if not self._client.connected:
            return ToolResult(
                tool_call_id=tool_call_id,
                content=(
                    f"❌ MCP сервер '{self._tool_def.server_name}' не подключён. "
                    f"Инструмент '{self._tool_def.name}' недоступен."
                ),
                is_error=True,
            )

        try:
            # Вызываем инструмент через async bridge
            mcp_result = self._loop_manager.run(
                self._client.call_tool(self._tool_def.name, kwargs),
            )

            # Форматируем результат
            content = self._format_mcp_result(mcp_result)

            return ToolResult(
                tool_call_id=tool_call_id,
                content=content,
                is_error=mcp_result.isError or False,
            )

        except TimeoutError:
            return ToolResult(
                tool_call_id=tool_call_id,
                content=(
                    f"❌ Таймаут MCP инструмента '{self._tool_def.name}' "
                    f"на сервере '{self._tool_def.server_name}'. "
                    f"Сервер может быть недоступен."
                ),
                is_error=True,
            )
        except ConnectionError as e:
            return ToolResult(
                tool_call_id=tool_call_id,
                content=(
                    f"❌ Ошибка подключения к MCP серверу "
                    f"'{self._tool_def.server_name}': {e}"
                ),
                is_error=True,
            )
        except Exception as e:
            logger.exception(
                "MCP tool '%s' on '%s' failed",
                self._tool_def.name,
                self._tool_def.server_name,
            )
            return ToolResult(
                tool_call_id=tool_call_id,
                content=(
                    f"❌ Ошибка MCP инструмента '{self._tool_def.name}' "
                    f"на сервере '{self._tool_def.server_name}': {e}"
                ),
                is_error=True,
            )

    def _format_mcp_result(self, mcp_result: Any) -> str:
        """Преобразовать MCP CallToolResult в строку.

        MCP результат может содержать:
        - TextContent: текстовые данные
        - ImageContent: изображения (base64)
        - EmbeddedResource: встроенные ресурсы
        - ResourceLink: ссылки на ресурсы
        - AudioContent: аудио

        Args:
            mcp_result: CallToolResult из MCP SDK.

        Returns:
            Строковое представление результата.
        """
        content_parts: list[str] = []

        if not hasattr(mcp_result, "content"):
            return str(mcp_result)

        for item in mcp_result.content:
            item_type = getattr(item, "type", "unknown")

            if item_type == "text":
                content_parts.append(getattr(item, "text", ""))
            elif item_type == "resource":
                # Встроенный ресурс
                resource = getattr(item, "resource", None)
                if resource:
                    text = getattr(resource, "text", None)
                    blob = getattr(resource, "blob", None)
                    uri = getattr(resource, "uri", "")
                    mime_type = getattr(resource, "mimeType", "")

                    if text is not None:
                        content_parts.append(text)
                    elif blob is not None:
                        content_parts.append(
                            f"[Resource: {uri}] ({mime_type}, "
                            f"{len(blob)} bytes base64)"
                        )
                    else:
                        content_parts.append(f"[Resource: {uri}]")
                else:
                    content_parts.append("[Embedded resource]")
            elif item_type == "image":
                # Изображение в base64
                mime_type = getattr(item, "mimeType", "image/unknown")
                data = getattr(item, "data", "")
                content_parts.append(
                    f"[Image: {mime_type}, {len(data)} bytes base64]"
                )
            elif item_type == "audio":
                mime_type = getattr(item, "mimeType", "audio/unknown")
                data = getattr(item, "data", "")
                content_parts.append(
                    f"[Audio: {mime_type}, {len(data)} bytes base64]"
                )
            else:
                # Неизвестный тип — пытаемся сериализовать
                try:
                    if hasattr(item, "model_dump"):
                        content_parts.append(json.dumps(
                            item.model_dump(exclude_none=True),
                            ensure_ascii=False,
                        ))
                    else:
                        content_parts.append(str(item))
                except Exception:
                    content_parts.append(f"[Unknown content type: {item_type}]")

        return "\n".join(content_parts)

    def __repr__(self) -> str:
        return (
            f"McpToolAdapter(name='{self._normalized_name}', "
            f"server='{self._tool_def.server_name}', "
            f"read_only={self.read_only})"
        )
