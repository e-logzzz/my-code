"""Sub-agent system for task delegation and parallel execution.

Allows the main agent to spawn sub-agents that run in isolated threads
with their own AgentLoop, LLM provider, and restricted tool sets.

Provides:
- AgentDefinition types (built-in + user-defined)
- SubAgentManager for thread pool management
- Tools for spawning, messaging, and monitoring sub-agents
"""

from my_code.subagent.definitions import (
    AgentDefinition,
    _BUILTIN_AGENTS,
    load_agent_definitions,
)
from my_code.subagent.manager import SubAgentManager, SubAgentTask
from my_code.subagent.tools import (
    AgentTool,
    SendMessageTool,
    CheckAgentResultTool,
    ListAgentTasksTool,
    ListAgentTypesTool,
)

__all__ = [
    "AgentDefinition",
    "_BUILTIN_AGENTS",
    "load_agent_definitions",
    "SubAgentManager",
    "SubAgentTask",
    "AgentTool",
    "SendMessageTool",
    "CheckAgentResultTool",
    "ListAgentTasksTool",
    "ListAgentTypesTool",
]
