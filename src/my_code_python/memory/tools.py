"""Tool wrappers for memory operations.

Provides tools for the ToolRegistry:
- MemorySaveTool: save a new memory entry
- MemorySearchTool: search existing memories
- MemoryDeleteTool: delete a memory entry
- MemoryListTool: list all memories
- MemoryConsolidateTool: run consolidation cycle
- MemoryPruneTool: prune old/contradictory memories
- MemoryStatsTool: show memory statistics
"""

from __future__ import annotations

from my_code_python.memory.store import (
    MemoryEntry,
    check_conflict,
    delete_memory,
    load_index,
    save_memory,
    search_memory,
)
from my_code_python.tools.base import BaseTool, ToolResult


class MemorySaveTool(BaseTool):
    """Save a memory entry to persistent storage."""

    @property
    def read_only(self) -> bool:
        return False

    @property
    def name(self) -> str:
        return "memory_save"

    @property
    def description(self) -> str:
        return (
            "Save a memory entry. Memories persist across sessions and help the "
            "assistant remember user preferences, project conventions, facts, "
            "feedback, rules, or reference material. "
            "Use 'user' scope for personal preferences and 'project' scope for "
            "project-specific context. Types: user, feedback, project, reference, rule."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Unique name for the memory entry",
                },
                "description": {
                    "type": "string",
                    "description": "Short description of what this memory contains",
                },
                "content": {
                    "type": "string",
                    "description": "The memory content / value to store",
                },
                "type": {
                    "type": "string",
                    "description": "Type of memory: user, feedback, project, reference, or rule",
                    "default": "user",
                    "enum": ["user", "feedback", "project", "reference", "rule"],
                },
                "scope": {
                    "type": "string",
                    "description": "Scope: 'user' for personal, 'project' for project-specific",
                    "default": "user",
                    "enum": ["user", "project"],
                },
                "confidence": {
                    "type": "number",
                    "description": "Confidence score 0.0-1.0 (default 1.0)",
                    "default": 1.0,
                },
                "source": {
                    "type": "string",
                    "description": "Source of the memory: user, model, tool, consolidator",
                    "default": "user",
                },
                "overwrite": {
                    "type": "boolean",
                    "description": "Overwrite existing memory with same name (default: false)",
                    "default": False,
                },
            },
            "required": ["name", "description", "content"],
        }

    def execute(
        self,
        name: str,
        description: str,
        content: str,
        type: str = "user",
        scope: str = "user",
        confidence: float = 1.0,
        source: str = "user",
        overwrite: bool = False,
    ) -> ToolResult:
        """Save a memory entry."""
        # Validate type
        valid_types = {"user", "feedback", "project", "reference", "rule"}
        if type not in valid_types:
            return ToolResult(
                tool_call_id=self.name,
                content=(
                    f"❌ Invalid memory type '{type}'. "
                    f"Valid types: {', '.join(sorted(valid_types))}"
                ),
                is_error=True,
            )

        # Validate scope
        if scope not in ("user", "project"):
            return ToolResult(
                tool_call_id=self.name,
                content=f"❌ Invalid scope '{scope}'. Valid scopes: user, project",
                is_error=True,
            )

        # Validate confidence
        confidence = max(0.0, min(1.0, float(confidence)))

        # If overwrite, delete existing first
        if overwrite:
            delete_memory(name, scope)

        entry = MemoryEntry(
            name=name,
            description=description,
            type=type,
            content=content,
            scope=scope,
            confidence=confidence,
            source=source,
        )

        # Check for conflicts (only if not overwriting)
        if not overwrite:
            conflict = check_conflict(entry, scope)
            if conflict:
                existing = conflict["existing"]
                return ToolResult(
                    tool_call_id=self.name,
                    content=(
                        f"⚠️ Conflict detected for memory '{name}' "
                        f"(slug: {conflict['slug']}).\n"
                        f"Existing content differs from new content.\n"
                        f"Existing: {existing.content[:200]}\n"
                        f"New: {content[:200]}\n"
                        f"Set overwrite=true or use memory_delete first."
                    ),
                    is_error=True,
                )

        save_memory(entry, scope)

        action = "updated" if overwrite else "saved"
        return ToolResult(
            tool_call_id=self.name,
            content=f"✅ Memory {action}: '{name}' (type={type}, scope={scope})",
        )


