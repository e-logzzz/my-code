"""Диспетчер JSON-RPC методов для Python sidecar.

Регистрирует все ~35 методов, которые Go-ядро может вызывать.
Использует lazy import для минимизации времени загрузки.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from my_code_python.server import JSONRPCServer, _to_json_compat

logger = logging.getLogger(__name__)


def _dataclass_to_dict(obj: Any) -> Any:
    """Конвертировать dataclass (или любой объект) в dict для JSON."""
    return _to_json_compat(obj)


def create_server() -> JSONRPCServer:
    """Создать и настроить JSON-RPC сервер со всеми методами."""
    server = JSONRPCServer()

    # =========================================================================
    # AST Analysis
    # =========================================================================
    def _ast_analyze(file_path: str) -> dict:
        from my_code_python.ast_analyzer import PythonASTAnalyzer
        analyzer = PythonASTAnalyzer()
        result = analyzer.analyze(file_path)
        return _dataclass_to_dict(result)

    server.register("ast.analyze", _ast_analyze)

    # =========================================================================
    # Git Commands
    # =========================================================================
    def _git_is_repo() -> bool:
        from my_code_python.git_commands import is_git_repo
        return is_git_repo()

    server.register("git.is_repo", _git_is_repo)

    def _git_diff() -> dict:
        from my_code_python.git_commands import get_diff
        return _dataclass_to_dict(get_diff())

    server.register("git.diff", _git_diff)

    def _git_commit(message: str) -> dict:
        from my_code_python.git_commands import create_commit
        return _dataclass_to_dict(create_commit(message))

    server.register("git.commit", _git_commit)

    def _git_create_pr() -> dict:
        from my_code_python.git_commands import create_pr
        return _dataclass_to_dict(create_pr())

    server.register("git.create_pr", _git_create_pr)

    # =========================================================================
    # Ollama Manager
    # =========================================================================
    def _ollama_check_running(base_url: str = "") -> bool:
        from my_code_python.ollama_manager import check_ollama_running
        return check_ollama_running(base_url or None)

    server.register("ollama.check_running", _ollama_check_running)

    def _ollama_ensure(
        base_url: str = "",
        timeout: int = 30,
        model: str | None = None,
        auto_start: bool = True,
    ) -> list[str]:
        from my_code_python.ollama_manager import ensure_ollama
        return ensure_ollama(base_url or None, timeout, model, auto_start)

    server.register("ollama.ensure", _ollama_ensure)

    def _ollama_ensure_model(
        model_name: str,
        base_url: str = "",
        auto_pull: bool = False,
    ) -> bool:
        from my_code_python.ollama_manager import ensure_model
        return ensure_model(model_name, base_url or None, auto_pull)

    server.register("ollama.ensure_model", _ollama_ensure_model)

    def _ollama_get_models(base_url: str = "") -> list[str]:
        from my_code_python.ollama_manager import get_ollama_models
        return get_ollama_models(base_url or None)

    server.register("ollama.get_models", _ollama_get_models)

    def _ollama_find_binary() -> str | None:
        from my_code_python.ollama_manager import find_ollama_binary
        return find_ollama_binary()

    server.register("ollama.find_binary", _ollama_find_binary)

    # =========================================================================
    # Project Context
    # =========================================================================
    def _project_context_find(max_size: int = 10000) -> dict | None:
        from my_code_python.project_context import find_project_context
        ctx = find_project_context(max_size=max_size)
        if ctx is None:
            return None
        return _dataclass_to_dict(ctx)

    server.register("project_context.find", _project_context_find)

    # =========================================================================
    # File Diff
    # =========================================================================
    _diff_tracker = None

    def _get_diff_tracker():
        nonlocal _diff_tracker
        if _diff_tracker is None:
            from my_code_python.file_diff import DiffTracker
            _diff_tracker = DiffTracker()
        return _diff_tracker

    def _file_diff_snapshot_before(file_path: str) -> None:
        _get_diff_tracker().snapshot_before(file_path)

    server.register("file_diff.snapshot_before", _file_diff_snapshot_before)

    def _file_diff_record_change(
        file_path: str,
        new_content: str,
        tool_name: str = "edit",
    ) -> dict | None:
        result = _get_diff_tracker().record_change(file_path, new_content, tool_name)
        if result is None:
            return None
        return _dataclass_to_dict(result)

    server.register("file_diff.record_change", _file_diff_record_change)

    def _file_diff_get_session_diffs() -> list[dict]:
        diffs = _get_diff_tracker().get_session_diffs()
        return _to_json_compat(diffs)

    server.register("file_diff.get_session_diffs", _file_diff_get_session_diffs)

    def _file_diff_clear() -> None:
        _get_diff_tracker().clear()

    server.register("file_diff.clear", _file_diff_clear)

    # =========================================================================
    # Permissions
    # =========================================================================
    _permission_checker = None

    def _get_permission_checker():
        nonlocal _permission_checker
        if _permission_checker is None:
            from my_code_python.permissions import PermissionChecker
            _permission_checker = PermissionChecker()
        return _permission_checker

    def _permissions_validate_input(tool_name: str, params: dict | None = None) -> list[str]:
        return _get_permission_checker().validate_input(tool_name, params or {})

    server.register("permissions.validate_input", _permissions_validate_input)

    def _permissions_check(
        tool_name: str,
        tool_read_only: bool = False,
        tool_params: dict | None = None,
        plan_file: str = "",
    ) -> str:
        decision = _get_permission_checker().check(
            tool_name, tool_read_only, tool_params or {}, plan_file
        )
        return decision.value

    server.register("permissions.check", _permissions_check)

    # =========================================================================
    # Security
    # =========================================================================
    def _security_scan_text(text: str, source_name: str = "") -> str | None:
        from my_code_python.security.injection_detector import scan_text
        result = scan_text(text, source_name)
        return result

    server.register("security.scan_text", _security_scan_text)

    # =========================================================================
    # Session History
    # =========================================================================
    _session_history = None

    def _get_session_history():
        nonlocal _session_history
        if _session_history is None:
            from my_code_python.session.history import SessionHistory
            _session_history = SessionHistory()
        return _session_history

    def _session_list(limit: int = 20) -> list[dict]:
        sessions = _get_session_history().list_sessions(limit=limit)
        return _to_json_compat(sessions)

    server.register("session.list", _session_list)

    def _session_save(
        messages: list[dict],
        model: str,
        provider: str,
        session_id: str | None = None,
    ) -> str:
        # Конвертируем dict → LLMMessage
        from my_code_python.llm import LLMMessage
        msg_list: list[LLMMessage] = []
        for msg in messages:
            llm_msg = LLMMessage(
                role=msg.get("role", "user"),
                content=msg.get("content", ""),
                tool_call_id=msg.get("tool_call_id"),
                name=msg.get("name"),
            )
            # tool_calls — передаём как есть (JSON совместимо)
            if msg.get("tool_calls"):
                llm_msg.tool_calls = msg["tool_calls"]
            msg_list.append(llm_msg)

        sid = _get_session_history().save_session(
            messages=msg_list,
            model=model,
            provider=provider,
            session_id=session_id,
        )
        return sid

    server.register("session.save", _session_save)

    def _session_load(session_id: str) -> list[dict] | None:
        from my_code_python.llm import LLMMessage
        messages = _get_session_history().load_session(session_id)
        if messages is None:
            return None
        result: list[dict] = []
        for msg in messages:
            entry: dict = {
                "role": msg.role,
                "content": msg.content,
            }
            if msg.tool_call_id:
                entry["tool_call_id"] = msg.tool_call_id
            if msg.name:
                entry["name"] = msg.name
            if msg.tool_calls:
                from my_code_python.tools.types import ToolCall
                entry["tool_calls"] = [
                    {
                        "id": tc.id if isinstance(tc, ToolCall) else tc.get("id", ""),
                        "type": tc.type if isinstance(tc, ToolCall) else tc.get("type", "function"),
                        "function": {
                            "name": tc.function.name if isinstance(tc, ToolCall) and tc.function else tc.get("function", {}).get("name", ""),
                            "arguments": tc.function.arguments if isinstance(tc, ToolCall) and tc.function else tc.get("function", {}).get("arguments", "{}"),
                        },
                    }
                    for tc in (msg.tool_calls or [])
                ]
            result.append(entry)
        return result

    server.register("session.load", _session_load)

    def _session_delete(session_id: str) -> bool:
        return _get_session_history().delete_session(session_id)

    server.register("session.delete", _session_delete)

    def _session_search(query: str, limit: int = 10) -> list[dict]:
        sessions = _get_session_history().search(query, limit=limit)
        return _to_json_compat(sessions)

    server.register("session.search", _session_search)

    def _session_rename(session_id: str, title: str) -> bool:
        return _get_session_history().rename_session(session_id, title)

    server.register("session.rename", _session_rename)

    def _session_checkpoints(session_id: str) -> list[str]:
        return _get_session_history().list_checkpoints(session_id)

    server.register("session.checkpoints", _session_checkpoints)

    def _session_restore_checkpoint(checkpoint_path: str) -> str | None:
        return _get_session_history().restore_checkpoint(checkpoint_path)

    server.register("session.restore_checkpoint", _session_restore_checkpoint)

    # =========================================================================
    # Memory System
    # =========================================================================
    def _memory_list(scope: str = "project") -> list[dict]:
        from my_code_python.memory.store import load_index
        entries = load_index(scope=scope)
        return _to_json_compat(entries)

    server.register("memory.list", _memory_list)

    def _memory_save(entry: dict) -> None:
        from my_code_python.memory.store import save_memory
        save_memory(
            name=entry.get("name", ""),
            content=entry.get("content", ""),
            type_name=entry.get("type", "fact"),
            scope=entry.get("scope", "project"),
            tags=entry.get("tags", []),
        )

    server.register("memory.save", _memory_save)

    def _memory_search(query: str) -> list[dict]:
        from my_code_python.memory.store import search_memories
        results = search_memories(query)
        return _to_json_compat(results)

    server.register("memory.search", _memory_search)

    def _memory_delete(name: str, scope: str = "project") -> bool:
        from my_code_python.memory.store import delete_memory
        return delete_memory(name, scope=scope)

    server.register("memory.delete", _memory_delete)

    def _memory_consolidate() -> dict:
        from my_code_python.memory.consolidator import MemoryConsolidator
        consolidator = MemoryConsolidator()
        result = consolidator.consolidate()
        return _dataclass_to_dict(result)

    server.register("memory.consolidate", _memory_consolidate)

    def _memory_prune(max_age_days: int = 30, scope: str = "project") -> dict:
        from my_code_python.memory.consolidator import MemoryPruner
        pruner = MemoryPruner()
        result = pruner.prune(max_age_days=max_age_days, scope=scope)
        return _dataclass_to_dict(result)

    server.register("memory.prune", _memory_prune)

    # =========================================================================
    # Skill System
    # =========================================================================
    def _skill_list() -> list[dict]:
        from my_code_python.skill.loader import load_skills
        skills = load_skills()
        return _to_json_compat(skills)

    server.register("skill.list", _skill_list)

    # =========================================================================
    # MCP
    # =========================================================================
    def _mcp_list_tools() -> list[dict]:
        return []

    server.register("mcp.list_tools", _mcp_list_tools)

    def _mcp_call_tool(name: str, args: dict | None = None) -> str:
        return json.dumps({"error": f"MCP tool '{name}' not implemented in sidecar"})

    server.register("mcp.call_tool", _mcp_call_tool)

    # =========================================================================
    # Health check
    # =========================================================================
    def _ping() -> str:
        return "pong"

    server.register("ping", _ping)

    def _sidecar_info() -> dict:
        return {
            "version": "0.1.0",
            "methods": sorted(server._methods.keys()),
            "python_version": __import__("sys").version,
        }

    server.register("sidecar.info", _sidecar_info)

    print(f"  [sidecar] Registered {len(server._methods)} RPC methods", file=__import__("sys").stderr, flush=True)
    return server
