"""Tests for permission system (~20 tests).

Covers:
- PermissionMode enum (auto, accept-all, manual, plan)
- PermissionDecision enum (ALLOW, DENY, PROMPT)
- PermissionRequest (approve/deny)
- PermissionChecker in different modes:
  - auto: read-only allowed, bash safe commands, write/edit prompts
  - accept-all: everything allowed
  - manual: everything prompts
  - plan: only read + write to plan file
- PermissionRequest approve/deny
- Checker with tool registry integration
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from my_code.permissions import (
    PermissionMode,
    PermissionDecision,
    PermissionRequest,
    PermissionChecker,
)


# ===========================================================================
# Test PermissionMode enum (~2 tests)
# ===========================================================================


class TestPermissionMode:
    """Tests for PermissionMode enum."""

    def test_mode_values(self):
        """Test PermissionMode enum values."""
        assert PermissionMode.AUTO == "auto"
        assert PermissionMode.ACCEPT_ALL == "accept-all"
        assert PermissionMode.MANUAL == "manual"
        assert PermissionMode.PLAN == "plan"

    def test_mode_from_string(self):
        """Test creating mode from string."""
        mode = PermissionMode("auto")
        assert mode == PermissionMode.AUTO


# ===========================================================================
# Test PermissionDecision enum (~2 tests)
# ===========================================================================


class TestPermissionDecision:
    """Tests for PermissionDecision enum."""

    def test_decision_values(self):
        """Test PermissionDecision enum values."""
        assert PermissionDecision.ALLOW == "allow"
        assert PermissionDecision.DENY == "deny"
        assert PermissionDecision.PROMPT == "prompt"

    def test_decision_comparison(self):
        """Test comparing decisions."""
        assert PermissionDecision.ALLOW != PermissionDecision.DENY
        assert PermissionDecision.PROMPT != PermissionDecision.ALLOW


# ===========================================================================
# Test PermissionRequest (~3 tests)
# ===========================================================================


class TestPermissionRequest:
    """Tests for PermissionRequest class."""

    def test_request_creation(self):
        """Test creating a PermissionRequest."""
        req = PermissionRequest("bash", "Run ls command")
        assert req.tool_name == "bash"
        assert req.description == "Run ls command"
        assert req.granted is None

    def test_request_approve(self):
        """Test approving a request."""
        req = PermissionRequest("bash", "Test")
        req.approve()
        assert req.granted is True

    def test_request_deny(self):
        """Test denying a request."""
        req = PermissionRequest("bash", "Test")
        req.deny()
        assert req.granted is False


# ===========================================================================
# Test PermissionChecker AUTO mode (~5 tests)
# ===========================================================================


class TestPermissionCheckerAuto:
    """Tests for PermissionChecker in AUTO mode."""

    def test_auto_read_only_allowed(self):
        """Test that read-only tools are allowed in auto mode."""
        checker = PermissionChecker(mode=PermissionMode.AUTO)

        decision = checker.check("read", tool_read_only=True)
        assert decision == PermissionDecision.ALLOW

    def test_auto_read_tool_allowed(self):
        """Test that read tool is allowed."""
        checker = PermissionChecker(mode=PermissionMode.AUTO)

        decision = checker.check("read", tool_read_only=True)
        assert decision == PermissionDecision.ALLOW

    def test_auto_grep_allowed(self):
        """Test that grep tool is allowed (read-only)."""
        checker = PermissionChecker(mode=PermissionMode.AUTO)

        decision = checker.check("grep", tool_read_only=True)
        assert decision == PermissionDecision.ALLOW

    def test_auto_write_prompts(self):
        """Test that write tool prompts in auto mode."""
        checker = PermissionChecker(mode=PermissionMode.AUTO)

        decision = checker.check("write", tool_read_only=False)
        assert decision == PermissionDecision.PROMPT

    def test_auto_edit_prompts(self):
        """Test that edit tool prompts in auto mode."""
        checker = PermissionChecker(mode=PermissionMode.AUTO)

        decision = checker.check("edit", tool_read_only=False)
        assert decision == PermissionDecision.PROMPT


# ===========================================================================
# Test PermissionChecker bash in AUTO mode (~3 tests)
# ===========================================================================


class TestPermissionCheckerBashAuto:
    """Tests for bash command checking in AUTO mode."""

    def test_auto_bash_safe_command(self):
        """Test that safe bash commands are allowed."""
        checker = PermissionChecker(mode=PermissionMode.AUTO)

        decision = checker.check("bash", tool_read_only=False, tool_params={"command": "ls -la"})
        assert decision == PermissionDecision.ALLOW

    def test_auto_bash_dangerous_command(self):
        """Test that dangerous bash commands are denied (validation phase)."""
        checker = PermissionChecker(mode=PermissionMode.AUTO)

        decision = checker.check("bash", tool_read_only=False, tool_params={"command": "sudo rm -rf /"})
        assert decision == PermissionDecision.DENY

    def test_auto_bash_echo_allowed(self):
        """Test that echo command is allowed."""
        checker = PermissionChecker(mode=PermissionMode.AUTO)

        decision = checker.check("bash", tool_read_only=False, tool_params={"command": "echo hello"})
        assert decision == PermissionDecision.ALLOW


# ===========================================================================
# Test PermissionChecker ACCEPT_ALL mode (~2 tests)
# ===========================================================================


class TestPermissionCheckerAcceptAll:
    """Tests for PermissionChecker in ACCEPT_ALL mode."""

    def test_accept_all_allows_everything(self):
        """Test that accept-all mode allows all tools."""
        checker = PermissionChecker(mode=PermissionMode.ACCEPT_ALL)

        assert checker.check("read") == PermissionDecision.ALLOW
        assert checker.check("write") == PermissionDecision.ALLOW
        assert checker.check("bash", tool_params={"command": "rm -rf /"}) == PermissionDecision.ALLOW

    def test_accept_all_bash_any_command(self):
        """Test that any bash command is allowed."""
        checker = PermissionChecker(mode=PermissionMode.ACCEPT_ALL)

        decision = checker.check("bash", tool_params={"command": "sudo su"})
        assert decision == PermissionDecision.ALLOW


# ===========================================================================
# Test PermissionChecker MANUAL mode (~2 tests)
# ===========================================================================


class TestPermissionCheckerManual:
    """Tests for PermissionChecker in MANUAL mode."""

    def test_manual_prompts_all(self):
        """Test that manual mode prompts for all tools."""
        checker = PermissionChecker(mode=PermissionMode.MANUAL)

        assert checker.check("read") == PermissionDecision.PROMPT
        assert checker.check("write") == PermissionDecision.PROMPT
        assert checker.check("bash", tool_params={"command": "ls"}) == PermissionDecision.PROMPT

    def test_manual_with_callback(self):
        """Test manual mode with callback."""
        checker = PermissionChecker(mode=PermissionMode.MANUAL)

        callback_called = False

        def callback(req):
            nonlocal callback_called
            callback_called = True
            req.approve()

        checker.set_prompt_callback(callback)

        result = checker.ask_user("test", "Test tool")
        assert result is True
        assert callback_called is True


# ===========================================================================
# Test PermissionChecker PLAN mode (~3 tests)
# ===========================================================================


class TestPermissionCheckerPlan:
    """Tests for PermissionChecker in PLAN mode."""

    def test_plan_allows_read_tools(self):
        """Test that plan mode allows read-only tools."""
        checker = PermissionChecker(mode=PermissionMode.PLAN)

        assert checker.check("read") == PermissionDecision.ALLOW
        assert checker.check("grep") == PermissionDecision.ALLOW
        assert checker.check("glob") == PermissionDecision.ALLOW

    def test_plan_denies_write_without_plan_file(self):
        """Test that plan mode denies write without plan file."""
        checker = PermissionChecker(mode=PermissionMode.PLAN)

        decision = checker.check("write", tool_read_only=False, tool_params={"file_path": "/some/file.py"})
        assert decision == PermissionDecision.DENY

    def test_plan_allows_write_to_plan_file(self):
        """Test that plan mode allows write to plan file."""
        checker = PermissionChecker(mode=PermissionMode.PLAN)
        plan_file = "/project/plan.md"

        decision = checker.check(
            "write",
            tool_read_only=False,
            tool_params={"file_path": plan_file},
            plan_file=plan_file,
        )
        assert decision == PermissionDecision.ALLOW


# ===========================================================================
# Test ask_user (~2 tests)
# ===========================================================================


class TestAskUser:
    """Tests for PermissionChecker.ask_user()."""

    def test_ask_user_approve(self):
        """Test user approving a request."""
        checker = PermissionChecker(mode=PermissionMode.MANUAL)

        def callback(req):
            req.approve()

        checker.set_prompt_callback(callback)

        result = checker.ask_user("bash", "Run command")
        assert result is True

    def test_ask_user_deny(self):
        """Test user denying a request."""
        checker = PermissionChecker(mode=PermissionMode.MANUAL)

        def callback(req):
            req.deny()

        checker.set_prompt_callback(callback)

        result = checker.ask_user("bash", "Run command")
        assert result is False

    def test_ask_user_no_callback_denies(self):
        """Test that no callback defaults to deny."""
        checker = PermissionChecker(mode=PermissionMode.MANUAL)

        result = checker.ask_user("bash", "Run command")
        assert result is False


# ===========================================================================
# Test safe bash checking (~2 tests)
# ===========================================================================


class TestSafeBashCheck:
    """Tests for _check_safe_bash method."""

    def test_safe_commands(self):
        """Test that safe commands are allowed."""
        checker = PermissionChecker(mode=PermissionMode.AUTO)

        safe_commands = [
            "ls",
            "cat file.txt",
            "pwd",
            "git status",
            "python --version",
        ]

        for cmd in safe_commands:
            decision = checker._check_safe_bash(cmd)
            assert decision == PermissionDecision.ALLOW, f"Command should be safe: {cmd}"

    def test_dangerous_commands(self):
        """Test that dangerous commands prompt."""
        checker = PermissionChecker(mode=PermissionMode.AUTO)

        dangerous_commands = [
            "sudo rm -rf /",
            "chmod 777 file",
            "bash -c 'rm -rf /'",
            "eval $(cat /etc/passwd)",
        ]

        for cmd in dangerous_commands:
            decision = checker._check_safe_bash(cmd)
            assert decision == PermissionDecision.PROMPT, f"Command should prompt: {cmd}"
