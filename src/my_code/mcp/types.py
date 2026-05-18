"""MCP type definitions — dataclasses and enums for MCP server config & state.

Содержит:
- McpTransportType: тип транспорта (stdio, sse, http, ws)
- McpServerStatus: статус подключения сервера
- McpServerConfig: конфигурация MCP-сервера
- McpToolDef: описание инструмента от MCP-сервера
- McpJsonConfig: корневой формат .mcp.json
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class McpTransportType(str, Enum):
    """Тип транспорта для MCP-сервера.

    Поддерживается stdio (запуск процесса) как основной транспорт.
    SSE, HTTP, WS — для удалённых серверов (зарезервировано).
    """

    STDIO = "stdio"
    SSE = "sse"
    HTTP = "http"
    WS = "ws"


class McpServerStatus(str, Enum):
    """Статус подключения MCP-сервера."""

    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    FAILED = "failed"
    DISABLED = "disabled"


@dataclass
class McpServerConfig:
    """Конфигурация одного MCP-сервера.

    Соответствует формату из .mcp.json:
    ```json
    {
      "command": "npx",
      "args": ["-y", "package"],
      "env": { "KEY": "value" },
      "transport": "stdio"
    }
    ```

    Для stdio-серверов обязательны command/args.
    Для remote-серверов (sse/http/ws) обязателен url.
    """

    name: str
    """Уникальное имя сервера (ключ в mcpServers)."""

    command: str = ""
    """Команда для запуска процесса (для stdio-транспорта)."""

    args: list[str] = field(default_factory=list)
    """Аргументы командной строки."""

    env: dict[str, str] | None = None
    """Переменные окружения для процесса (дополняют текущие)."""

    transport: McpTransportType = McpTransportType.STDIO
    """Тип транспорта."""

    url: str | None = None
    """URL для remote-транспортов (sse/http/ws)."""

    description: str = ""
    """Описание сервера (для UI/логов)."""

    @classmethod
    def from_dict(cls, name: str, data: dict[str, Any]) -> McpServerConfig:
        """Создать конфиг из распарсенного JSON.

        Args:
            name: Имя сервера (ключ в mcpServers).
            data: Словарь с полями конфига.

        Returns:
            McpServerConfig с заполненными полями.
        """
        raw_transport = data.get("type", "stdio")
        try:
            transport = McpTransportType(raw_transport)
        except ValueError:
            transport = McpTransportType.STDIO

        return cls(
            name=name,
            command=data.get("command", ""),
            args=data.get("args", []),
            env=data.get("env"),
            transport=transport,
            url=data.get("url"),
            description=data.get("description", ""),
        )

    def to_dict(self) -> dict[str, Any]:
        """Сериализовать в dict (для .mcp.json)."""
        result: dict[str, Any] = {
            "command": self.command,
            "args": self.args,
        }
        if self.env:
            result["env"] = self.env
        if self.transport != McpTransportType.STDIO:
            result["type"] = self.transport.value
        if self.url:
            result["url"] = self.url
        if self.description:
            result["description"] = self.description
        return result


@dataclass
class McpToolDef:
    """Описание инструмента, полученное от MCP-сервера через list_tools.

    Хранит оригинальное имя (как его назвал сервер) и ссылку на сервер.
    """

    name: str
    """Оригинальное имя инструмента (от сервера, например 'read_file')."""

    description: str | None
    """Описание инструмента (может быть None)."""

    input_schema: dict[str, Any]
    """JSON Schema входных параметров (поле inputSchema из Tool)."""

    server_name: str
    """Имя сервера, предоставившего инструмент."""

    read_only: bool = False
    """True если сервер пометил инструмент как read-only (annotation)."""


@dataclass
class McpJsonConfig:
    """Корневой конфиг .mcp.json.

    Формат:
    ```json
    {
      "mcpServers": {
        "server-name": { "command": "...", "args": [...] }
      }
    }
    ```
    """

    mcp_servers: dict[str, McpServerConfig] = field(default_factory=dict)
    """Словарь серверов: имя -> конфиг."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> McpJsonConfig:
        """Создать из сырого JSON-словаря."""
        raw_servers = data.get("mcpServers", {})
        servers: dict[str, McpServerConfig] = {}
        for name, cfg in raw_servers.items():
            if isinstance(cfg, dict):
                servers[name] = McpServerConfig.from_dict(name, cfg)
        return cls(mcp_servers=servers)
