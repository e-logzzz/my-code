"""Tests for skill package (~40 tests).

Covers:
- SkillDef dataclass (fields, defaults)
- parse_skill_file (valid .md, invalid, no frontmatter)
- load_skills (builtin, user, project with mocked filesystem)
- find_skill (by name, by trigger)
- substitute_arguments ($ARGUMENTS, $1, $2, named)
- SkillExecutor inline/fork (with mocks)
- SkillTool, SkillListTool
- Builtin skills (commit, review)
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, Mock, patch

import pytest

from my_code.skill.loader import (
    SkillDef,
    _parse_frontmatter,
    _parse_skill_file,
    load_skills,
    find_skill,
    substitute_arguments,
    _parse_list_field,
)
from my_code.skill.executor import SkillExecutor
from my_code.skill.tools import SkillTool, SkillListTool
from my_code.skill.builtin import get_builtin_skills, BUILTIN_SKILLS


# ===========================================================================
# Test SkillDef dataclass (~5 tests)
# ===========================================================================


class TestSkillDef:
    """Tests for SkillDef dataclass."""

    def test_default_fields(self):
        """Test SkillDef default values."""
        skill = SkillDef(name="test", description="Test skill")
        assert skill.name == "test"
        assert skill.description == "Test skill"
        assert skill.prompt == ""
        assert skill.triggers == []
        assert skill.tools == []
        assert skill.arguments == []
        assert skill.model == ""
        assert skill.user_invocable is True
        assert skill.context == "inline"
        assert skill.source == "builtin"
        assert skill.file_path == ""

    def test_custom_fields(self):
        """Test SkillDef with custom values."""
        skill = SkillDef(
            name="custom",
            description="Custom skill",
            prompt="Do something",
            triggers=["trigger1", "trigger2"],
            tools=["bash", "read"],
            when_to_use="When needed",
            argument_hint="<arg>",
            arguments=["arg1", "arg2"],
            model="llama3",
            user_invocable=False,
            context="fork",
            source="user",
            file_path="/path/to/skill.md",
        )
        assert skill.triggers == ["trigger1", "trigger2"]
        assert skill.context == "fork"
        assert skill.source == "user"

    def test_post_init(self):
        """Test __post_init__ sets defaults for None fields."""
        skill = SkillDef(name="test", description="Test")
        # triggers, tools, arguments should be initialized as empty lists
        assert isinstance(skill.triggers, list)
        assert isinstance(skill.tools, list)
        assert isinstance(skill.arguments, list)

    def test_matches_name_exact(self):
        """Test matches() with exact name (case-insensitive)."""
        skill = SkillDef(name="commit", description="Commit skill")
        assert skill.matches("commit") is True
        assert skill.matches("Commit") is True  # Case-insensitive!
        assert skill.matches("other") is False

    def test_matches_trigger(self):
        """Test matches() with trigger."""
        skill = SkillDef(
            name="commit",
            description="Commit",
            triggers=["git commit", "make commit"],
        )
        assert skill.matches("git commit") is True
        assert skill.matches("make commit") is True
        assert skill.matches("other") is False


# ===========================================================================
# Test parse_frontmatter (~5 tests)
# ===========================================================================


class TestParseFrontmatter:
    """Tests for _parse_frontmatter function."""

    def test_valid_frontmatter(self):
        """Test parsing valid frontmatter."""
        text = "---\nname: test\ndescription: Test\n---\nBody content"
        fm, body = _parse_frontmatter(text)
        assert fm.get("name") == "test"
        assert fm.get("description") == "Test"
        assert body == "Body content"

    def test_no_frontmatter(self):
        """Test text without frontmatter."""
        text = "Just body content"
        fm, body = _parse_frontmatter(text)
        assert fm == {}
        assert body == "Just body content"

    def test_empty_frontmatter(self):
        """Test empty frontmatter block."""
        text = "---\n---\nBody"
        fm, body = _parse_frontmatter(text)
        assert fm == {}
        assert body == "Body"

    def test_frontmatter_with_list(self):
        """Test frontmatter with list values."""
        text = "---\ntriggers: [trigger1, trigger2]\n---\nBody"
        fm, body = _parse_frontmatter(text)
        assert "triggers" in fm

    def test_fallback_parser(self):
        """Test fallback parser for invalid YAML."""
        text = "---\nname: test\ninvalid: [unclosed\n---\nBody"
        fm, body = _parse_frontmatter(text)
        # Should still parse what it can
        assert isinstance(fm, dict)


# ===========================================================================
# Test parse_skill_file (~5 tests)
# ===========================================================================


class TestParseSkillFile:
    """Tests for _parse_skill_file function."""

    def test_valid_skill_file(self, tmp_path: Path):
        """Test parsing a valid skill .md file."""
        skill_file = tmp_path / "test-skill.md"
        skill_file.write_text(
            "---\n"
            "name: test-skill\n"
            "description: A test skill\n"
            "triggers: [test, testing]\n"
            "tools: [bash, read]\n"
            "---\n"
            "This is the prompt."
        )
        skill = _parse_skill_file(skill_file, source="user")
        assert skill is not None
        assert skill.name == "test-skill"
        assert skill.description == "A test skill"
        assert skill.prompt == "This is the prompt."
        assert skill.source == "user"

    def test_no_frontmatter(self, tmp_path: Path):
        """Test file without frontmatter."""
        skill_file = tmp_path / "no-frontmatter.md"
        skill_file.write_text("Just body content")
        skill = _parse_skill_file(skill_file)
        assert skill is None

    def test_no_name_in_frontmatter(self, tmp_path: Path):
        """Test file without name in frontmatter."""
        skill_file = tmp_path / "no-name.md"
        skill_file.write_text("---\ndescription: No name\n---\nBody")
        skill = _parse_skill_file(skill_file)
        assert skill is None

    def test_nonexistent_file(self):
        """Test parsing non-existent file."""
        skill = _parse_skill_file(Path("/nonexistent/file.md"))
        assert skill is None

    def test_skill_file_with_tools_list(self, tmp_path: Path):
        """Test parsing skill with tools as list."""
        skill_file = tmp_path / "tools-test.md"
        skill_file.write_text(
            "---\n"
            "name: tools-test\n"
            "description: Test\n"
            "tools: read, write, bash\n"
            "---\n"
            "Prompt"
        )
        skill = _parse_skill_file(skill_file)
        assert skill is not None
        assert "read" in skill.tools
        assert "bash" in skill.tools


# ===========================================================================
# Test load_skills (~5 tests)
# ===========================================================================


class TestLoadSkills:
    """Tests for load_skills function."""

    def test_load_builtin_skills(self):
        """Test that builtin skills are loaded."""
        skills = load_skills()
        skill_names = [s.name for s in skills]
        assert "commit" in skill_names
        assert "review" in skill_names

    @patch("my_code.skill.loader._get_skill_paths")
    def test_load_user_skills(self, mock_paths, tmp_path: Path):
        """Test loading user skills from directory."""
        user_dir = tmp_path / "user_skills"
        user_dir.mkdir()
        # Create a user skill file
        skill_file = user_dir / "user-skill.md"
        skill_file.write_text(
            "---\nname: user-skill\ndescription: User skill\n---\nPrompt"
        )
        mock_paths.return_value = [user_dir, tmp_path / "project_skills"]

        skills = load_skills()
        skill_names = [s.name for s in skills]
        assert "user-skill" in skill_names

    @patch("my_code.skill.loader._get_skill_paths")
    def test_project_overrides_user(self, mock_paths, tmp_path: Path):
        """Test that project skills override user skills."""
        user_dir = tmp_path / "user_skills"
        user_dir.mkdir()
        project_dir = tmp_path / "project_skills"
        project_dir.mkdir()

        # Create user skill
        (user_dir / "override-test.md").write_text(
            "---\nname: override-test\ndescription: User version\n---\nUser prompt"
        )
        # Create project skill with same name
        (project_dir / "override-test.md").write_text(
            "---\nname: override-test\ndescription: Project version\n---\nProject prompt"
        )

        mock_paths.return_value = [user_dir, project_dir]

        skills = load_skills()
        skill = next(s for s in skills if s.name == "override-test")
        assert skill.source == "project"
        assert skill.description == "Project version"

    def test_builtin_count(self):
        """Test that builtin skills are loaded correctly."""
        builtins = get_builtin_skills()
        assert len(builtins) == 2  # commit and review
        names = [s.name for s in builtins]
        assert "commit" in names
        assert "review" in names

    @patch("my_code.skill.loader._get_skill_paths")
    def test_load_from_both_dirs(self, mock_paths, tmp_path: Path):
        """Test loading from user and project directories."""
        user_dir = tmp_path / "user"
        user_dir.mkdir()
        project_dir = tmp_path / "project"
        project_dir.mkdir()

        (user_dir / "skill1.md").write_text(
            "---\nname: skill1\ndescription: S1\n---\nP1"
        )
        (project_dir / "skill2.md").write_text(
            "---\nname: skill2\ndescription: S2\n---\nP2"
        )

        mock_paths.return_value = [user_dir, project_dir]

        skills = load_skills()
        names = [s.name for s in skills]
        assert "skill1" in names
        assert "skill2" in names


# ===========================================================================
# Test find_skill (~3 tests)
# ===========================================================================


class TestFindSkill:
    """Tests for find_skill function."""

    def test_find_by_name(self):
        """Test finding skill by exact name."""
        skill = find_skill("commit")
        assert skill is not None
        assert skill.name == "commit"

    def test_find_by_trigger(self):
        """Test finding skill by trigger."""
        skill = find_skill("git commit")
        assert skill is not None
        assert skill.name == "commit"

    def test_not_found(self):
        """Test finding non-existent skill."""
        skill = find_skill("nonexistent-skill-xyz")
        assert skill is None


# ===========================================================================
# Test substitute_arguments (~6 tests)
# ===========================================================================


class TestSubstituteArguments:
    """Tests for substitute_arguments function."""

    def test_substitute_arguments_basic(self):
        """Test basic $ARGUMENTS substitution."""
        prompt = "Run command: $ARGUMENTS"
        result = substitute_arguments(prompt, "ls -la", [])
        assert result == "Run command: ls -la"

    def test_substitute_positional_args(self):
        """Test $1, $2 substitution."""
        prompt = "File: $1, Mode: $2"
        result = substitute_arguments(prompt, "file.txt write", [])
        assert "file.txt" in result
        assert "write" in result

    def test_substitute_named_args(self):
        """Test named argument substitution."""
        prompt = "Hello $name, age $age"
        result = substitute_arguments(
            prompt, "John 30", ["name", "age"]
        )
        assert "John" in result
        assert "30" in result

    def test_no_substitution_needed(self):
        """Test prompt without placeholders."""
        prompt = "Just a prompt"
        result = substitute_arguments(prompt, "args", [])
        assert result == "Just a prompt"

    def test_empty_args(self):
        """Test with empty arguments string."""
        prompt = "Command: $ARGUMENTS"
        result = substitute_arguments(prompt, "", [])
        assert result == "Command: "

    def test_multiple_placeholders(self):
        """Test multiple $ARGUMENTS."""
        prompt = "$ARGUMENTS and also $ARGUMENTS"
        result = substitute_arguments(prompt, "test", [])
        assert result == "test and also test"


# ===========================================================================
# Test SkillExecutor (~5 tests)
# ===========================================================================


class TestSkillExecutor:
    """Tests for SkillExecutor class."""

    @patch("my_code.skill.executor.AgentLoop")
    def test_execute_inline(self, mock_agent_loop_class):
        """Test inline execution of skill."""
        mock_provider = MagicMock()
        mock_registry = MagicMock()
        mock_ui = MagicMock()

        executor = SkillExecutor(
            provider=mock_provider,
            tool_registry=mock_registry,
            ui=mock_ui,
        )

        skill = SkillDef(
            name="test-skill",
            description="Test",
            prompt="Do something with $ARGUMENTS",
        )

        mock_response = MagicMock()
        mock_response.content = "Done"
        mock_agent_loop_instance = MagicMock()
        mock_agent_loop_instance.run.return_value = mock_response
        mock_agent_loop_class.return_value = mock_agent_loop_instance

        result = executor.execute_inline(skill, "test args", [])

        assert result == "Done"
        mock_agent_loop_instance.run.assert_called_once()

    @patch("my_code.skill.executor.AgentLoop")
    def test_execute_fork(self, mock_agent_loop_class):
        """Test fork execution of skill."""
        mock_provider = MagicMock()
        mock_registry = MagicMock()
        mock_ui = MagicMock()

        executor = SkillExecutor(
            provider=mock_provider,
            tool_registry=mock_registry,
            ui=mock_ui,
        )

        skill = SkillDef(
            name="fork-skill",
            description="Test",
            prompt="Fork task",
            context="fork",
        )

        mock_response = MagicMock()
        mock_response.content = "Fork done"
        mock_agent_loop_instance = MagicMock()
        mock_agent_loop_instance.run.return_value = mock_response
        mock_agent_loop_class.return_value = mock_agent_loop_instance

        result = executor.execute_fork(skill, "fork args")

        assert result == "Fork done"
        mock_agent_loop_instance.run.assert_called_once()

    def test_execute_inline_no_args(self):
        """Test inline execution without arguments."""
        mock_provider = MagicMock()
        mock_registry = MagicMock()
        mock_ui = MagicMock()

        executor = SkillExecutor(
            provider=mock_provider,
            tool_registry=mock_registry,
            ui=mock_ui,
        )

        skill = SkillDef(
            name="no-args",
            description="Test",
            prompt="No args needed",
        )

        with patch("my_code.skill.executor.AgentLoop") as mock_loop_class:
            mock_response = MagicMock()
            mock_response.content = "OK"
            mock_loop_instance = MagicMock()
            mock_loop_instance.run.return_value = mock_response
            mock_loop_class.return_value = mock_loop_instance

            result = executor.execute_inline(skill, "", [])
            assert result == "OK"

    @patch("my_code.skill.executor.AgentLoop")
    def test_execute_fork_creates_new_messages(self, mock_agent_loop_class):
        """Test that fork creates new message list."""
        mock_provider = MagicMock()
        mock_registry = MagicMock()
        mock_ui = MagicMock()

        executor = SkillExecutor(
            provider=mock_provider,
            tool_registry=mock_registry,
            ui=mock_ui,
        )

        skill = SkillDef(
            name="fork-test",
            description="Test",
            prompt="Do fork task",
            tools=["read", "write"],
        )

        mock_response = MagicMock()
        mock_response.content = "Result"
        mock_agent_loop_instance = MagicMock()
        mock_agent_loop_instance.run.return_value = mock_response
        mock_agent_loop_class.return_value = mock_agent_loop_instance

        executor.execute_fork(skill, "args")

        # Check that run was called with a list of messages
        call_args = mock_agent_loop_instance.run.call_args
        messages = call_args[0][0]
        assert isinstance(messages, list)
        assert len(messages) >= 1

    @patch("my_code.skill.executor.AgentLoop")
    def test_execute_inline_substitutes_args(self, mock_agent_loop_class):
        """Test that inline execution substitutes arguments."""
        mock_provider = MagicMock()
        mock_registry = MagicMock()
        mock_ui = MagicMock()

        executor = SkillExecutor(
            provider=mock_provider,
            tool_registry=mock_registry,
            ui=mock_ui,
        )

        skill = SkillDef(
            name="sub-args",
            description="Test",
            prompt="Process: $ARGUMENTS",
        )

        mock_response = MagicMock()
        mock_response.content = "Done"
        mock_agent_loop_instance = MagicMock()
        mock_agent_loop_instance.run.return_value = mock_response
        mock_agent_loop_class.return_value = mock_agent_loop_instance

        executor.execute_inline(skill, "my args", [])

        # Check that the prompt was substituted in messages
        call_args = mock_agent_loop_instance.run.call_args
        messages = call_args[0][0]
        # Find the user message with skill prompt
        for msg in messages:
            if hasattr(msg, 'content') and 'my args' in str(msg.content):
                assert True
                return
        # If we get here, the assertion should fail
        assert False, "Arguments were not substituted"


# ===========================================================================
# Test Skill Tools (~5 tests)
# ===========================================================================


class TestSkillTool:
    """Tests for SkillTool."""

    def test_skill_tool_execute(self):
        """Test SkillTool execution."""
        mock_executor = MagicMock()
        mock_executor.execute_inline.return_value = "Skill executed"

        tool = SkillTool(mock_executor)
        result = tool.execute(skill_name="commit", args="fix bug")

        assert result.is_error is False
        assert "commit" in result.content.lower()

    def test_skill_tool_not_found(self):
        """Test SkillTool with non-existent skill."""
        mock_executor = MagicMock()

        tool = SkillTool(mock_executor)
        result = tool.execute(skill_name="nonexistent-skill-xyz")

        assert result.is_error is True
        assert "не найден" in result.content.lower() or "not found" in result.content.lower()

    def test_skill_tool_properties(self):
        """Test SkillTool properties."""
        mock_executor = MagicMock()
        tool = SkillTool(mock_executor)

        assert tool.name == "skill"
        assert tool.read_only is False
        assert "skill" in tool.description.lower()

    def test_skill_tool_execute_no_args(self):
        """Test SkillTool execution without args."""
        mock_executor = MagicMock()
        mock_executor.execute_inline.return_value = "Done"

        tool = SkillTool(mock_executor)
        result = tool.execute(skill_name="commit")

        assert result.is_error is False

    @patch("my_code.skill.tools.find_skill")
    def test_skill_tool_lists_available(self, mock_find):
        """Test that error message lists available skills."""
        mock_executor = MagicMock()
        mock_find.return_value = None

        tool = SkillTool(mock_executor)
        result = tool.execute(skill_name="bad-skill")

        assert result.is_error is True
        assert "доступные" in result.content.lower() or "available" in result.content.lower()


class TestSkillListTool:
    """Tests for SkillListTool."""

    def test_skill_list_tool(self):
        """Test SkillListTool execution."""
        skills = [
            SkillDef(name="skill1", description="First skill"),
            SkillDef(name="skill2", description="Second skill"),
        ]
        tool = SkillListTool(skills)
        result = tool.execute()

        assert result.is_error is False
        assert "skill1" in result.content
        assert "skill2" in result.content

    def test_skill_list_empty(self):
        """Test SkillListTool with no skills."""
        tool = SkillListTool([])
        result = tool.execute()

        assert "Нет доступных" in result.content or "No" in result.content or "no" in result.content

    def test_skill_list_properties(self):
        """Test SkillListTool properties."""
        tool = SkillListTool([])
        assert tool.name == "skill_list"
        assert tool.read_only is True


# ===========================================================================
# Test Builtin Skills (~3 tests)
# ===========================================================================


class TestBuiltinSkills:
    """Tests for builtin skills (commit, review)."""

    def test_commit_skill_exists(self):
        """Test that commit skill is in builtins."""
        skills = get_builtin_skills()
        commit_skill = next((s for s in skills if s.name == "commit"), None)
        assert commit_skill is not None
        assert "git" in commit_skill.prompt.lower()
        assert len(commit_skill.triggers) > 0

    def test_review_skill_exists(self):
        """Test that review skill is in builtins."""
        skills = get_builtin_skills()
        review_skill = next((s for s in skills if s.name == "review"), None)
        assert review_skill is not None
        assert "review" in review_skill.prompt.lower()
        assert review_skill.context == "inline"

    def test_builtin_skills_have_triggers(self):
        """Test that builtin skills have triggers."""
        for skill in BUILTIN_SKILLS:
            assert len(skill.triggers) > 0, f"Skill {skill.name} has no triggers"
            assert skill.source == "builtin"


# ===========================================================================
# Test _parse_list_field (~3 tests)
# ===========================================================================


class TestParseListField:
    """Tests for _parse_list_field function."""

    def test_parse_json_list(self):
        """Test parsing JSON-like list."""
        result = _parse_list_field('["a", "b", "c"]')
        assert result == ["a", "b", "c"]

    def test_parse_comma_separated(self):
        """Test parsing comma-separated string."""
        result = _parse_list_field("a, b, c")
        assert result == ["a", "b", "c"]

    def test_parse_empty(self):
        """Test parsing empty string."""
        result = _parse_list_field("")
        assert result == []
