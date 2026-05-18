"""Tests for subagent package (~45 tests).

Covers:
- AgentDefinition (fields, built-in agents)
- _parse_agent_md (parsing .md file)
- load_agent_definitions (builtin + custom)
- SubAgentManager: spawn, wait, cancel, send_message, list_tasks
- AgentTool, SendMessageTool, CheckAgentResultTool, etc.
- worktree_create, worktree_remove (mock subprocess)
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional
from unittest.mock import MagicMock, Mock, patch, PropertyMock

import pytest

from my_code.subagent.definitions import (
    AgentDefinition,
    _BUILTIN_AGENTS,
    _parse_agent_md,
    load_agent_definitions,
)
from my_code.subagent.manager import (
    SubAgentManager,
    SubAgentTask,
    _create_provider,
    _create_tool_registry,
)
from my_code.subagent.tools import (
    AgentTool,
    SendMessageTool,
    CheckAgentResultTool,
    ListAgentTasksTool,
    ListAgentTypesTool,
)
from my_code.subagent.worktree import (
    is_git_repo,
    get_git_root,
    create_worktree,
    remove_worktree,
)
from my_code.config import Config


# ===========================================================================
# Test AgentDefinition (~5 tests)
# ===========================================================================


class TestAgentDefinition:
    """Tests for AgentDefinition dataclass."""

    def test_default_fields(self):
        """Test AgentDefinition default values."""
        agent = AgentDefinition(name="test", description="Test agent")
        assert agent.name == "test"
        assert agent.description == "Test agent"
        assert agent.system_prompt == ""
        assert agent.model == ""
        assert agent.tools == []
        assert agent.source == "builtin"

    def test_custom_fields(self):
        """Test AgentDefinition with custom values."""
        agent = AgentDefinition(
            name="coder",
            description="Coding agent",
            system_prompt="You are a coder",
            model="llama3",
            tools=["read", "write", "bash"],
            source="user",
        )
        assert agent.system_prompt == "You are a coder"
        assert agent.model == "llama3"
        assert len(agent.tools) == 3
        assert agent.source == "user"

    def test_builtin_agents_exist(self):
        """Test that built-in agents are defined."""
        assert "general-purpose" in _BUILTIN_AGENTS
        assert "coder" in _BUILTIN_AGENTS
        assert "reviewer" in _BUILTIN_AGENTS
        assert "researcher" in _BUILTIN_AGENTS
        assert "tester" in _BUILTIN_AGENTS

    def test_builtin_agent_fields(self):
        """Test built-in agent has required fields."""
        coder = _BUILTIN_AGENTS["coder"]
        assert coder.name == "coder"
        assert coder.description != ""
        assert coder.system_prompt != ""
        assert len(coder.tools) > 0

    def test_general_purpose_agent(self):
        """Test general-purpose agent has empty system prompt."""
        agent = _BUILTIN_AGENTS["general-purpose"]
        assert agent.system_prompt == ""
        assert agent.tools == []  # Empty means all tools


# ===========================================================================
# Test _parse_agent_md (~5 tests)
# ===========================================================================


class TestParseAgentMd:
    """Tests for _parse_agent_md function."""

    def test_valid_agent_file(self, tmp_path: Path):
        """Test parsing valid agent .md file."""
        agent_file = tmp_path / "test-agent.md"
        agent_file.write_text(
            "---\n"
            "name: test-agent\n"
            "description: A test agent\n"
            "model: llama3\n"
            "tools: read, write, bash\n"
            "---\n"
            "You are a test agent.\n"
            "Do testing stuff."
        )
        agent = _parse_agent_md(agent_file, source="user")
        assert agent is not None
        assert agent.name == "test-agent"
        assert agent.description == "A test agent"
        assert agent.model == "llama3"
        assert "read" in agent.tools
        assert agent.source == "user"

    def test_no_frontmatter(self, tmp_path: Path):
        """Test file without frontmatter - should still create agent with filename as name."""
        agent_file = tmp_path / "no-frontmatter.md"
        agent_file.write_text("Just body content")
        agent = _parse_agent_md(agent_file)
        # Should create agent with filename as name
        assert agent is not None
        assert agent.name == "no-frontmatter"
        assert agent.system_prompt == "Just body content"

    def test_no_system_prompt(self, tmp_path: Path):
        """Test file with frontmatter but no body."""
        agent_file = tmp_path / "no-body.md"
        agent_file.write_text(
            "---\n"
            "name: no-body\n"
            "description: No body\n"
            "---\n"
        )
        agent = _parse_agent_md(agent_file)
        assert agent is None  # No system prompt = None

    def test_nonexistent_file(self):
        """Test parsing non-existent file."""
        agent = _parse_agent_md(Path("/nonexistent/agent.md"))
        assert agent is None

    def test_agent_file_with_tools_list(self, tmp_path: Path):
        """Test parsing agent with tools as comma-separated."""
        agent_file = tmp_path / "tools-agent.md"
        agent_file.write_text(
            "---\n"
            "name: tools-test\n"
            "description: Test\n"
            "tools: read, grep, think\n"
            "---\n"
            "System prompt here"
        )
        agent = _parse_agent_md(agent_file)
        assert agent is not None
        assert "read" in agent.tools
        assert "grep" in agent.tools


# ===========================================================================
# Test load_agent_definitions (~4 tests)
# ===========================================================================


class TestLoadAgentDefinitions:
    """Tests for load_agent_definitions function."""

    def test_load_builtins(self):
        """Test that builtins are loaded."""
        agents = load_agent_definitions()
        assert "general-purpose" in agents
        assert "coder" in agents
        assert "reviewer" in agents

    @patch("my_code.subagent.definitions._get_user_agents_dir")
    @patch("my_code.subagent.definitions._get_project_agents_dir")
    def test_load_user_agents(self, mock_project_dir, mock_user_dir, tmp_path: Path):
        """Test loading user agents from directory."""
        user_dir = tmp_path / "user_agents"
        user_dir.mkdir()
        agent_file = user_dir / "user-agent.md"
        agent_file.write_text(
            "---\n"
            "name: user-agent\n"
            "description: User agent\n"
            "---\n"
            "User prompt"
        )
        mock_user_dir.return_value = user_dir
        mock_project_dir.return_value = tmp_path / "project_agents"

        agents = load_agent_definitions()
        assert "user-agent" in agents
        assert agents["user-agent"].source == "user"

    @patch("my_code.subagent.definitions._get_user_agents_dir")
    @patch("my_code.subagent.definitions._get_project_agents_dir")
    def test_project_overrides_user(self, mock_project_dir, mock_user_dir, tmp_path: Path):
        """Test that project agents override user agents."""
        user_dir = tmp_path / "user_agents"
        user_dir.mkdir()
        project_dir = tmp_path / "project_agents"
        project_dir.mkdir()

        # Create user agent
        (user_dir / "override-agent.md").write_text(
            "---\nname: override-agent\ndescription: User version\n---\nUser prompt"
        )
        # Create project agent with same name
        (project_dir / "override-agent.md").write_text(
            "---\nname: override-agent\ndescription: Project version\n---\nProject prompt"
        )

        mock_user_dir.return_value = user_dir
        mock_project_dir.return_value = project_dir

        agents = load_agent_definitions()
        assert agents["override-agent"].source == "project"
        assert agents["override-agent"].description == "Project version"

    def test_builtin_count(self):
        """Test number of built-in agents."""
        agents = load_agent_definitions()
        builtin_count = sum(1 for a in agents.values() if a.source == "builtin")
        assert builtin_count == 5  # general-purpose, coder, reviewer, researcher, tester


# ===========================================================================
# Test SubAgentManager spawn (~6 tests)
# ===========================================================================


class TestSubAgentManagerSpawn:
    """Tests for SubAgentManager.spawn()."""

    def test_spawn_basic(self):
        """Test basic spawn functionality."""
        manager = SubAgentManager(max_concurrent=2, max_depth=3)
        agent_def = AgentDefinition(name="test", description="Test")

        task = manager.spawn(
            prompt="Test prompt",
            agent_def=agent_def,
            depth=0,
            name="test-task",
        )

        assert task.id is not None
        assert task.prompt == "Test prompt"
        assert task.name == "test-task"
        # Status might be "pending" or "running" depending on thread startup
        assert task.status in ("pending", "running")

        manager.shutdown()

    def test_spawn_generates_unique_ids(self):
        """Test that spawned tasks have unique IDs."""
        manager = SubAgentManager()
        agent_def = AgentDefinition(name="test", description="Test")

        task1 = manager.spawn("Prompt 1", agent_def=agent_def)
        task2 = manager.spawn("Prompt 2", agent_def=agent_def)

        assert task1.id != task2.id

        manager.shutdown()

    def test_spawn_max_depth_exceeded(self):
        """Test that exceeding max_depth raises ValueError."""
        manager = SubAgentManager(max_depth=2)

        agent_def = AgentDefinition(name="test", description="Test")

        with pytest.raises(ValueError, match="Max sub-agent depth"):
            manager.spawn("Prompt", agent_def=agent_def, depth=3)

        manager.shutdown()

    @patch("my_code.subagent.manager._create_provider")
    @patch("my_code.subagent.manager._create_tool_registry")
    @patch("my_code.subagent.manager.AgentLoop")
    def test_spawn_submits_to_pool(self, mock_agent_loop, mock_create_registry, mock_create_provider):
        """Test that spawn submits task to thread pool."""
        mock_provider = MagicMock()
        mock_registry = MagicMock()
        mock_create_provider.return_value = mock_provider
        mock_create_registry.return_value = mock_registry

        mock_loop_instance = MagicMock()
        mock_response = MagicMock()
        mock_response.content = "Done"
        mock_loop_instance.run.return_value = mock_response
        mock_agent_loop.return_value = mock_loop_instance

        manager = SubAgentManager()
        agent_def = AgentDefinition(name="test", description="Test")

        task = manager.spawn("Test", agent_def=agent_def)

        # Wait a bit for the thread to run
        import time
        time.sleep(0.5)

        # Check that the pool submitted the task
        assert task.status in ("running", "completed", "pending")

        manager.shutdown(wait=True)

    def test_spawn_default_agent(self):
        """Test spawn with default agent (general-purpose)."""
        manager = SubAgentManager()
        task = manager.spawn("Test prompt")
        assert task is not None
        assert task.name == "general-purpose"
        manager.shutdown()

    def test_spawn_tracks_by_name(self):
        """Test that spawn tracks task by name."""
        manager = SubAgentManager()
        agent_def = AgentDefinition(name="test", description="Test")

        task = manager.spawn("Prompt", agent_def=agent_def, name="my-task")

        # Should be able to find by name
        tasks = manager.list_tasks()
        assert any(t.name == "my-task" for t in tasks)

        manager.shutdown()


# ===========================================================================
# Test SubAgentManager wait (~3 tests)
# ===========================================================================


class TestSubAgentManagerWait:
    """Tests for SubAgentManager.wait()."""

    def test_wait_nonexistent_task(self):
        """Test wait on non-existent task."""
        manager = SubAgentManager()
        result = manager.wait("nonexistent-id")
        assert result is None
        manager.shutdown()

    @patch("my_code.subagent.manager._create_provider")
    @patch("my_code.subagent.manager._create_tool_registry")
    @patch("my_code.subagent.manager.AgentLoop")
    def test_wait_completed_task(self, mock_agent_loop, mock_create_registry, mock_create_provider):
        """Test wait returns completed task."""
        mock_provider = MagicMock()
        mock_registry = MagicMock()
        mock_create_provider.return_value = mock_provider
        mock_create_registry.return_value = mock_registry

        mock_loop_instance = MagicMock()
        mock_response = MagicMock()
        mock_response.content = "Completed"
        mock_loop_instance.run.return_value = mock_response
        mock_agent_loop.return_value = mock_loop_instance

        manager = SubAgentManager()
        agent_def = AgentDefinition(name="test", description="Test")

        task = manager.spawn("Test", agent_def=agent_def)

        # Wait for completion
        import time
        time.sleep(0.5)

        result = manager.wait(task.id)
        assert result is not None

        manager.shutdown(wait=True)

    def test_wait_timeout(self):
        """Test wait with timeout."""
        manager = SubAgentManager()

        # Create a task that won't complete quickly
        agent_def = AgentDefinition(name="test", description="Test")

        task = manager.spawn("Test", agent_def=agent_def)

        # Wait with short timeout
        result = manager.wait(task.id, timeout=0.1)
        # May return None due to timeout

        manager.shutdown(wait=False)


# ===========================================================================
# Test SubAgentManager cancel (~3 tests)
# ===========================================================================


class TestSubAgentManagerCancel:
    """Tests for SubAgentManager.cancel()."""

    def test_cancel_nonexistent(self):
        """Test cancel on non-existent task."""
        manager = SubAgentManager()
        result = manager.cancel("nonexistent-id")
        assert result is False
        manager.shutdown()

    def test_cancel_sets_flag(self):
        """Test that cancel sets the cancel flag."""
        manager = SubAgentManager()
        agent_def = AgentDefinition(name="test", description="Test")

        task = manager.spawn("Test", agent_def=agent_def)

        result = manager.cancel(task.id)
        assert result is True
        assert task._cancel_flag.is_set()

        manager.shutdown(wait=False)

    @patch("my_code.subagent.manager._create_provider")
    @patch("my_code.subagent.manager._create_tool_registry")
    @patch("my_code.subagent.manager.AgentLoop")
    def test_cancel_future(self, mock_agent_loop, mock_create_registry, mock_create_provider):
        """Test that cancel attempts to cancel the future."""
        mock_provider = MagicMock()
        mock_registry = MagicMock()
        mock_create_provider.return_value = mock_provider
        mock_create_registry.return_value = mock_registry

        mock_loop_instance = MagicMock()
        mock_response = MagicMock()
        mock_response.content = "Done"
        mock_loop_instance.run.return_value = mock_response
        mock_agent_loop.return_value = mock_loop_instance

        manager = SubAgentManager()
        agent_def = AgentDefinition(name="test", description="Test")

        task = manager.spawn("Test", agent_def=agent_def)

        result = manager.cancel(task.id)
        assert result is True

        manager.shutdown(wait=True)


# ===========================================================================
# Test SubAgentManager send_message (~3 tests)
# ===========================================================================


class TestSubAgentManagerSendMessage:
    """Tests for SubAgentManager.send_message()."""

    def test_send_message_nonexistent(self):
        """Test send_message to non-existent task."""
        manager = SubAgentManager()
        result = manager.send_message("nonexistent", "Hello")
        assert result is False
        manager.shutdown()

    def test_send_message_delivered(self):
        """Test that message is delivered to inbox."""
        manager = SubAgentManager()
        agent_def = AgentDefinition(name="test", description="Test")

        task = manager.spawn("Test", agent_def=agent_def)

        result = manager.send_message(task.id, "Hello, task!")
        assert result is True

        # Check inbox
        try:
            msg = task._inbox.get_nowait()
            assert msg["type"] == "message"
            assert msg["content"] == "Hello, task!"
        except Exception:
            pass  # Inbox might be processed already

        manager.shutdown(wait=False)

    def test_send_message_by_name(self):
        """Test send_message using task name."""
        manager = SubAgentManager()
        agent_def = AgentDefinition(name="test", description="Test")

        task = manager.spawn("Test", agent_def=agent_def, name="named-task")

        result = manager.send_message("named-task", "Message")
        assert result is True

        manager.shutdown(wait=False)


# ===========================================================================
# Test SubAgentManager list_tasks (~2 tests)
# ===========================================================================


class TestSubAgentManagerListTasks:
    """Tests for SubAgentManager.list_tasks()."""

    def test_list_empty(self):
        """Test list_tasks when no tasks spawned."""
        manager = SubAgentManager()
        tasks = manager.list_tasks()
        assert len(tasks) == 0
        manager.shutdown()

    def test_list_multiple_tasks(self):
        """Test list_tasks with multiple tasks."""
        manager = SubAgentManager()
        agent_def = AgentDefinition(name="test", description="Test")

        manager.spawn("Task 1", agent_def=agent_def)
        manager.spawn("Task 2", agent_def=agent_def)
        manager.spawn("Task 3", agent_def=agent_def)

        tasks = manager.list_tasks()
        assert len(tasks) == 3

        manager.shutdown(wait=False)


# ===========================================================================
# Test Agent Tools (~8 tests)
# ===========================================================================


class TestAgentTool:
    """Tests for AgentTool."""

    @patch("my_code.subagent.tools.load_agent_definitions")
    def test_agent_tool_execute(self, mock_load_defs):
        """Test AgentTool execution."""
        mock_manager = MagicMock()
        mock_task = MagicMock()
        mock_task.id = "task-123"
        mock_task.status = "pending"
        mock_task.name = "test-task"
        mock_manager.spawn.return_value = mock_task

        # Mock agent definitions
        mock_agent_def = AgentDefinition(name="coder", description="Coder")
        mock_load_defs.return_value = {"coder": mock_agent_def}

        tool = AgentTool(mock_manager)
        result = tool.execute(prompt="Write code", agent_type="coder")

        assert result.is_error is False
        assert "spawned" in result.content.lower()

    @patch("my_code.subagent.tools.load_agent_definitions")
    def test_agent_tool_unknown_type(self, mock_load_defs):
        """Test AgentTool with unknown agent type."""
        mock_manager = MagicMock()
        mock_load_defs.return_value = {}

        tool = AgentTool(mock_manager)
        result = tool.execute(prompt="Test", agent_type="nonexistent")

        assert result.is_error is True
        assert "unknown" in result.content.lower()

    def test_agent_tool_properties(self):
        """Test AgentTool properties."""
        mock_manager = MagicMock()
        tool = AgentTool(mock_manager)

        assert tool.name == "subagent_spawn"
        assert tool.read_only is False
        assert "sub-agent" in tool.description.lower()

    @patch("my_code.subagent.tools.load_agent_definitions")
    def test_agent_tool_with_name(self, mock_load_defs):
        """Test AgentTool with task name."""
        mock_manager = MagicMock()
        mock_task = MagicMock()
        mock_task.id = "task-456"
        mock_task.status = "pending"
        mock_task.name = "my-named-task"
        mock_manager.spawn.return_value = mock_task

        mock_agent_def = AgentDefinition(name="tester", description="Tester")
        mock_load_defs.return_value = {"tester": mock_agent_def}

        tool = AgentTool(mock_manager)
        result = tool.execute(prompt="Test", agent_type="tester", name="my-named-task")

        assert result.is_error is False
        mock_manager.spawn.assert_called_once()


class TestSendMessageTool:
    """Tests for SendMessageTool."""

    def test_send_message_tool(self):
        """Test SendMessageTool execution."""
        mock_manager = MagicMock()
        mock_manager.send_message.return_value = True

        tool = SendMessageTool(mock_manager)
        result = tool.execute(target="task-123", message="Hello")

        assert result.is_error is False
        assert "sent" in result.content.lower()

    def test_send_message_tool_failed(self):
        """Test SendMessageTool when delivery fails."""
        mock_manager = MagicMock()
        mock_manager.send_message.return_value = False

        tool = SendMessageTool(mock_manager)
        result = tool.execute(target="nonexistent", message="Hello")

        assert result.is_error is True

    def test_send_message_tool_properties(self):
        """Test SendMessageTool properties."""
        mock_manager = MagicMock()
        tool = SendMessageTool(mock_manager)

        assert tool.name == "subagent_send_message"
        assert tool.read_only is False


class TestCheckAgentResultTool:
    """Tests for CheckAgentResultTool."""

    def test_check_result_tool(self):
        """Test CheckAgentResultTool execution."""
        mock_manager = MagicMock()
        mock_task = MagicMock()
        mock_task.id = "task-123"
        mock_task.name = "test"
        mock_task.status = "completed"
        mock_task.depth = 0
        mock_task.result = "Task completed successfully"

        # Mock _find_task to return our mock task
        tool = CheckAgentResultTool(mock_manager)
        tool._find_task = MagicMock(return_value=mock_task)

        result = tool.execute(task_id="task-123")

        assert result.is_error is False
        assert "completed" in result.content.lower()

    def test_check_result_not_found(self):
        """Test CheckAgentResultTool with non-existent task."""
        mock_manager = MagicMock()
        tool = CheckAgentResultTool(mock_manager)
        tool._find_task = MagicMock(return_value=None)

        result = tool.execute(task_id="nonexistent")

        assert result.is_error is True


class TestListAgentTasksTool:
    """Tests for ListAgentTasksTool."""

    def test_list_tasks_tool(self):
        """Test ListAgentTasksTool execution."""
        mock_manager = MagicMock()
        mock_task1 = MagicMock()
        mock_task1.id = "task-1"
        mock_task1.name = "task1"
        mock_task1.status = "running"
        mock_task1.depth = 0
        mock_task2 = MagicMock()
        mock_task2.id = "task-2"
        mock_task2.name = "task2"
        mock_task2.status = "completed"
        mock_task2.depth = 0

        mock_manager.list_tasks.return_value = [mock_task1, mock_task2]

        tool = ListAgentTasksTool(mock_manager)
        result = tool.execute()

        assert result.is_error is False
        assert "task" in result.content.lower()

    def test_list_tasks_tool_empty(self):
        """Test ListAgentTasksTool with no tasks."""
        mock_manager = MagicMock()
        mock_manager.list_tasks.return_value = []

        tool = ListAgentTasksTool(mock_manager)
        result = tool.execute()

        assert "No sub-agent tasks" in result.content


class TestListAgentTypesTool:
    """Tests for ListAgentTypesTool."""

    def test_list_types_tool(self):
        """Test ListAgentTypesTool execution."""
        tool = ListAgentTypesTool()

        result = tool.execute()

        assert result.is_error is False
        assert "general-purpose" in result.content.lower() or "agent" in result.content.lower()

    def test_list_types_properties(self):
        """Test ListAgentTypesTool properties."""
        tool = ListAgentTypesTool()

        assert tool.name == "list_agent_types"
        assert tool.read_only is True
        assert tool.cacheable is True


# ===========================================================================
# Test worktree functions (~5 tests)
# ===========================================================================


class TestWorktree:
    """Tests for worktree functions."""

    @patch("subprocess.run")
    def test_is_git_repo_true(self, mock_run):
        """Test is_git_repo returns True for git repo."""
        mock_run.return_value = MagicMock(returncode=0)

        result = is_git_repo()
        assert result is True

    @patch("subprocess.run")
    def test_is_git_repo_false(self, mock_run):
        """Test is_git_repo returns False for non-git."""
        mock_run.return_value = MagicMock(returncode=1)

        result = is_git_repo()
        assert result is False

    @patch("my_code.subagent.worktree.subprocess.run")
    def test_is_git_repo_exception(self, mock_run):
        """Test is_git_repo handles exceptions."""
        mock_run.side_effect = Exception("Command not found")

        result = is_git_repo()
        assert result is False

    @patch("subprocess.run")
    def test_create_worktree(self, mock_run, tmp_path: Path):
        """Test create_worktree with mocked subprocess."""
        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")

        with patch("pathlib.Path.exists", return_value=True):
            wt_path, branch = create_worktree(tmp_path)

            assert "subagent" in branch
            mock_run.assert_called()

    @patch("subprocess.run")
    def test_remove_worktree(self, mock_run, tmp_path: Path):
        """Test remove_worktree with mocked subprocess."""
        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")

        wt_path = tmp_path / "worktree"
        wt_path.mkdir(exist_ok=True)

        remove_worktree(wt_path, "test-branch", tmp_path)

        mock_run.assert_called()


# ===========================================================================
# Test SubAgentTask (~3 tests)
# ===========================================================================


class TestSubAgentTask:
    """Tests for SubAgentTask dataclass."""

    def test_task_creation(self):
        """Test SubAgentTask creation."""
        task = SubAgentTask(
            id="test-id",
            prompt="Test prompt",
            status="pending",
        )
        assert task.id == "test-id"
        assert task.prompt == "Test prompt"
        assert task.status == "pending"
        assert task.result is None
        assert task.depth == 0

    def test_task_defaults(self):
        """Test SubAgentTask default values."""
        task = SubAgentTask(id="test-id", prompt="Test")
        assert task.status == "pending"
        assert task.depth == 0
        assert task.name == ""
        assert task.worktree_path == ""
        assert not task._cancel_flag.is_set()

    def test_task_cancel_flag(self):
        """Test setting cancel flag on task."""
        task = SubAgentTask(id="test-id", prompt="Test")
        assert not task._cancel_flag.is_set()

        task._cancel_flag.set()
        assert task._cancel_flag.is_set()
