"""Tests for the MCP module — типы, нормализация, конфиг, реестр."""

from __future__ import annotations

import tempfile
from pathlib import Path


from my_code.mcp.connection_manager import ConnectionManager
from my_code.mcp.normalization import (
    build_mcp_tool_name,
    get_mcp_prefix,
    mcp_info_from_string,
    normalize_name_for_mcp,
)
from my_code.mcp.registry import McpRegistry
from my_code.mcp.server_config import (
    find_mcp_json,
    load_config_from_dict,
    load_config_from_path,
)
from my_code.mcp.types import (
    McpJsonConfig,
    McpServerConfig,
    McpServerStatus,
    McpToolDef,
    McpTransportType,
)


# ============================================================================
# Normalization Tests
# ============================================================================


class TestNormalization:
    def test_normalize_simple(self):
        assert normalize_name_for_mcp("My Server!") == "My_Server"

    def test_normalize_with_dots_and_slashes(self):
        assert normalize_name_for_mcp("github.com/my-tool") == "github_com_my-tool"

    def test_normalize_double_underscores(self):
        assert normalize_name_for_mcp("hello__world") == "hello_world"

    def test_normalize_already_clean(self):
        assert normalize_name_for_mcp("simple_name") == "simple_name"

    def test_normalize_leading_trailing_underscores(self):
        assert normalize_name_for_mcp("__hello__") == "hello"

    def test_build_tool_name_with_dash(self):
        assert (
            build_mcp_tool_name("my-server", "read_file")
            == "mcp__my-server__read_file"
        )

    def test_build_tool_name_with_spaces(self):
        assert (
            build_mcp_tool_name("GitHub Tools", "create-issue")
            == "mcp__GitHub_Tools__create-issue"
        )

    def test_get_mcp_prefix(self):
        assert get_mcp_prefix("test") == "mcp__test__"
        assert get_mcp_prefix("my-server") == "mcp__my-server__"

    def test_mcp_info_from_string_valid(self):
        result = mcp_info_from_string("mcp__server__tool")
        assert result == {"server_name": "server", "tool_name": "tool"}

    def test_mcp_info_from_string_invalid(self):
        assert mcp_info_from_string("think") is None
        assert mcp_info_from_string("") is None

    def test_mcp_info_from_string_with_dashes(self):
        result = mcp_info_from_string("mcp__my_server__read_file")
        assert result == {"server_name": "my_server", "tool_name": "read_file"}

    def test_mcp_info_from_string_no_tool(self):
        assert mcp_info_from_string("mcp__server") is None


# ============================================================================
# Types Tests
# ============================================================================


class TestTypes:
    def test_mcp_server_config_from_dict_stdio(self):
        config = McpServerConfig.from_dict(
            "test-server",
            {
                "command": "npx",
                "args": ["-y", "some-package"],
                "env": {"KEY": "value"},
            },
        )
        assert config.name == "test-server"
        assert config.command == "npx"
        assert config.args == ["-y", "some-package"]
        assert config.env == {"KEY": "value"}
        assert config.transport == McpTransportType.STDIO

    def test_mcp_server_config_from_dict_sse(self):
        config = McpServerConfig.from_dict(
            "remote-server",
            {
                "type": "sse",
                "url": "https://example.com/mcp",
            },
        )
        assert config.name == "remote-server"
        assert config.transport == McpTransportType.SSE
        assert config.url == "https://example.com/mcp"

    def test_mcp_server_config_roundtrip(self):
        original = McpServerConfig(
            name="test",
            command="python",
            args=["-m", "server"],
            env={"KEY": "val"},
        )
        d = original.to_dict()
        restored = McpServerConfig.from_dict("test", d)
        assert restored.command == original.command
        assert restored.args == original.args
        assert restored.env == original.env

    def test_mcp_json_config_from_dict(self):
        json_cfg = McpJsonConfig.from_dict(
            {
                "mcpServers": {
                    "fs": {
                        "command": "npx",
                        "args": ["-y", "server"],
                    },
                },
            },
        )
        assert "fs" in json_cfg.mcp_servers
        assert json_cfg.mcp_servers["fs"].command == "npx"

    def test_mcp_json_config_empty(self):
        json_cfg = McpJsonConfig.from_dict({})
        assert len(json_cfg.mcp_servers) == 0

    def test_mcp_tool_def_creation(self):
        tool = McpToolDef(
            name="read_file",
            description="Read a file",
            input_schema={"type": "object", "properties": {}},
            server_name="filesystem",
            read_only=True,
        )
        assert tool.name == "read_file"
        assert tool.server_name == "filesystem"
        assert tool.read_only is True


