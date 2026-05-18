"""File-based memory storage with user-level and project-level scopes."""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import yaml

from my_code_python.memory.types import ALL_VALID_TYPES

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

USER_MEMORY_DIR = Path.home() / ".my-code" / "memory"
PROJECT_MEMORY_DIR_NAME = ".my-code"
INDEX_FILENAME = "MEMORY.md"

# Slug max length
_MAX_SLUG_LENGTH = 60

logger = __import__("logging").getLogger(__name__)

# Valid memory types (core + processing)
_VALID_TYPES = set(ALL_VALID_TYPES.keys())


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass
class MemoryEntry:
    """A single memory entry stored as a markdown file with YAML frontmatter."""

    name: str
    description: str
    type: str = "user"  # user, feedback, project, reference, rule
    content: str = ""
    file_path: str = ""
    created: str = ""
    scope: str = "user"  # user | project
    confidence: float = 1.0  # 0.0-1.0
    source: str = "user"  # user | model | tool | consolidator
    last_used_at: str = ""
    conflict_group: str = ""


# ---------------------------------------------------------------------------
# Slug
# ---------------------------------------------------------------------------


def _slugify(name: str) -> str:
    """Convert a name to a filesystem-safe slug.

    - lowercase
    - replace whitespace with _
    - remove non-ASCII characters
    - max 60 characters
    """
    slug = name.lower()
    slug = re.sub(r"\s+", "_", slug)
    slug = slug.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9_\-.]", "", slug)
    slug = re.sub(r"_+", "_", slug)
    slug = slug.strip("_")
    if not slug:
        slug = "memory"
    return slug[:_MAX_SLUG_LENGTH]


# ---------------------------------------------------------------------------
# Path helpers
# ---------------------------------------------------------------------------


def get_memory_dir(scope: str = "user") -> Path:
    """Get the memory directory for the given scope.

    Args:
        scope: "user" → ~/.my-code/memory
               "project" → cwd/.my-code/memory

    Returns:
        Path to the memory directory.
    """
    if scope == "project":
        return Path.cwd() / PROJECT_MEMORY_DIR_NAME / "memory"
    return USER_MEMORY_DIR


# ---------------------------------------------------------------------------
# Frontmatter parsing / formatting
# ---------------------------------------------------------------------------


def parse_frontmatter(text: str) -> tuple[dict, str]:
    """Parse YAML frontmatter from a markdown string.

    Expects format:
        ---
        key: value
        ---
        body text ...

    Args:
        text: Raw markdown text with optional frontmatter.

    Returns:
        (frontmatter_dict, body_text)
    """
    text = text.strip()
    if text.startswith("---"):
        # Find the closing ---
        end = text.find("\n---", 3)
        if end != -1:
            frontmatter_text = text[3:end].strip()
            body = text[end + 4:].strip()
            try:
                frontmatter = yaml.safe_load(frontmatter_text) or {}
            except yaml.YAMLError:
                frontmatter = {}
            # Ensure frontmatter is a dict
            if not isinstance(frontmatter, dict):
                frontmatter = {}
            return frontmatter, body
    return {}, text


def _format_entry_md(entry: MemoryEntry) -> str:
    """Format a MemoryEntry as a markdown string with YAML frontmatter.

    Args:
        entry: The memory entry to format.

    Returns:
        Markdown string with frontmatter.
    """
    data: dict[str, object] = {
        "name": entry.name,
        "description": entry.description,
        "type": entry.type,
        "scope": entry.scope,
        "confidence": entry.confidence,
        "source": entry.source,
        "conflict_group": entry.conflict_group,
    }
    if entry.created:
        data["created"] = entry.created
    if entry.last_used_at:
        data["last_used_at"] = entry.last_used_at

    frontmatter = yaml.dump(
        data,
        default_flow_style=False,
        allow_unicode=True,
        sort_keys=False,
    ).strip()

    return f"---\n{frontmatter}\n---\n\n{entry.content}"


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------


