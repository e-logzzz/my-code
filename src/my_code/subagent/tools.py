"""Sub-agent tools for the agent loop.

These tools allow the main agent (or another sub-agent) to:
- Spawn sub-agents (AgentTool)
- Send messages to running sub-agents (SendMessageTool)
- Check sub-agent status/results (CheckAgentResultTool)
- List all sub-agent tasks (ListAgentTasksTool)
- List available agent types (ListAgentTypesTool)
"""

from __future__ import annotations

import logging
from typing import Optional, TYPE_CHECKING

from my_code.subagent.definitions import (
    load_agent_definitions,
)
from my_code.tools.base import BaseTool, ToolResult

if TYPE_CHECKING:
    from my_code.subagent.manager import SubAgentManager, SubAgentTask

logger = logging.getLogger(__name__)


# ============================================================================
# AgentTool — spawn a sub-agent
# ============================================================================


class AgentTool(BaseTool):
    """Spawn a sub-agent to work on a delegated task.

    The sub-agent runs in its own thread with its own AgentLoop,
    LLM provider, and a restricted tool set based on agent type.
    """

    def __init__(self, manager: SubAgentManager) -> None:
        """Initialize AgentTool.

        Args:
            manager: The SubAgentManager used to spawn tasks.
        """
        self._manager = manager

    @property
    def name(self) -> str:
        return "subagent_spawn"

    @property
    def description(self) -> str:
        return (
            "Spawn a sub-agent to work on a subtask in parallel. "
            "The sub-agent gets its own LLM context and tool set. "
            "Use this for: code review, research, testing, or any task "
            "that benefits from an isolated agent loop. "
            "Returns the task ID — use check_agent_result to get the result later."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "prompt": {
                    "type": "string",
                    "description": (
                        "The task description for the sub-agent. Be specific "
                        "and include all necessary context."
                    ),
                },
                "agent_type": {
                    "type": "string",
                    "description": (
                        "Type of agent to spawn. "
                        "Use list_agent_types() to see available options. "
                        "Examples: 'coder', 'reviewer', 'researcher', 'tester', "
                        "'general-purpose'."
                    ),
                    "default": "general-purpose",
                },
                "name": {
                    "type": "string",
                    "description": (
                        "Optional human-readable name for the task "
                        "(e.g., 'review-module-x'). Useful for tracking."
                    ),
                    "default": "",
                },
            },
            "required": ["prompt"],
        }

    @property
    def read_only(self) -> bool:
        return False

    @property
    def concurrent_safe(self) -> bool:
        return False

    @property
    def cacheable(self) -> bool:
        return False

    def execute(
        self,
        prompt: str,
        agent_type: str = "general-purpose",
        name: str = "",
    ) -> ToolResult:
        """Spawn a sub-agent task.

        Args:
            prompt: Task description for the sub-agent.
            agent_type: Name of the agent definition to use.
            name: Optional human-readable task name.

        Returns:
            ToolResult with the task ID.
        """
        # Load agent definitions
        agents = load_agent_definitions()
        agent_def = agents.get(agent_type)

        if agent_def is None:
            available = ", ".join(sorted(agents.keys()))
            return ToolResult(
                tool_call_id="subagent_spawn",
                content=(
                    f"❌ Unknown agent type: '{agent_type}'.\n"
                    f"Available types: {available}"
                ),
                is_error=True,
            )

        try:
            task = self._manager.spawn(
                prompt=prompt,
                agent_def=agent_def,
                depth=0,
                name=name or f"{agent_type}-task",
            )

            return ToolResult(
                tool_call_id="subagent_spawn",
                content=(
                    f"✅ Sub-agent spawned!\n"
                    f"  Type: {agent_type}\n"
                    f"  Task ID: {task.id}\n"
                    f"  Name: {task.name}\n"
                    f"  Status: {task.status}\n\n"
                    f"Use check_agent_result with task_id '{task.id}' "
                    f"to retrieve the result when done."
                ),
            )
        except ValueError as e:
            return ToolResult(
                tool_call_id="subagent_spawn",
                content=f"❌ {e}",
                is_error=True,
            )
        except Exception as e:
            logger.exception("Failed to spawn sub-agent")
            return ToolResult(
                tool_call_id="subagent_spawn",
                content=f"❌ Failed to spawn sub-agent: {e}",
                is_error=True,
            )


# ============================================================================
# SendMessageTool — send message to a running sub-agent
# ============================================================================


