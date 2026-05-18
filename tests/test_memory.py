"""Tests for memory package (~50 tests).

Covers:
- slugify function
- parse_frontmatter function
- save_memory / load_entries / delete_memory
- search_memory (case-insensitive)
- load_index and index format
- check_conflict
- touch_last_used
- MemorySave, MemorySearch, MemoryDelete, MemoryList tools
- inject_memory context injection
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
import yaml

from my_code.memory.store import (
    MemoryEntry,
    _slugify,
    parse_frontmatter,
    save_memory,
    load_entries,
    delete_memory,
    search_memory,
    load_index,
    check_conflict,
    touch_last_used,
    get_index_content,
)
from my_code.memory.context import get_memory_context, inject_memory
from my_code.memory.tools import MemorySaveTool, MemorySearchTool, MemoryDeleteTool, MemoryListTool


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def temp_memory_dir(tmp_path: Path) -> Path:
    """Create a temporary memory directory."""
    mem_dir = tmp_path / "memory"
    mem_dir.mkdir(parents=True, exist_ok=True)
    return mem_dir


@pytest.fixture
def mock_user_memory_dir(temp_memory_dir: Path):
    """Patch USER_MEMORY_DIR to use temp directory."""
    with patch("my_code.memory.store.USER_MEMORY_DIR", temp_memory_dir):
        yield temp_memory_dir


@pytest.fixture
def mock_project_memory_dir(tmp_path: Path):
    """Patch project memory directory."""
    project_dir = tmp_path / ".my-code" / "memory"
    project_dir.mkdir(parents=True, exist_ok=True)
    with patch("my_code.memory.store.Path.cwd", return_value=tmp_path):
        yield project_dir


@pytest.fixture
def sample_entry():
    """Create a sample MemoryEntry."""
    return MemoryEntry(
        name="Test Memory",
        description="A test memory entry",
        type="user",
        content="This is test content for the memory entry.",
        scope="user",
    )


@pytest.fixture
def mock_tool_registry():
    """Create a mock tool registry."""
    registry = MagicMock()
    return registry


# ===========================================================================
# Test slugify (~8 tests)
# ===========================================================================


class TestSlugify:
    """Tests for _slugify function."""

    def test_basic_slug(self):
        """Test basic slug generation."""
        assert _slugify("Hello World") == "hello_world"

    def test_uppercase(self):
        """Test uppercase conversion."""
        assert _slugify("HELLO") == "hello"

    def test_special_characters(self):
        """Test removal of special characters."""
        assert _slugify("Hello@#$%World") == "helloworld"

    def test_unicode_characters(self):
        """Test removal of non-ASCII characters."""
        assert _slugify("Hello 世界") == "hello"

    def test_multiple_spaces(self):
        """Test multiple spaces converted to single underscore."""
        assert _slugify("Hello    World") == "hello_world"

    def test_leading_trailing_spaces(self):
        """Test stripping of leading/trailing spaces."""
        assert _slugify("  Hello World  ") == "hello_world"

    def test_max_length(self):
        """Test slug is truncated to max length."""
        long_name = "a" * 100
        slug = _slugify(long_name)
        assert len(slug) <= 60

    def test_empty_string(self):
        """Test empty string returns 'memory'."""
        assert _slugify("") == "memory"

    def test_only_special_chars(self):
        """Test string with only special characters."""
        assert _slugify("@#$%^&*()") == "memory"

    def test_with_dashes(self):
        """Test that dashes are preserved."""
        assert _slugify("hello-world") == "hello-world"

    def test_with_dots(self):
        """Test that dots are preserved."""
        assert _slugify("test.file.name") == "test.file.name"


# ===========================================================================
# Test parse_frontmatter (~8 tests)
# ===========================================================================


class TestParseFrontmatter:
    """Tests for parse_frontmatter function."""

    def test_valid_frontmatter(self):
        """Test parsing valid frontmatter."""
        text = "---\nname: test\nvalue: 123\n---\nBody content"
        fm, body = parse_frontmatter(text)
        assert fm == {"name": "test", "value": 123}
        assert body == "Body content"

    def test_no_frontmatter(self):
        """Test text without frontmatter."""
        text = "Just body content"
        fm, body = parse_frontmatter(text)
        assert fm == {}
        assert body == "Just body content"

    def test_empty_frontmatter(self):
        """Test empty frontmatter block."""
        text = "---\n---\nBody"
        fm, body = parse_frontmatter(text)
        assert fm == {}
        assert body == "Body"

    def test_invalid_yaml(self):
        """Test invalid YAML in frontmatter."""
        text = "---\n: invalid yaml\n---\nBody"
        fm, body = parse_frontmatter(text)
        # Should return empty dict on YAML error
        assert isinstance(fm, dict)
        assert body == "Body"

    def test_frontmatter_only(self):
        """Test frontmatter without body."""
        text = "---\nkey: value\n---"
        fm, body = parse_frontmatter(text)
        assert fm == {"key": "value"}
        assert body == ""

    def test_multiline_body(self):
        """Test body with multiple lines."""
        text = "---\nkey: value\n---\nLine 1\nLine 2\nLine 3"
        fm, body = parse_frontmatter(text)
        assert "Line 1" in body
        assert "Line 3" in body

    def test_nested_frontmatter(self):
        """Test nested YAML structures."""
        text = "---\nparent:\n  child: value\n---\nBody"
        fm, body = parse_frontmatter(text)
        assert isinstance(fm, dict)

    def test_frontmatter_with_lists(self):
        """Test frontmatter with YAML lists."""
        text = "---\nitems:\n  - one\n  - two\n---\nBody"
        fm, body = parse_frontmatter(text)
        assert "items" in fm


# ===========================================================================
# Test save and load (~10 tests)
# ===========================================================================


class TestSaveAndLoad:
    """Tests for save_memory and load_entries."""

    def test_save_and_load(self, mock_user_memory_dir):
        """Test basic save and load cycle."""
        entry = MemoryEntry(
            name="test-save",
            description="Test save",
            type="user",
            content="Test content",
            scope="user",
        )
        save_memory(entry, scope="user")
        entries = load_entries(scope="user")
        assert len(entries) == 1
        assert entries[0].name == "test-save"
        assert entries[0].content == "Test content"

    def test_save_creates_file(self, mock_user_memory_dir):
        """Test that save creates a .md file."""
        entry = MemoryEntry(
            name="file-test",
            description="Test",
            content="Content",
        )
        save_memory(entry)
        # Filter out MEMORY.md (index file)
        files = [f for f in mock_user_memory_dir.glob("*.md") if f.name != "MEMORY.md"]
        assert len(files) == 1
        assert files[0].name == "file-test.md"

    def test_save_multiple_entries(self, mock_user_memory_dir):
        """Test saving multiple entries."""
        for i in range(3):
            entry = MemoryEntry(
                name=f"entry-{i}",
                description=f"Test {i}",
                content=f"Content {i}",
            )
            save_memory(entry)
        entries = load_entries()
        assert len(entries) == 3

    def test_load_empty_directory(self, mock_user_memory_dir):
        """Test loading from empty directory."""
        entries = load_entries()
        assert len(entries) == 0

    def test_save_preserves_type(self, mock_user_memory_dir):
        """Test that memory type is preserved."""
        entry = MemoryEntry(
            name="type-test",
            description="Test",
            type="project",
            content="Content",
        )
        save_memory(entry)
        entries = load_entries()
        assert entries[0].type == "project"

    def test_save_invalid_type(self, mock_user_memory_dir):
        """Test that invalid type defaults to user."""
        entry = MemoryEntry(
            name="invalid-type",
            description="Test",
            type="invalid_type",
            content="Content",
        )
        save_memory(entry)
        entries = load_entries()
        assert entries[0].type == "user"

    def test_save_with_confidence(self, mock_user_memory_dir):
        """Test saving with confidence score."""
        entry = MemoryEntry(
            name="confidence-test",
            description="Test",
            content="Content",
            confidence=0.85,
        )
        save_memory(entry)
        entries = load_entries()
        assert entries[0].confidence == 0.85

    def test_save_with_source(self, mock_user_memory_dir):
        """Test saving with source field."""
        entry = MemoryEntry(
            name="source-test",
            description="Test",
            content="Content",
            source="model",
        )
        save_memory(entry)
        entries = load_entries()
        assert entries[0].source == "model"

    def test_file_path_set_after_save(self, mock_user_memory_dir):
        """Test that file_path is set after saving."""
        entry = MemoryEntry(
            name="path-test",
            description="Test",
            content="Content",
        )
        save_memory(entry)
        assert entry.file_path != ""
        assert "path-test.md" in entry.file_path

    def test_created_timestamp_set(self, mock_user_memory_dir):
        """Test that created timestamp is set."""
        entry = MemoryEntry(
            name="timestamp-test",
            description="Test",
            content="Content",
        )
        save_memory(entry)
        entries = load_entries()
        assert entries[0].created != ""


# ===========================================================================
# Test delete_memory (~5 tests)
# ===========================================================================


class TestDeleteMemory:
    """Tests for delete_memory function."""

    def test_delete_existing(self, mock_user_memory_dir):
        """Test deleting an existing memory."""
        entry = MemoryEntry(name="to-delete", description="Test", content="Content")
        save_memory(entry)
        result = delete_memory("to-delete")
        assert result is True
        entries = load_entries()
        assert len(entries) == 0

    def test_delete_nonexistent(self, mock_user_memory_dir):
        """Test deleting non-existent memory."""
        result = delete_memory("does-not-exist")
        assert result is False

    def test_delete_updates_index(self, mock_user_memory_dir):
        """Test that deleting updates the index file."""
        entry1 = MemoryEntry(name="entry1", description="Test1", content="C1")
        entry2 = MemoryEntry(name="entry2", description="Test2", content="C2")
        save_memory(entry1)
        save_memory(entry2)
        delete_memory("entry1")
        index = get_index_content("user")
        assert "entry2" in index
        assert "entry1" not in index

    def test_delete_project_scope(self, mock_project_memory_dir):
        """Test deleting from project scope."""
        entry = MemoryEntry(
            name="project-entry",
            description="Test",
            content="Content",
            scope="project",
        )
        save_memory(entry, scope="project")
        result = delete_memory("project-entry", scope="project")
        assert result is True

    def test_delete_case_sensitive(self, mock_user_memory_dir):
        """Test that delete is case-sensitive for slug."""
        entry = MemoryEntry(name="TestCase", description="Test", content="Content")
        save_memory(entry)
        # Slugify converts to lowercase
        result = delete_memory("TestCase")
        assert result is True


# ===========================================================================
# Test search_memory (~6 tests)
# ===========================================================================


class TestSearchMemory:
    """Tests for search_memory function."""

    def test_search_by_name(self, mock_user_memory_dir):
        """Test searching by memory name."""
        entry = MemoryEntry(name="Python Tips", description="Tips", content="Use list comprehensions")
        save_memory(entry)
        results = search_memory("Python")
        assert len(results) == 1
        assert results[0].name == "Python Tips"

    def test_search_by_description(self, mock_user_memory_dir):
        """Test searching by description."""
        entry = MemoryEntry(name="Entry1", description="Important Python tips", content="Content")
        save_memory(entry)
        results = search_memory("Python")
        assert len(results) == 1

    def test_search_by_content(self, mock_user_memory_dir):
        """Test searching by content."""
        entry = MemoryEntry(name="Entry1", description="Test", content="This contains Python code")
        save_memory(entry)
        results = search_memory("Python")
        assert len(results) == 1

    def test_search_case_insensitive(self, mock_user_memory_dir):
        """Test that search is case-insensitive."""
        entry = MemoryEntry(name="Python", description="Test", content="PYTHON is great")
        save_memory(entry)
        results = search_memory("python")
        assert len(results) == 1
        results = search_memory("PYTHON")
        assert len(results) == 1

    def test_search_no_results(self, mock_user_memory_dir):
        """Test search with no matching results."""
        entry = MemoryEntry(name="Entry1", description="Test", content="Content")
        save_memory(entry)
        results = search_memory("nonexistent")
        assert len(results) == 0

    def test_search_multiple_scopes(self, mock_user_memory_dir, mock_project_memory_dir):
        """Test searching across multiple scopes."""
        entry1 = MemoryEntry(name="UserEntry", description="Test", content="User content", scope="user")
        entry2 = MemoryEntry(name="ProjectEntry", description="Test", content="Project content", scope="project")
        save_memory(entry1, scope="user")
        save_memory(entry2, scope="project")
        results = search_memory("content", scope="all")
        assert len(results) == 2


# ===========================================================================
# Test load_index and index format (~5 tests)
# ===========================================================================


class TestLoadIndex:
    """Tests for load_index and index format."""

    def test_load_index_user_scope(self, mock_user_memory_dir):
        """Test loading index for user scope."""
        entry = MemoryEntry(name="Test", description="Test", content="Content")
        save_memory(entry)
        entries = load_index(scope="user")
        assert len(entries) == 1

    def test_load_index_project_scope(self, mock_project_memory_dir):
        """Test loading index for project scope."""
        entry = MemoryEntry(name="Test", description="Test", content="Content", scope="project")
        save_memory(entry, scope="project")
        entries = load_index(scope="project")
        assert len(entries) == 1

    def test_load_index_all_scopes(self, mock_user_memory_dir, mock_project_memory_dir):
        """Test loading from all scopes."""
        entry1 = MemoryEntry(name="User", description="Test", content="C1", scope="user")
        entry2 = MemoryEntry(name="Project", description="Test", content="C2", scope="project")
        save_memory(entry1, scope="user")
        save_memory(entry2, scope="project")
        entries = load_index(scope="all")
        assert len(entries) == 2

    def test_index_file_format(self, mock_user_memory_dir):
        """Test that index file has correct format."""
        entry = MemoryEntry(name="TestEntry", description="Test desc", content="Content", type="user")
        save_memory(entry)
        index = get_index_content("user")
        assert "# Memory Index" in index
        assert "TestEntry" in index
        assert "| Name | Type | Description |" in index

    def test_index_updated_after_save(self, mock_user_memory_dir):
        """Test that index is updated after saving."""
        entry1 = MemoryEntry(name="Entry1", description="Test1", content="C1")
        save_memory(entry1)
        index1 = get_index_content("user")
        entry2 = MemoryEntry(name="Entry2", description="Test2", content="C2")
        save_memory(entry2)
        index2 = get_index_content("user")
        assert "Entry1" in index2
        assert "Entry2" in index2


# ===========================================================================
# Test check_conflict (~4 tests)
# ===========================================================================


class TestCheckConflict:
    """Tests for check_conflict function."""

    def test_no_conflict_new_entry(self, mock_user_memory_dir):
        """Test no conflict for new entry."""
        entry = MemoryEntry(name="New Entry", description="Test", content="Content")
        conflict = check_conflict(entry)
        assert conflict is None

    def test_conflict_different_content(self, mock_user_memory_dir):
        """Test conflict detection when content differs."""
        entry1 = MemoryEntry(name="Conflict Test", description="Test", content="Original content")
        save_memory(entry1)
        entry2 = MemoryEntry(name="Conflict Test", description="Test", content="Different content")
        conflict = check_conflict(entry2)
        assert conflict is not None
        assert "existing" in conflict
        assert "slug" in conflict

    def test_no_conflict_same_content(self, mock_user_memory_dir):
        """Test no conflict when content is the same."""
        entry = MemoryEntry(name="Same Content", description="Test", content="Identical")
        save_memory(entry)
        conflict = check_conflict(entry)
        # Same content should not trigger conflict
        assert conflict is None

    def test_conflict_returns_existing_entry(self, mock_user_memory_dir):
        """Test that conflict returns the existing entry."""
        entry1 = MemoryEntry(name="Test", description="Original", content="Original")
        save_memory(entry1)
        entry2 = MemoryEntry(name="Test", description="New", content="New")
        conflict = check_conflict(entry2)
        assert conflict["existing"].content == "Original"


# ===========================================================================
# Test touch_last_used (~3 tests)
# ===========================================================================


class TestTouchLastUsed:
    """Tests for touch_last_used function."""

    def test_touch_updates_timestamp(self, mock_user_memory_dir):
        """Test that touch updates last_used_at."""
        entry = MemoryEntry(name="Touch Test", description="Test", content="Content")
        save_memory(entry)
        entries = load_entries()
        old_timestamp = entries[0].last_used_at

        # Touch the file
        touch_last_used(entries[0].file_path)
        entries = load_entries()
        new_timestamp = entries[0].last_used_at
        assert new_timestamp != ""
        assert new_timestamp != old_timestamp

    def test_touch_nonexistent_file(self, mock_user_memory_dir):
        """Test touch on non-existent file (should not raise)."""
        touch_last_used("/nonexistent/path.md")  # Should not raise

    def test_touch_preserves_other_fields(self, mock_user_memory_dir):
        """Test that touch preserves other fields."""
        entry = MemoryEntry(
            name="Preserve Test",
            description="Test",
            content="Content",
            type="reference",
        )
        save_memory(entry)
        entries = load_entries()
        touch_last_used(entries[0].file_path)
        entries = load_entries()
        assert entries[0].name == "Preserve Test"
        assert entries[0].type == "reference"


# ===========================================================================
# Test Memory Tools (~8 tests)
# ===========================================================================


class TestMemoryTools:
    """Tests for MemorySaveTool, MemorySearchTool, etc."""

    def test_memory_save_tool(self, mock_user_memory_dir):
        """Test MemorySaveTool execution."""
        tool = MemorySaveTool()
        result = tool.execute(
            name="Tool Test",
            description="Test from tool",
            content="Tool content",
        )
        assert result.is_error is False
        assert "saved" in result.content.lower()

    def test_memory_save_tool_invalid_type(self, mock_user_memory_dir):
        """Test MemorySaveTool with invalid type."""
        tool = MemorySaveTool()
        result = tool.execute(
            name="Invalid",
            description="Test",
            content="Content",
            type="invalid_type",
        )
        assert result.is_error is True
        assert "invalid" in result.content.lower()

    def test_memory_search_tool(self, mock_user_memory_dir):
        """Test MemorySearchTool execution."""
        # First save something
        entry = MemoryEntry(name="Search Me", description="Find me", content="Searchable content")
        save_memory(entry)

        tool = MemorySearchTool()
        result = tool.execute(query="Search")
        assert result.is_error is False
        assert "Search Me" in result.content

    def test_memory_search_tool_no_results(self, mock_user_memory_dir):
        """Test MemorySearchTool with no results."""
        tool = MemorySearchTool()
        result = tool.execute(query="nonexistent")
        assert "No memories found" in result.content

    def test_memory_delete_tool(self, mock_user_memory_dir):
        """Test MemoryDeleteTool execution."""
        entry = MemoryEntry(name="Delete Me", description="Test", content="Content")
        save_memory(entry)

        tool = MemoryDeleteTool()
        result = tool.execute(name="Delete Me")
        assert result.is_error is False
        assert "deleted" in result.content.lower()

    def test_memory_delete_tool_nonexistent(self, mock_user_memory_dir):
        """Test MemoryDeleteTool on non-existent entry."""
        tool = MemoryDeleteTool()
        result = tool.execute(name="Does Not Exist")
        assert result.is_error is True

    def test_memory_list_tool(self, mock_user_memory_dir):
        """Test MemoryListTool execution."""
        entry1 = MemoryEntry(name="List1", description="Test1", content="C1")
        entry2 = MemoryEntry(name="List2", description="Test2", content="C2")
        save_memory(entry1)
        save_memory(entry2)

        tool = MemoryListTool()
        result = tool.execute()
        assert "List1" in result.content
        assert "List2" in result.content

    def test_memory_list_tool_empty(self, mock_user_memory_dir):
        """Test MemoryListTool with no memories."""
        tool = MemoryListTool()
        result = tool.execute()
        assert "No memories" in result.content


# ===========================================================================
# Test inject_memory (~3 tests)
# ===========================================================================


class TestInjectMemory:
    """Tests for memory context injection."""

    def test_get_memory_context_empty(self, mock_user_memory_dir):
        """Test get_memory_context with no memories."""
        context = get_memory_context()
        assert context == ""

    def test_get_memory_context_with_memories(self, mock_user_memory_dir):
        """Test get_memory_context with memories."""
        entry = MemoryEntry(name="Context Test", description="Test", content="Content")
        save_memory(entry)

        context = get_memory_context()
        assert "memory_context" in context
        assert "Context Test" in context

    def test_inject_memory_into_messages(self, mock_user_memory_dir):
        """Test inject_memory adds context to system message."""
        entry = MemoryEntry(name="Inject Test", description="Test", content="Content")
        save_memory(entry)

        messages = [{"role": "user", "content": "Hello"}]
        result = inject_memory(messages)
        # Should add system message
        system_msgs = [m for m in result if m.get("role") == "system"]
        assert len(system_msgs) == 1
        assert "Inject Test" in system_msgs[0]["content"]

    def test_inject_memory_augments_existing_system(self, mock_user_memory_dir):
        """Test inject_memory augments existing system message."""
        entry = MemoryEntry(name="Augment Test", description="Test", content="Content")
        save_memory(entry)

        messages = [{"role": "system", "content": "You are helpful."}]
        result = inject_memory(messages)
        system_msg = [m for m in result if m.get("role") == "system"][0]
        assert "You are helpful." in system_msg["content"]
        assert "Augment Test" in system_msg["content"]


# ===========================================================================
# Additional edge case tests (~3 tests)
# ===========================================================================


class TestMemoryEdgeCases:
    """Edge case tests for memory module."""

    def test_memory_entry_defaults(self):
        """Test MemoryEntry default values."""
        entry = MemoryEntry(name="Test", description="Test", content="Content")
        assert entry.type == "user"
        assert entry.scope == "user"
        assert entry.confidence == 1.0
        assert entry.source == "user"

    def test_save_with_empty_content(self, mock_user_memory_dir):
        """Test saving memory with empty content."""
        entry = MemoryEntry(name="Empty", description="Test", content="")
        save_memory(entry)
        entries = load_entries()
        assert len(entries) == 1
        assert entries[0].content == ""

    def test_search_with_empty_query(self, mock_user_memory_dir):
        """Test searching with empty query."""
        entry = MemoryEntry(name="Test", description="Test", content="Content")
        save_memory(entry)
        results = search_memory("")
        # Empty query should match everything
        assert len(results) >= 1
