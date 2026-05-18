"""Memory context injection for system prompt.

Provides functions to build and inject memory context blocks
into the system prompt for LLM conversations.
"""

from __future__ import annotations

from typing import Any

from my_code_python.memory.store import get_index_content, load_index


def get_memory_context(config: Any = None) -> str:
    """Build a memory context block for the system prompt.

    Loads the MEMORY.md index from both user and project scopes
    and formats them as a context block that can be appended to
    the system prompt.

    Args:
        config: Optional config object (unused, reserved for future use).

    Returns:
        A formatted string with memory context, or empty string if no
        memories exist.
    """
    blocks: list[str] = []

    # User memory index
    user_idx = get_index_content("user")
    if user_idx:
        blocks.append("<memory_context scope=\"user\">")
        blocks.append(user_idx)
        blocks.append("</memory_context>")

    # Project memory index
    project_idx = get_index_content("project")
    if project_idx:
        blocks.append("<memory_context scope=\"project\">")
        blocks.append(project_idx)
        blocks.append("</memory_context>")

    # Count total entries
    all_entries = load_index("all")
    if not all_entries:
        return ""

    counts: dict[str, int] = {}
    for entry in all_entries:
        counts[entry.type] = counts.get(entry.type, 0) + 1

    type_summary = ", ".join(
        f"{count} {mtype}" for mtype, count in sorted(counts.items())
    )

    summary = (
        f"\n<memory_summary>\n"
        f"Total memories: {len(all_entries)} ({type_summary})\n"
        f"</memory_summary>"
    )

    return "\n".join(blocks) + summary


def inject_memory(messages: list, config: Any = None) -> list:
    """Inject memory context into messages by modifying the system message.

    Finds the first ``system``-role message in the list and appends the
    memory context block to its content. If no system message is found,
    a new system message with memory context is prepended.

    Args:
        messages: List of message dicts or objects with ``role`` and
                  ``content`` attributes.
        config: Optional config object (reserved for future use).

    Returns:
        The modified messages list (same object, mutated in place).
    """
    context = get_memory_context(config)
    if not context:
        return messages

    # Try to find a system message to augment
    for msg in messages:
        role = msg.get("role") if isinstance(msg, dict) else getattr(msg, "role", None)
        if role == "system":
            content = msg.get("content") if isinstance(msg, dict) else getattr(msg, "content", "")
            if isinstance(content, str):
                if isinstance(msg, dict):
                    msg["content"] = content + "\n\n" + context
                else:
                    msg.content = content + "\n\n" + context
            return messages

    # No system message found — prepend one
    # Use dict format by default (compatible with OpenAI API format)
    messages.insert(
        0,
        {"role": "system", "content": context},
    )

    return messages