def save_memory(entry: MemoryEntry, scope: str = "user") -> None:
    """Save a memory entry to disk.

    Creates the memory directory if it doesn't exist, writes a .md file
    with YAML frontmatter, and rebuilds the index.

    Args:
        entry: The memory entry to save.
        scope: "user" or "project".
    """
    mem_dir = get_memory_dir(scope)
    mem_dir.mkdir(parents=True, exist_ok=True)

    # Validate type
    if entry.type not in _VALID_TYPES:
        entry.type = "user"

    slug = _slugify(entry.name)
    file_path = mem_dir / f"{slug}.md"

    # Set metadata
    entry.file_path = str(file_path)
    if not entry.created:
        entry.created = datetime.datetime.now().isoformat()
    entry.last_used_at = datetime.datetime.now().isoformat()
    entry.scope = scope

    # Write file
    content = _format_entry_md(entry)
    file_path.write_text(content, encoding="utf-8")

    logger.info("Memory saved: %s (%s, scope=%s)", slug, entry.type, scope)

    # Rebuild index
    _rewrite_index(scope)


def delete_memory(name: str, scope: str = "user") -> bool:
    """Delete a memory entry by name.

    Args:
        name: Name of the memory entry to delete.
        scope: "user" or "project".

    Returns:
        True if the file was deleted, False if not found.
    """
    mem_dir = get_memory_dir(scope)
    slug = _slugify(name)
    file_path = mem_dir / f"{slug}.md"

    if file_path.exists():
        file_path.unlink()
        logger.info("Memory deleted: %s (scope=%s)", slug, scope)
        _rewrite_index(scope)
        return True

    return False


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------


def load_entries(scope: str = "user") -> list[MemoryEntry]:
    """Load all memory entries for a given scope.

    Scans *.md files in the memory directory (excluding INDEX_FILENAME)
    and parses their YAML frontmatter.

    Args:
        scope: "user" or "project".

    Returns:
        List of MemoryEntry objects.
    """
    mem_dir = get_memory_dir(scope)
    if not mem_dir.is_dir():
        return []

    entries: list[MemoryEntry] = []
    for fpath in sorted(mem_dir.glob("*.md")):
        if fpath.name == INDEX_FILENAME:
            continue
        try:
            text = fpath.read_text(encoding="utf-8")
            frontmatter, body = parse_frontmatter(text)

            entry = MemoryEntry(
                name=frontmatter.get("name", fpath.stem),
                description=frontmatter.get("description", ""),
                type=frontmatter.get("type", "user"),
                content=body,
                file_path=str(fpath),
                created=frontmatter.get("created", ""),
                scope=frontmatter.get("scope", scope),
                confidence=float(frontmatter.get("confidence", 1.0)),
                source=frontmatter.get("source", "user"),
                last_used_at=frontmatter.get("last_used_at", ""),
                conflict_group=frontmatter.get("conflict_group", ""),
            )

            # Validate type
            if entry.type not in _VALID_TYPES:
                entry.type = "user"

            entries.append(entry)
        except Exception as exc:
            logger.warning("Failed to load memory %s: %s", fpath.name, exc)

    return entries


def load_index(scope: str = "all") -> list[MemoryEntry]:
    """Load memory entries from one or both scopes.

    Args:
        scope: "user", "project", or "all" (default).

    Returns:
        Combined list of MemoryEntry objects.
    """
    entries: list[MemoryEntry] = []
    if scope in ("user", "all"):
        entries.extend(load_entries("user"))
    if scope in ("project", "all"):
        entries.extend(load_entries("project"))
    return entries


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------


def search_memory(query: str, scope: str = "all") -> list[MemoryEntry]:
    """Search memory entries by query string (case-insensitive).

    Searches in name, description, and content fields.

    Args:
        query: Search string.
        scope: "user", "project", or "all" (default).

    Returns:
        List of matching MemoryEntry objects.
    """
    query_lower = query.lower()
    results: list[MemoryEntry] = []

    for entry in load_index(scope):
        if (
            query_lower in entry.name.lower()
            or query_lower in entry.description.lower()
            or query_lower in entry.content.lower()
        ):
            results.append(entry)

    return results


# ---------------------------------------------------------------------------
# Index rebuilding
# ---------------------------------------------------------------------------