class SendMessageTool(BaseTool):
    """Send a message to a running sub-agent."""

    def __init__(self, manager: SubAgentManager) -> None:
        """Initialize SendMessageTool.

        Args:
            manager: The SubAgentManager managing the target tasks.
        """
        self._manager = manager

    @property
    def name(self) -> str:
        return "subagent_send_message"

    @property
    def description(self) -> str:
        return (
            "Send a message or instruction to a running sub-agent. "
            "The sub-agent will receive the message between tool call rounds. "
            "Use this to provide additional context, clarify requirements, "
            "or redirect the sub-agent's focus."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "target": {
                    "type": "string",
                    "description": (
                        "Task ID of the sub-agent to message. "
                        "Get it from subagent_spawn return value or list_agent_tasks."
                    ),
                },
                "message": {
                    "type": "string",
                    "description": "The message content to send.",
                },
            },
            "required": ["target", "message"],
        }

    @property
    def read_only(self) -> bool:
        return False

    @property
    def concurrent_safe(self) -> bool:
        return True

    @property
    def cacheable(self) -> bool:
        return False

    def execute(self, target: str, message: str) -> ToolResult:
        """Send a message to a running sub-agent.

        Args:
            target: Task ID or name to send the message to.
            message: Message content.

        Returns:
            ToolResult indicating delivery status.
        """
        delivered = self._manager.send_message(target, message)
        if delivered:
            return ToolResult(
                tool_call_id="subagent_send_message",
                content=f"✅ Message sent to task '{target[:12]}...'",
            )
        else:
            return ToolResult(
                tool_call_id="subagent_send_message",
                content=f"❌ Task '{target[:12]}...' not found. "
                f"Use list_agent_tasks to see active tasks.",
                is_error=True,
            )


# ============================================================================
# CheckAgentResultTool — check status/result of a sub-agent task
# ============================================================================


class CheckAgentResultTool(BaseTool):
    """Check the status and result of a previously spawned sub-agent task."""

    def __init__(self, manager: SubAgentManager) -> None:
        """Initialize CheckAgentResultTool.

        Args:
            manager: The SubAgentManager tracking the tasks.
        """
        self._manager = manager

    @property
    def name(self) -> str:
        return "check_agent_result"

    @property
    def description(self) -> str:
        return (
            "Check the status and result of a sub-agent task. "
            "Returns the current status (pending/running/completed/failed/cancelled) "
            "and the result text if the task has completed. "
            "Use this after subagent_spawn to retrieve the sub-agent's output."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "task_id": {
                    "type": "string",
                    "description": (
                        "The task ID returned by subagent_spawn."
                    ),
                },
                "wait": {
                    "type": "boolean",
                    "description": (
                        "If true, block and wait for the task to complete "
                        "(up to 120 seconds). If false, return immediately "
                        "with current status."
                    ),
                    "default": False,
                },
            },
            "required": ["task_id"],
        }

    @property
    def read_only(self) -> bool:
        return True

    @property
    def concurrent_safe(self) -> bool:
        return True

    @property
    def cacheable(self) -> bool:
        return False

    def execute(self, task_id: str, wait: bool = False) -> ToolResult:
        """Check the status/result of a sub-agent task.

        Args:
            task_id: The task ID to check.
            wait: Whether to wait for completion.

        Returns:
            ToolResult with status and optionally the result.
        """
        # Resolve: the task_id might be a short prefix — find matching task
        task = self._find_task(task_id)
        if task is None:
            return ToolResult(
                tool_call_id="check_agent_result",
                content=f"❌ Task '{task_id[:16]}...' not found.",
                is_error=True,
            )

        if wait and task.status in ("pending", "running"):
            self._manager.wait(task.id, timeout=120)

        status_line = f"📋 Task: {task.id[:12]}..."
        name_line = f"  Name: {task.name}"
        status = f"  Status: **{task.status}**"
        depth_line = f"  Depth: {task.depth}"

        lines = [status_line, name_line, status, depth_line]

        if task.status == "completed" and task.result:
            # Truncate long results
            result = task.result
            if len(result) > 2000:
                result = result[:2000] + "\n\n... (result truncated)"
            lines.append(f"\n  Result:\n{result}")
        elif task.status == "failed" and task.result:
            lines.append(f"\n  Error:\n{task.result[:1000]}")
        elif task.status == "running":
            lines.append("\n  ⏳ Task is still running. Check back later or use wait=true.")

        return ToolResult(
            tool_call_id="check_agent_result",
            content="\n".join(lines),
        )

    def _find_task(self, task_id_or_prefix: str) -> Optional[SubAgentTask]:
        """Find a task by full ID or prefix.

        Args:
            task_id_or_prefix: Full task ID or a prefix.

        Returns:
            Matching SubAgentTask or None.
        """
        tasks = self._manager.list_tasks()
        # Exact match first
        for t in tasks:
            if t.id == task_id_or_prefix:
                return t
        # Prefix match
        for t in tasks:
            if t.id.startswith(task_id_or_prefix):
                return t
        # Name match
        for t in tasks:
            if t.name == task_id_or_prefix:
                return t
        return None


