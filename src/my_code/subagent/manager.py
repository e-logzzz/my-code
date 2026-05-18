"""Threaded sub-agent system for spawning nested agent loops.

Allows the main agent to delegate tasks to sub-agents running in parallel
threads, each with their own AgentLoop, LLM provider, and tool registry.
"""

from __future__ import annotations

import logging
import queue
import threading
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Optional, TYPE_CHECKING

from my_code.agent import AgentLoop
from my_code.config import Config
from my_code.llm import (
    BaseLLMProvider,
    LLMMessage,
    OpenAICompatibleProvider,
    OllamaProvider,
)
from my_code.tools import ToolRegistry

if TYPE_CHECKING:
    from my_code.subagent.definitions import AgentDefinition

logger = logging.getLogger(__name__)


@dataclass
class SubAgentTask:
    """Represents a single sub-agent task."""

    id: str
    prompt: str
    status: str = "pending"  # pending | running | completed | failed | cancelled
    result: Optional[str] = None
    depth: int = 0
    name: str = ""
    worktree_path: str = ""
    worktree_branch: str = ""
    _cancel_flag: threading.Event = field(default_factory=threading.Event)
    _future: Optional[Future] = None
    _inbox: queue.Queue = field(default_factory=queue.Queue)


# ============================================================================
# Provider factory helpers
# ============================================================================


def _create_provider(config: Config) -> BaseLLMProvider:
    """Create an LLM provider from config.

    Args:
        config: Application config with LLM settings.

    Returns:
        Configured LLM provider instance.
    """
    llm_cfg = config.llm
    if llm_cfg.provider.lower() == "ollama":
        return OllamaProvider(
            model=llm_cfg.model,
            base_url=llm_cfg.base_url or "http://localhost:11434",
            num_ctx=llm_cfg.num_ctx,
            num_gpu=llm_cfg.num_gpu,
            num_thread=llm_cfg.num_thread,
            preload_model=llm_cfg.preload_model,
            main_gpu=llm_cfg.main_gpu,
            temperature=llm_cfg.temperature,
            max_tokens=llm_cfg.max_tokens,
        )
    else:
        return OpenAICompatibleProvider(
            model=llm_cfg.model,
            api_key=llm_cfg.api_key,
            base_url=llm_cfg.base_url,
            max_tokens=llm_cfg.max_tokens,
            temperature=llm_cfg.temperature,
        )


def _create_tool_registry(
    agent_def: AgentDefinition,
    config: Config,
) -> ToolRegistry:
    """Create a ToolRegistry with tools allowed for this agent type.

    Args:
        agent_def: Agent definition specifying which tools are allowed.
        config: Application config (passed to tools that need it).

    Returns:
        Configured ToolRegistry with only the allowed tools.
    """
    from my_code.tools import (
        AstAnalyzeTool,
        BashTool,
        DocsSearchTool,
        EditTool,
        GlobTool,
        GrepTool,
        ReadTool,
        ThinkTool,
        WebFetchTool,
        WriteTool,
    )

    registry = ToolRegistry()

    # Map of tool name → constructor (lazy init)
    _ALL_TOOL_CLASSES: dict[str, type] = {
        "read": ReadTool,
        "write": WriteTool,
        "edit": EditTool,
        "glob": GlobTool,
        "grep": GrepTool,
        "think": ThinkTool,
        "bash": BashTool,
        "ast_analyze": AstAnalyzeTool,
        "web_fetch": WebFetchTool,
        "docs_search": DocsSearchTool,
    }

    # Determine which tools to register
    allowed = agent_def.tools if agent_def.tools else list(_ALL_TOOL_CLASSES.keys())

    for tool_name in allowed:
        cls = _ALL_TOOL_CLASSES.get(tool_name)
        if cls is None:
            logger.warning("Unknown tool '%s' in agent '%s', skipping", tool_name, agent_def.name)
            continue
        try:
            if tool_name == "bash":
                tool = cls(config=config)
            else:
                tool = cls()
            registry.register(tool)
        except Exception as e:
            logger.warning("Failed to register tool '%s': %s", tool_name, e)

    return registry


def _process_inbox(task: SubAgentTask) -> None:
    """Drain the inbox queue and handle incoming messages.

    Currently handles:
    - {"type": "cancel"} — sets cancel flag
    - {"type": "message", "content": "..."} — logged for future use

    Args:
        task: The task whose inbox to process.
    """
    while not task._inbox.empty():
        try:
            msg = task._inbox.get_nowait()
        except queue.Empty:
            break

        if not isinstance(msg, dict):
            continue

        msg_type = msg.get("type", "")
        if msg_type == "cancel":
            task._cancel_flag.set()
            logger.debug("Task %s: cancel requested", task.id)
        elif msg_type == "message":
            content = msg.get("content", "")
            logger.debug("Task %s: received message (%d chars)", task.id, len(content))
            # Messages are stored for retrieval via inbox inspection
            # Future: could append to agent's message history