class MemoryConsolidateTool(BaseTool):
    """Run memory consolidation (Dream system)."""

    @property
    def read_only(self) -> bool:
        return False

    @property
    def name(self) -> str:
        return "memory_consolidate"

    @property
    def description(self) -> str:
        return (
            "Run the memory consolidation cycle (Dream system). "
            "Scans recent sessions for patterns (architecture decisions, bugs, "
            "coding style, preferences, facts), extracts candidates, saves "
            "or merges them into persistent memory, and prunes old/contradictory "
            "memories. Use this periodically to keep memory up-to-date."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "scope": {
                    "type": "string",
                    "description": "Scope to consolidate: 'user', 'project', or 'all'",
                    "default": "all",
                    "enum": ["user", "project", "all"],
                },
            },
            "required": [],
        }

    def execute(self, scope: str = "all") -> ToolResult:
        """Run full consolidation cycle."""
        if scope not in ("user", "project", "all"):
            return ToolResult(
                tool_call_id=self.name,
                content=(
                    f"❌ Invalid scope '{scope}'. "
                    f"Valid scopes: user, project, all"
                ),
                is_error=True,
            )

        from my_code_python.memory.consolidator import MemoryConsolidator

        consolidator = MemoryConsolidator()
        result = consolidator.consolidate(scope=scope)

        return ToolResult(
            tool_call_id=self.name,
            content=result.summary,
        )


class MemoryPruneTool(BaseTool):
    """Prune old or contradictory memories."""

    @property
    def read_only(self) -> bool:
        return False

    @property
    def name(self) -> str:
        return "memory_prune"

    @property
    def description(self) -> str:
        return (
            "Prune old, contradictory, or low-confidence memories. "
            "Removes memories older than max_age_days, resolves conflicts, "
            "and removes low-confidence entries."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "max_age_days": {
                    "type": "integer",
                    "description": "Max age in days. Memories older than this will be removed.",
                    "default": 90,
                },
                "scope": {
                    "type": "string",
                    "description": "Scope: 'user', 'project', or 'all'",
                    "default": "all",
                    "enum": ["user", "project", "all"],
                },
            },
            "required": [],
        }

    def execute(self, max_age_days: int = 90, scope: str = "all") -> ToolResult:
        """Prune memories."""
        if scope not in ("user", "project", "all"):
            return ToolResult(
                tool_call_id=self.name,
                content=(
                    f"❌ Invalid scope '{scope}'. "
                    f"Valid scopes: user, project, all"
                ),
                is_error=True,
            )

        from my_code_python.memory.consolidator import MemoryPruner

        pruner = MemoryPruner()

        old_removed = pruner.prune_old(max_age_days=max_age_days, scope=scope)
        contradictions = pruner.prune_contradictions(scope=scope)
        low_conf_removed = pruner.prune_low_confidence(min_confidence=0.2, scope=scope)

        lines = [
            "🧹 Memory pruning completed:",
            f"   Old memories removed (> {max_age_days}d): {old_removed}",
            f"   Contradictions resolved: {len(contradictions)}",
            f"   Low-confidence removed: {low_conf_removed}",
        ]

        return ToolResult(
            tool_call_id=self.name,
            content="\n".join(lines),
        )


class MemoryStatsTool(BaseTool):
    """Show memory storage statistics."""

    @property
    def read_only(self) -> bool:
        return True

    @property
    def name(self) -> str:
        return "memory_stats"

    @property
    def description(self) -> str:
        return (
            "Show statistics about stored memories: total count, types, "
            "scopes, sources, age, and average confidence."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "scope": {
                    "type": "string",
                    "description": "Scope: 'user', 'project', or 'all'",
                    "default": "all",
                    "enum": ["user", "project", "all"],
                },
            },
            "required": [],
        }

    def execute(self, scope: str = "all") -> ToolResult:
        """Show memory statistics."""
        if scope not in ("user", "project", "all"):
            return ToolResult(
                tool_call_id=self.name,
                content=(
                    f"❌ Invalid scope '{scope}'. "
                    f"Valid scopes: user, project, all"
                ),
                is_error=True,
            )

        from my_code_python.memory.consolidator import MemoryPruner

        pruner = MemoryPruner()
        stats = pruner.get_stats(scope=scope)

        lines = [
            f"📊 Memory Statistics ({scope}):",
            f"   Total entries: {stats.total_entries}",
            "",
            "   By type:",
        ]
        for mtype, count in sorted(stats.by_type.items()):
            lines.append(f"    - {mtype}: {count}")

        lines.append("")
        lines.append("   By scope:")
        for sc, count in sorted(stats.by_scope.items()):
            lines.append(f"    - {sc}: {count}")

        lines.append("")
        lines.append("   By source:")
        for src, count in sorted(stats.by_source.items()):
            lines.append(f"    - {src}: {count}")

        lines.append("")
        lines.append(f"   Oldest entry: {stats.oldest_entry_days:.0f} days")
        lines.append(f"   Newest entry: {stats.newest_entry_days:.0f} days")
        lines.append(f"   Average confidence: {stats.average_confidence:.2f}")

        return ToolResult(
            tool_call_id=self.name,
            content="\n".join(lines),
        )