# ============================================================================
# Registry Tests
# ============================================================================


class TestMcpRegistry:
    def test_register_server(self):
        reg = McpRegistry()
        reg.register_server("test", McpServerStatus.CONNECTED)
        assert reg.get_server_status("test") == McpServerStatus.CONNECTED
        assert "test" in reg.server_names

    def test_register_tool(self):
        reg = McpRegistry()
        tool = McpToolDef(
            name="read",
            description="Read",
            input_schema={},
            server_name="fs",
        )
        name = reg.register_tool(tool)
        assert name == "mcp__fs__read"
        assert reg.get_tool_def("mcp__fs__read") is not None

    def test_register_tools_bulk(self):
        reg = McpRegistry()
        tools = [
            McpToolDef(name="read", description="", input_schema={}, server_name="fs"),
            McpToolDef(name="write", description="", input_schema={}, server_name="fs"),
        ]
        names = reg.register_tools("fs", tools)
        assert len(names) == 2
        assert "mcp__fs__read" in names

    def test_unregister_server_removes_tools(self):
        reg = McpRegistry()
        reg.register_server("fs", McpServerStatus.CONNECTED)
        tool = McpToolDef(
            name="read",
            description="",
            input_schema={},
            server_name="fs",
        )
        reg.register_tool(tool)
        assert len(reg.all_tool_defs) == 1

        reg.unregister_server("fs")
        assert len(reg.all_tool_defs) == 0

    def test_get_server_tools(self):
        reg = McpRegistry()
        reg.register_server("fs", McpServerStatus.CONNECTED)
        tools = [
            McpToolDef(name="a", description="", input_schema={}, server_name="fs"),
            McpToolDef(name="b", description="", input_schema={}, server_name="fs"),
        ]
        reg.register_tools("fs", tools)
        server_tools = reg.get_server_tools("fs")
        assert len(server_tools) == 2

    def test_status_properties(self):
        reg = McpRegistry()
        reg.register_server("a", McpServerStatus.CONNECTED)
        reg.register_server("b", McpServerStatus.FAILED)
        reg.register_server("c", McpServerStatus.DISCONNECTED)

        assert "a" in reg.connected_servers
        assert "b" in reg.failed_servers
        assert len(reg.status_summary) == 3


# ============================================================================
# Config Loading Tests
# ============================================================================


class TestServerConfig:
    def test_load_config_from_dict(self):
        config = load_config_from_dict(
            {
                "mcpServers": {
                    "test": {
                        "command": "echo",
                        "args": ["hello"],
                    },
                },
            },
        )
        assert len(config.mcp_servers) == 1
        assert config.mcp_servers["test"].command == "echo"

    def test_load_config_from_path_not_found(self):
        # Non-existent file should return None
        result = load_config_from_path("/tmp/nonexistent/.mcp.json")
        assert result is None

    def test_load_config_from_path_invalid_json(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False,
        ) as f:
            f.write("not json")
            path = f.name

        try:
            result = load_config_from_path(path)
            assert result is None
        finally:
            Path(path).unlink(missing_ok=True)

    def test_find_mcp_json_not_found(self):
        result = find_mcp_json("/tmp")
        assert result is None

    def test_env_var_expansion(self):
        import os

        os.environ["_MCP_TEST_VAR"] = "test_value"
        try:
            config = load_config_from_dict(
                {
                    "mcpServers": {
                        "test": {
                            "command": "echo",
                            "args": ["${_MCP_TEST_VAR}"],
                        },
                    },
                },
            )
            assert config.mcp_servers["test"].args == ["test_value"]
        finally:
            os.environ.pop("_MCP_TEST_VAR", None)


# ============================================================================
# Connection Manager Tests
# ============================================================================


class TestConnectionManager:
    def test_empty_manager(self):
        cm = ConnectionManager()
        assert cm.names == []
        assert cm.connected_names == []

    def test_status_for_unknown_server(self):
        cm = ConnectionManager()
        assert cm.get_status("unknown") == McpServerStatus.DISCONNECTED

    def test_disconnect_nonexistent(self):
        cm = ConnectionManager()
        cm.disconnect("nonexistent")  # Should not raise
        assert True