def _sub_agent_worker(
    task: SubAgentTask,
    agent_def: AgentDefinition,
    config: Config,
) -> str:
    """Worker function executed in the thread pool.

    Creates an AgentLoop with its own provider and tool registry, runs
    the given prompt, and returns the result text.

    Args:
        task: Task descriptor with prompt, cancel flag, inbox.
        agent_def: Agent type definition (system prompt, tools list).
        config: Application configuration for LLM provider.

    Returns:
        The final response text from the agent loop.
    """
    logger.info(
        "Sub-agent '%s' [%s] starting (depth=%d): %.80s",
        agent_def.name,
        task.id[:8],
        task.depth,
        task.prompt,
    )

    try:
        task.status = "running"

        # Build initial messages
        messages: list[LLMMessage] = []
        if agent_def.system_prompt:
            messages.append(LLMMessage(role="system", content=agent_def.system_prompt))
        messages.append(LLMMessage(role="user", content=task.prompt))

        # Create provider and tool registry
        provider = _create_provider(config)

        # Determine model override
        if agent_def.model:
            provider.model = agent_def.model

        registry = _create_tool_registry(agent_def, config)

        # Check cancel before starting
        if task._cancel_flag.is_set():
            task.status = "cancelled"
            return "[cancelled]"

        _process_inbox(task)
        if task._cancel_flag.is_set():
            task.status = "cancelled"
            return "[cancelled]"

        # Define callback to check inbox after each tool result
        def _on_tool_result(_result: Any) -> None:
            _process_inbox(task)

        # Create agent loop
        loop = AgentLoop(
            provider=provider,
            tool_registry=registry,
            on_tool_result=_on_tool_result,
        )

        # Run the loop
        response = loop.run(messages)

        # Check cancel after run completes
        if task._cancel_flag.is_set():
            task.status = "cancelled"
            return "[cancelled]"

        result_text = response.content if response else "[no response]"
        task.result = result_text
        task.status = "completed"
        logger.info(
            "Sub-agent '%s' [%s] completed (%d chars)",
            agent_def.name,
            task.id[:8],
            len(result_text),
        )
        return result_text

    except Exception as exc:
        logger.exception(
            "Sub-agent '%s' [%s] failed: %s",
            agent_def.name,
            task.id[:8],
            exc,
        )
        error_msg = f"[error] {type(exc).__name__}: {exc}"
        task.result = error_msg
        task.status = "failed"
        return error_msg


# ============================================================================
# SubAgentManager
# ============================================================================


