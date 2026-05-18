"""Agent definitions: built-in types and user-defined agents from .md files."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class AgentDefinition:
    """Описание типа агента: имя, промпт, доступные инструменты."""

    name: str
    description: str
    system_prompt: str = ""
    model: str = ""  # "" = inherit from parent
    tools: list[str] = field(default_factory=list)  # [] = all tools
    source: str = "builtin"  # "builtin" | "user" | "project"


_BUILTIN_AGENTS: dict[str, AgentDefinition] = {
    "general-purpose": AgentDefinition(
        name="general-purpose",
        description="General-purpose coding assistant",
        system_prompt="",
        source="builtin",
    ),
    "coder": AgentDefinition(
        name="coder",
        description="Specialized coding agent for writing and modifying code",
        system_prompt=(
            "You are a specialized coding assistant. "
            "Focus on writing clean, idiomatic code. Make minimal targeted changes."
        ),
        tools=["read", "write", "edit", "glob", "grep", "think", "bash"],
        source="builtin",
    ),
    "reviewer": AgentDefinition(
        name="reviewer",
        description="Code review agent analyzing quality, security, and correctness",
        system_prompt=(
            "You are a code reviewer. Analyze code for: correctness, "
            "security vulnerabilities, performance issues, code quality. "
            "Categorize findings as: Critical | Warning | Suggestion."
        ),
        tools=["read", "glob", "grep", "think"],
        source="builtin",
    ),
    "researcher": AgentDefinition(
        name="researcher",
        description="Research agent for exploring codebases and documentation",
        system_prompt=(
            "You are a research assistant. Read and analyze code thoroughly. "
            "Provide factual, evidence-based answers with file paths and line numbers."
        ),
        tools=["read", "glob", "grep", "think", "web_fetch", "docs_search"],
        source="builtin",
    ),
    "tester": AgentDefinition(
        name="tester",
        description="Testing agent that writes and runs tests",
        system_prompt=(
            "You are a testing specialist. Write comprehensive tests. "
            "Run tests and diagnose failures. Focus on edge cases and error conditions."
        ),
        tools=["read", "write", "edit", "glob", "grep", "think", "bash"],
        source="builtin",
    ),
}


# ============================================================================
# YAML frontmatter parser for .md agent definition files
# ============================================================================


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Parse YAML-like frontmatter from markdown text.

    Supports a minimal subset of YAML (key: value pairs).
    Returns (frontmatter_dict, body_text).

    Args:
        text: Full file content with optional frontmatter between --- markers.

    Returns:
        Tuple of (frontmatter dict, body text).
        Returns ({}, text) if no frontmatter found.
    """
    stripped = text.lstrip()
    if not stripped.startswith("---"):
        return {}, text

    # Find closing ---
    end_match = re.search(r"^---\s*$", stripped[3:], re.MULTILINE)
    if not end_match:
        return {}, text

    fm_raw = stripped[3 : 3 + end_match.start()]
    body = stripped[3 + end_match.end() :].strip()

    frontmatter: dict[str, str] = {}
    for line in fm_raw.strip().split("\n"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = re.match(r"^(\w+)\s*:\s*(.*?)\s*$", line)
        if match:
            key = match.group(1).strip()
            value = match.group(2).strip().strip('"').strip("'")
            frontmatter[key] = value

    return frontmatter, body


def _parse_agent_md(path: Path, source: str = "user") -> Optional[AgentDefinition]:
    """Parse a .md file with YAML frontmatter into AgentDefinition.

    Expected format:
    ```markdown
    ---
    name: my-agent
    description: Does something useful
    model: llama3
    tools: read, write, think
    ---
    System prompt goes here...
    ```

    Args:
        path: Path to the .md file.
        source: Source label ("user" or "project").

    Returns:
        AgentDefinition or None if parsing fails.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        logger.warning("Cannot read agent file %s: %s", path, e)
        return None

    frontmatter, body = _parse_frontmatter(text)

    name = frontmatter.get("name", path.stem)
    description = frontmatter.get("description", f"Custom agent from {path.name}")
    model = frontmatter.get("model", "")
    tools_raw = frontmatter.get("tools", "")

    tools: list[str] = []
    if tools_raw:
        tools = [t.strip() for t in tools_raw.split(",") if t.strip()]

    system_prompt = body.strip()

    if not system_prompt:
        logger.warning("Agent file %s has no system prompt (body is empty)", path)
        return None

    return AgentDefinition(
        name=name,
        description=description,
        system_prompt=system_prompt,
        model=model,
        tools=tools,
        source=source,
    )


# ============================================================================
# Load all agent definitions
# ============================================================================


def _get_user_agents_dir() -> Path:
    """Return ~/.my-code/agents/ directory path."""
    return Path.home() / ".my-code" / "agents"


def _get_project_agents_dir() -> Path:
    """Return .my-code/agents/ in current working directory."""
    return Path.cwd() / ".my-code" / "agents"


def load_agent_definitions() -> dict[str, AgentDefinition]:
    """Load all agent definitions: builtins → user → project.

    Merge order (later overrides earlier):
        1. _BUILTIN_AGENTS
        2. ~/.my-code/agents/*.md (user)
        3. .my-code/agents/*.md (project)

    Returns:
        Flat dict keyed by agent name.
    """
    agents: dict[str, AgentDefinition] = {}

    # 1. Builtins
    agents.update(_BUILTIN_AGENTS)

    # 2. User agents (~/.my-code/agents/*.md)
    user_dir = _get_user_agents_dir()
    if user_dir.is_dir():
        for md_file in sorted(user_dir.glob("*.md")):
            agent = _parse_agent_md(md_file, source="user")
            if agent is not None:
                logger.debug("Loaded user agent: %s from %s", agent.name, md_file)
                agents[agent.name] = agent

    # 3. Project agents (.my-code/agents/*.md)
    project_dir = _get_project_agents_dir()
    if project_dir.is_dir():
        for md_file in sorted(project_dir.glob("*.md")):
            agent = _parse_agent_md(md_file, source="project")
            if agent is not None:
                logger.debug("Loaded project agent: %s from %s", agent.name, md_file)
                agents[agent.name] = agent

    return agents
