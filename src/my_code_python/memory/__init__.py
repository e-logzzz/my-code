"""Memory system for my-code.

Provides file-based persistent memory with user and project scopes,
memory context injection for system prompts, tool wrappers,
and memory consolidation (Dream system).
"""

from my_code_python.memory.context import get_memory_context, inject_memory
from my_code_python.memory.consolidator import (
    ConsolidationLock,
    ConsolidationResult,
    MemoryCandidate,
    MemoryConsolidator,
    MemoryPruner,
    MemoryScanner,
    PruneStats,
    SessionScanResult,
)
from my_code_python.memory.store import (
    INDEX_FILENAME,
    PROJECT_MEMORY_DIR_NAME,
    USER_MEMORY_DIR,
    MemoryEntry,
    check_conflict,
    delete_memory,
    get_index_content,
    get_memory_dir,
    load_entries,
    load_index,
    save_memory,
    search_memory,
    touch_last_used,
)
from my_code_python.memory.tools import (
    MemoryConsolidateTool,
    MemoryDeleteTool,
    MemoryListTool,
    MemoryPruneTool,
    MemorySaveTool,
    MemorySearchTool,
    MemoryStatsTool,
)
from my_code_python.memory.types import (
    ALL_VALID_TYPES,
    MEMORY_TYPES,
    PROCESSING_TYPES,
)

__all__ = [
    # Constants
    "USER_MEMORY_DIR",
    "PROJECT_MEMORY_DIR_NAME",
    "INDEX_FILENAME",
    "MEMORY_TYPES",
    "PROCESSING_TYPES",
    "ALL_VALID_TYPES",
    # Data model
    "MemoryEntry",
    # Storage functions
    "get_memory_dir",
    "save_memory",
    "delete_memory",
    "load_entries",
    "load_index",
    "search_memory",
    "get_index_content",
    "check_conflict",
    "touch_last_used",
    # Context
    "get_memory_context",
    "inject_memory",
    # Consolidation (Dream system)
    "MemoryScanner",
    "MemoryConsolidator",
    "MemoryPruner",
    "MemoryCandidate",
    "SessionScanResult",
    "ConsolidationResult",
    "ConsolidationLock",
    "PruneStats",
    # Tools
    "MemorySaveTool",
    "MemorySearchTool",
    "MemoryDeleteTool",
    "MemoryListTool",
    "MemoryConsolidateTool",
    "MemoryPruneTool",
    "MemoryStatsTool",
]