# ============================================================================
# ListAgentTasksTool — list all sub-agent tasks
# ============================================================================


class ListAgentTasksTool(BaseTool):
    """List all tracked sub-agent tasks with their statuses."""

    def __init__(self, manager: SubAgentManager) -> None:
        """Initialize ListAgentTasksTool.

        Args:
            manager: The SubAgentManager tracking the tasks.
        """
        self._manager = manager

    @property
    def name(self) -> str:
        return "list_agent_tasks"

    @property
    def description(self) -> str:
        return (
            "List all spawned sub-agent tasks and their current statuses. "
            "Use this to monitor progress, find task IDs for check_agent_result, "
            "and see which sub-agents are still running."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "status_filter": {
                    "type": "string",
                    "description": (
                        "Optional filter: 'running', 'completed', 'failed', "
                        "'cancelled', 'pending'. If empty, shows all tasks."
                    ),
                    "default": "",
                },
            },
            "required": [],
        }

    @property
    def read_only(self) -> bool:
        return True

    @property
    def concurrent_safe(self) -> bool:
        return True

    @property
    def cacheable(self) -> bool:
        return False

    def execute(self, status_filter: str = "") -> ToolResult:
        """List all sub-agent tasks.

        Args:
            status_filter: Optional status filter.

        Returns:
            ToolResult with the task list.
        """
        tasks = self._manager.list_tasks()

        if status_filter:
            tasks = [t for t in tasks if t.status == status_filter]

        if not tasks:
            if status_filter:
                return ToolResult(
                    tool_call_id="list_agent_tasks",
                    content=f"No tasks with status '{status_filter}'.",
                )
            return ToolResult(
                tool_call_id="list_agent_tasks",
                content="No sub-agent tasks tracked.",
            )

        lines = [f"📋 Sub-agent tasks ({len(tasks)}):\n"]
        for t in sorted(tasks, key=lambda x: x.status):
            rid = t.id[:12]
            name = t.name or "unnamed"
            status_icon = {
                "pending": "⏳",
                "running": "🔄",
                "completed": "✅",
                "failed": "❌",
                "cancelled": "🚫",
            }.get(t.status, "❓")
            lines.append(
                f"  {status_icon} [{rid}] {name}\n"
                f"     Status: {t.status}, Depth: {t.depth}"
            )

        return ToolResult(
            tool_call_id="list_agent_tasks",
            content="\n".join(lines),
        )


# ============================================================================
# ListAgentTypesTool — list available agent types
# ============================================================================


class ListAgentTypesTool(BaseTool):
    """List all available agent type definitions."""

    @property
    def name(self) -> str:
        return "list_agent_types"

    @property
    def description(self) -> str:
        return (
            "List all available agent types that can be spawned with "
            "subagent_spawn. Each agent type has a specific system prompt "
            "and tool set. Use this to discover what agents are available."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {},
            "required": [],
        }

    @property
    def read_only(self) -> bool:
        return True

    @property
    def concurrent_safe(self) -> bool:
        return True

    @property
    def cacheable(self) -> bool:
        return True

    def execute(self) -> ToolResult:
        """List available agent types.

        Returns:
            ToolResult with the agent type descriptions.
        """
        agents = load_agent_definitions()

        if not agents:
            return ToolResult(
                tool_call_id="list_agent_types",
                content="No agent types found.",
            )

        lines = ["📋 Available agent types:\n"]
        for name in sorted(agents.keys()):
            agent = agents[name]
            source_icon = {"builtin": "📦", "user": "👤", "project": "🏗️"}.get(
                agent.source, "📄"
            )
            tools_str = ", ".join(agent.tools) if agent.tools else "all tools"
            model_str = f" ({agent.model})" if agent.model else ""
            lines.append(
                f"  {source_icon} **{name}**{model_str}\n"
                f"     {agent.description}\n"
                f"     Tools: {tools_str}"
            )

        return ToolResult(
            tool_call_id="list_agent_types",
            content="\n".join(lines),
        )