class MemorySearchTool(BaseTool):
    """Search saved memory entries."""

    @property
    def read_only(self) -> bool:
        return True

    @property
    def cacheable(self) -> bool:
        return False

    @property
    def name(self) -> str:
        return "memory_search"

    @property
    def description(self) -> str:
        return (
            "Search saved memories by query string. "
            "Searches through memory names, descriptions, and content. "
            "Results are ranked by relevance. Use this to recall user preferences, "
            "project conventions, rules, and other stored information."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search query (case-insensitive)",
                },
                "scope": {
                    "type": "string",
                    "description": "Scope to search: 'user', 'project', or 'all'",
                    "default": "all",
                    "enum": ["user", "project", "all"],
                },
            },
            "required": ["query"],
        }

    def execute(self, query: str, scope: str = "all") -> ToolResult:
        """Search memories."""
        if scope not in ("user", "project", "all"):
            return ToolResult(
                tool_call_id=self.name,
                content=(
                    f"❌ Invalid scope '{scope}'. "
                    f"Valid scopes: user, project, all"
                ),
                is_error=True,
            )

        results = search_memory(query, scope)

        if not results:
            return ToolResult(
                tool_call_id=self.name,
                content=f"🔍 No memories found for query: '{query}'",
            )

        lines = [f"🔍 Found {len(results)} memory(ies) for '{query}':", ""]
        for i, entry in enumerate(results, 1):
            lines.append(f"{i}. **{entry.name}** ({entry.type}, {entry.scope})")
            lines.append(f"   {entry.description}")
            if entry.confidence < 1.0:
                lines.append(f"   Confidence: {entry.confidence:.2f}")
            lines.append("")

        return ToolResult(
            tool_call_id=self.name,
            content="\n".join(lines),
        )


class MemoryDeleteTool(BaseTool):
    """Delete a saved memory entry."""

    @property
    def read_only(self) -> bool:
        return False

    @property
    def name(self) -> str:
        return "memory_delete"

    @property
    def description(self) -> str:
        return (
            "Delete a memory entry by name. "
            "Use memory_search to find the exact name if unsure. "
            "This operation is irreversible."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Name of the memory entry to delete",
                },
                "scope": {
                    "type": "string",
                    "description": "Scope: 'user' or 'project'",
                    "default": "user",
                    "enum": ["user", "project"],
                },
            },
            "required": ["name"],
        }

    def execute(self, name: str, scope: str = "user") -> ToolResult:
        """Delete a memory entry."""
        if scope not in ("user", "project"):
            return ToolResult(
                tool_call_id=self.name,
                content=f"❌ Invalid scope '{scope}'. Valid scopes: user, project",
                is_error=True,
            )

        deleted = delete_memory(name, scope)
        if deleted:
            return ToolResult(
                tool_call_id=self.name,
                content=f"✅ Memory deleted: '{name}' (scope={scope})",
            )

        return ToolResult(
            tool_call_id=self.name,
            content=f"❌ Memory not found: '{name}' (scope={scope})",
            is_error=True,
        )


class MemoryListTool(BaseTool):
    """List all saved memory entries."""

    @property
    def read_only(self) -> bool:
        return True

    @property
    def name(self) -> str:
        return "memory_list"

    @property
    def description(self) -> str:
        return (
            "List all saved memory entries. "
            "Shows name, type, scope, and description for each entry. "
            "Can filter by scope (user, project, or all)."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "scope": {
                    "type": "string",
                    "description": "Scope: 'user', 'project', or 'all'",
                    "default": "all",
                    "enum": ["user", "project", "all"],
                },
            },
            "required": [],
        }

    def execute(self, scope: str = "all") -> ToolResult:
        """List all memory entries."""
        if scope not in ("user", "project", "all"):
            return ToolResult(
                tool_call_id=self.name,
                content=(
                    f"❌ Invalid scope '{scope}'. "
                    f"Valid scopes: user, project, all"
                ),
                is_error=True,
            )

        entries = load_index(scope)

        if not entries:
            return ToolResult(
                tool_call_id=self.name,
                content="📭 No memories saved yet.",
            )

        # Group by scope
        user_entries = [e for e in entries if e.scope == "user"]
        project_entries = [e for e in entries if e.scope == "project"]

        lines = [f"📚 Total memories: {len(entries)}", ""]

        if user_entries:
            lines.append(f"### 👤 User ({len(user_entries)})")
            for entry in user_entries:
                lines.append(f"- **{entry.name}** ({entry.type}) — {entry.description}")
            lines.append("")

        if project_entries:
            lines.append(f"### 📁 Project ({len(project_entries)})")
            for entry in project_entries:
                lines.append(f"- **{entry.name}** ({entry.type}) — {entry.description}")
            lines.append("")

        return ToolResult(
            tool_call_id=self.name,
            content="\n".join(lines),
        )