def _rewrite_index(scope: str) -> None:
    """Rebuild the MEMORY.md index file for the given scope.

    Creates an index file listing all memory entries with links and descriptions.
    Silently skips if the memory directory does not exist.
    """
    mem_dir = get_memory_dir(scope)
    if not mem_dir.is_dir():
        return

    entries = load_entries(scope)

    lines: list[str] = [
        f"# Memory Index ({scope})\n",
        "",
        f"Total entries: {len(entries)}",
        "",
        "| Name | Type | Description |",
        "|------|------|-------------|",
    ]

    for entry in entries:
        slug = _slugify(entry.name)
        name_link = f"[{entry.name}]({slug}.md)"
        lines.append(f"| {name_link} | {entry.type} | {entry.description} |")

    index_path = mem_dir / INDEX_FILENAME
    index_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    logger.debug(
        "Index rebuilt for scope=%s: %d entries → %s",
        scope,
        len(entries),
        index_path,
    )


# ---------------------------------------------------------------------------
# Index content
# ---------------------------------------------------------------------------


def get_index_content(scope: str = "user") -> str:
    """Read the MEMORY.md index file content.

    Args:
        scope: "user" or "project".

    Returns:
        Content of the index file, or empty string if not found.
    """
    mem_dir = get_memory_dir(scope)
    index_path = mem_dir / INDEX_FILENAME
    if index_path.exists():
        return index_path.read_text(encoding="utf-8")
    return ""


# ---------------------------------------------------------------------------
# Conflict detection
# ---------------------------------------------------------------------------


def check_conflict(
    entry: MemoryEntry, scope: str = "user"
) -> Optional[dict]:
    """Check if a memory entry conflicts with an existing one.

    A conflict occurs when an entry with the same slug exists but has
    substantially different content.

    Args:
        entry: The new memory entry to check.
        scope: "user" or "project".

    Returns:
        A dict with conflict info if a conflict is found:
            {"existing": MemoryEntry, "slug": str}
        None if no conflict.
    """
    mem_dir = get_memory_dir(scope)
    slug = _slugify(entry.name)
    file_path = mem_dir / f"{slug}.md"

    if not file_path.exists():
        return None

    try:
        text = file_path.read_text(encoding="utf-8")
    except OSError:
        return None

    frontmatter, body = parse_frontmatter(text)

    # Compare content bodies (stripped to avoid whitespace differences)
    existing_body = body.strip()
    new_body = entry.content.strip()

    if existing_body != new_body:
        existing_entry = MemoryEntry(
            name=frontmatter.get("name", slug),
            description=frontmatter.get("description", ""),
            type=frontmatter.get("type", "user"),
            content=existing_body,
            file_path=str(file_path),
            created=frontmatter.get("created", ""),
            scope=frontmatter.get("scope", scope),
            confidence=float(frontmatter.get("confidence", 1.0)),
            source=frontmatter.get("source", "user"),
            last_used_at=frontmatter.get("last_used_at", ""),
            conflict_group=frontmatter.get("conflict_group", ""),
        )

        return {
            "existing": existing_entry,
            "slug": slug,
        }

    return None


# ---------------------------------------------------------------------------
# Touch last used
# ---------------------------------------------------------------------------


def touch_last_used(file_path: str) -> None:
    """Update the ``last_used_at`` timestamp in a memory file's frontmatter.

    Args:
        file_path: Path to the memory .md file.
    """
    path = Path(file_path)
    if not path.exists():
        logger.warning("Cannot touch last_used: file not found %s", file_path)
        return

    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        logger.warning("Cannot read %s: %s", file_path, exc)
        return

    frontmatter, body = parse_frontmatter(text)

    now = datetime.datetime.now().isoformat()
    frontmatter["last_used_at"] = now

    # Reconstruct the file
    data_for_yaml = {
        k: v
        for k, v in frontmatter.items()
        if v is not None and k != "body"
    }
    yaml_block = yaml.dump(
        data_for_yaml,
        default_flow_style=False,
        allow_unicode=True,
        sort_keys=False,
    ).strip()

    new_text = f"---\n{yaml_block}\n---\n\n{body}"
    try:
        path.write_text(new_text, encoding="utf-8")
    except OSError as exc:
        logger.warning("Cannot write %s: %s", file_path, exc)