class SubAgentManager:
    """Manages concurrent sub-agent tasks using a thread pool.

    Each sub-agent runs in its own thread with an isolated AgentLoop,
    LLM provider, and tool registry.

    Thread safety: all public methods use threading.Lock for task dict access.
    """

    def __init__(self, max_concurrent: int = 5, max_depth: int = 3):
        """Initialize the sub-agent manager.

        Args:
            max_concurrent: Maximum number of concurrent sub-agent threads.
            max_depth: Maximum nesting depth for sub-agent spawning.
        """
        self.tasks: dict[str, SubAgentTask] = {}
        self._by_name: dict[str, str] = {}
        self.max_concurrent = max_concurrent
        self.max_depth = max_depth
        self._pool = ThreadPoolExecutor(max_workers=max_concurrent)
        self._lock = threading.Lock()
        self._config: Optional[Config] = None

    def configure(self, config: Config) -> None:
        """Set the application configuration used for spawning agents.

        Args:
            config: Application configuration.
        """
        self._config = config

    def spawn(
        self,
        prompt: str,
        agent_def: Optional[AgentDefinition] = None,
        depth: int = 0,
        name: str = "",
        config: Optional[Config] = None,
    ) -> SubAgentTask:
        """Spawn a new sub-agent task.

        The task runs in a thread pool worker. The worker creates its own
        AgentLoop with isolated provider and tool registry.

        Args:
            prompt: The user prompt / task description for the sub-agent.
            agent_def: Agent type definition. If None, uses "general-purpose".
            depth: Current nesting depth (0 = top-level).
            name: Optional human-readable name for the task.
            config: Config override. Falls back to self._config if not provided.

        Returns:
            The created SubAgentTask (already submitted to the pool).

        Raises:
            ValueError: If max_depth is exceeded.
        """
        if depth > self.max_depth:
            raise ValueError(
                f"Max sub-agent depth ({self.max_depth}) exceeded. "
                f"Cannot spawn agent at depth {depth}."
            )

        if agent_def is None:
            from my_code.subagent.definitions import _BUILTIN_AGENTS

            agent_def = _BUILTIN_AGENTS.get("general-purpose")

        task_id = uuid.uuid4().hex
        task = SubAgentTask(
            id=task_id,
            prompt=prompt,
            depth=depth,
            name=name or (agent_def.name if agent_def else "unknown"),
        )

        with self._lock:
            self.tasks[task_id] = task
            if task.name:
                self._by_name[task.name] = task_id

        # Determine config: passed in > self._config > default
        effective_config = config or self._config or Config.default()

        # Submit to thread pool
        future = self._pool.submit(
            _sub_agent_worker,
            task,
            agent_def,
            effective_config,
        )
        task._future = future

        logger.debug(
            "Spawned sub-agent '%s' [%s] at depth %d",
            agent_def.name if agent_def else "?",
            task_id[:8],
            depth,
        )

        return task

    def wait(
        self,
        task_id: str,
        timeout: Optional[float] = None,
    ) -> Optional[SubAgentTask]:
        """Block until a task completes.

        Args:
            task_id: ID of the task to wait for.
            timeout: Maximum time to wait in seconds (None = indefinite).

        Returns:
            The task object with updated status/result, or None if not found.
        """
        with self._lock:
            task = self.tasks.get(task_id)
        if task is None:
            return None

        if task._future is not None:
            try:
                task._future.result(timeout=timeout)
            except TimeoutError:
                logger.debug("Task %s: wait timed out after %ss", task_id[:8], timeout)
            except Exception as exc:
                logger.warning("Task %s: future raised %s", task_id[:8], exc)

        return task

    def send_message(self, target: str, message: str) -> bool:
        """Send a message to a running sub-agent.

        The message is placed in the task's inbox queue. The agent
        processes it between tool call rounds.

        Args:
            target: Task ID or task name to send the message to.
            message: Message content.

        Returns:
            True if the message was delivered, False if task not found.
        """
        task = self._resolve_task(target)
        if task is None:
            return False

        task._inbox.put({"type": "message", "content": message})
        return True

    def cancel(self, task_id: str) -> bool:
        """Request cancellation of a running task.

        Sets the cancel flag and attempts to cancel the underlying future.

        Args:
            task_id: ID of the task to cancel.

        Returns:
            True if the task was found and cancel requested.
        """
        with self._lock:
            task = self.tasks.get(task_id)
        if task is None:
            return False

        task._cancel_flag.set()
        task._inbox.put({"type": "cancel"})

        # Cancel the future (does not kill the thread, but marks it)
        if task._future is not None and not task._future.done():
            task._future.cancel()

        logger.debug("Cancelled task %s", task_id[:8])
        return True

    def list_tasks(self) -> list[SubAgentTask]:
        """Return all tracked tasks.

        Returns:
            Snapshot list of all tasks (safe iteration).
        """
        with self._lock:
            return list(self.tasks.values())

    def get_result(self, task_id: str) -> Optional[str]:
        """Return result string for a completed task.

        Args:
            task_id: ID of the task.

        Returns:
            Result string, or None if task not found or not completed.
        """
        with self._lock:
            task = self.tasks.get(task_id)
        if task is None or task.status != "completed":
            return None
        return task.result

    def shutdown(self, wait: bool = True) -> None:
        """Cancel all running tasks and shut down the thread pool.

        Args:
            wait: If True, wait for all tasks to finish. If False,
                  tasks are cancelled immediately.
        """
        logger.info("Shutting down SubAgentManager (wait=%s, tasks=%d)", wait, len(self.tasks))

        # Cancel all running tasks
        with self._lock:
            for task_id, task in list(self.tasks.items()):
                if task.status in ("pending", "running"):
                    task._cancel_flag.set()
                    if task._future is not None and not task._future.done():
                        task._future.cancel()

        # Shut down the pool
        self._pool.shutdown(wait=wait, cancel_futures=not wait)

        with self._lock:
            self.tasks.clear()
            self._by_name.clear()

        logger.info("SubAgentManager shut down")

    def _resolve_task(self, target: str) -> Optional[SubAgentTask]:
        """Resolve a task ID or name to a SubAgentTask.

        Args:
            target: Task ID (uuid hex) or task name.

        Returns:
            SubAgentTask or None.
        """
        with self._lock:
            # Try as task ID first
            task = self.tasks.get(target)
            if task is not None:
                return task
            # Try as name
            tid = self._by_name.get(target)
            if tid is not None:
                return self.tasks.get(tid)
        return None
