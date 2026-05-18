"""Tests for loop_guard (~15 tests).

Covers:
- LoopGuard: repeated tool call detection (3 repeats → warning)
- LoopGuard: consecutive errors detection (5 errors → warning)
- LoopGuard: different tools don't count as repeats
- LoopGuard: success resets counters
- NudgeStrategy: various nudge conditions
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from my_code.agent.loop import LoopGuard, NudgeStrategy
from my_code.tools.base import ToolResult


# ===========================================================================
# Test LoopGuard repeated tool call detection (~4 tests)
# ===========================================================================


class TestLoopGuardRepeatedCalls:
    """Tests for repeated tool call detection."""

    def test_no_warning_first_call(self):
        """First call should not trigger warning."""
        guard = LoopGuard(max_repeat=3)
        warning = guard.record_call("bash", {"command": "ls"})
        assert warning is None

    def test_no_warning_second_call(self):
        """Second identical call should not trigger warning."""
        guard = LoopGuard(max_repeat=3)
        guard.record_call("bash", {"command": "ls"})
        warning = guard.record_call("bash", {"command": "ls"})
        assert warning is None

    def test_warning_on_third_repeat(self):
        """Fourth identical call should trigger warning (max_repeat=3)."""
        guard = LoopGuard(max_repeat=3)
        guard.record_call("bash", {"command": "ls"})
        guard.record_call("bash", {"command": "ls"})
        guard.record_call("bash", {"command": "ls"})
        warning = guard.record_call("bash", {"command": "ls"})
        assert warning is not None
        assert "bash" in warning
        assert "3" in warning or "4" in warning

    def test_different_args_no_warning(self):
        """Calls with different arguments should not trigger warning."""
        guard = LoopGuard(max_repeat=3)
        guard.record_call("bash", {"command": "ls"})
        guard.record_call("bash", {"command": "pwd"})
        guard.record_call("bash", {"command": "ls"})
        # Not 3 in a row with same args
        warning = guard.record_call("bash", {"command": "pwd"})
        assert warning is None


# ===========================================================================
# Test LoopGuard consecutive errors (~4 tests)
# ===========================================================================


class TestLoopGuardConsecutiveErrors:
    """Tests for consecutive error detection."""

    def test_no_warning_few_errors(self):
        """Less than max_consecutive_errors should not warn."""
        guard = LoopGuard(max_consecutive_errors=5)
        error_result = ToolResult(tool_call_id="test", content="Error", is_error=True)

        for _ in range(4):
            warning = guard.record_result(error_result)
            assert warning is None

    def test_warning_on_fifth_error(self):
        """Fifth consecutive error should trigger warning."""
        guard = LoopGuard(max_consecutive_errors=5)
        error_result = ToolResult(tool_call_id="test", content="Error", is_error=True)

        for i in range(5):
            warning = guard.record_result(error_result)

        assert warning is not None
        assert "5" in warning or "consecutive" in warning.lower()

    def test_success_resets_error_count(self):
        """A successful result should reset error count."""
        guard = LoopGuard(max_consecutive_errors=5)
        error_result = ToolResult(tool_call_id="test", content="Error", is_error=True)
        success_result = ToolResult(tool_call_id="test", content="Success", is_error=False)

        # 4 errors
        for _ in range(4):
            guard.record_result(error_result)

        # Success resets
        guard.record_result(success_result)

        # 4 more errors - should not trigger yet
        for _ in range(4):
            warning = guard.record_result(error_result)

        assert warning is None

    def test_different_error_tools(self):
        """Different tools with errors should still count as consecutive."""
        guard = LoopGuard(max_consecutive_errors=3)
        error1 = ToolResult(tool_call_id="t1", content="Err1", is_error=True)
        error2 = ToolResult(tool_call_id="t2", content="Err2", is_error=True)

        guard.record_result(error1)
        guard.record_result(error2)
        warning = guard.record_result(error1)

        assert warning is not None


# ===========================================================================
# Test LoopGuard different tools (~2 tests)
# ===========================================================================


class TestLoopGuardDifferentTools:
    """Tests that different tools don't count as repeats."""

    def test_different_tools_no_repeat_warning(self):
        """Different tools should not trigger repeat warning."""
        guard = LoopGuard(max_repeat=3)

        guard.record_call("bash", {"command": "ls"})
        guard.record_call("read", {"file_path": "test.txt"})
        guard.record_call("bash", {"command": "ls"})
        guard.record_call("read", {"file_path": "test.txt"})
        warning = guard.record_call("grep", {"pattern": "test"})

        assert warning is None

    def test_same_tool_different_args(self):
        """Same tool with different args should not trigger repeat."""
        guard = LoopGuard(max_repeat=3)

        guard.record_call("bash", {"command": "ls"})
        guard.record_call("bash", {"command": "pwd"})
        guard.record_call("bash", {"command": "echo hello"})
        warning = guard.record_call("bash", {"command": "ls"})

        assert warning is None


# ===========================================================================
# Test LoopGuard reset on success (~2 tests)
# ===========================================================================


class TestLoopGuardResetOnSuccess:
    """Tests that success resets counters."""

    def test_success_resets_repeat_count(self):
        """Successful tool call should reset repeat counter."""
        guard = LoopGuard(max_repeat=3)

        guard.record_call("bash", {"command": "ls"})
        guard.record_call("bash", {"command": "ls"})
        # Different call resets
        guard.record_call("bash", {"command": "pwd"})
        # Now same call again
        guard.record_call("bash", {"command": "ls"})
        guard.record_call("bash", {"command": "ls"})
        warning = guard.record_call("bash", {"command": "ls"})

        # Should not warn because the sequence was broken
        assert warning is None

    def test_mixed_success_error_reset(self):
        """Success resets error count but not repeat count."""
        guard = LoopGuard(max_repeat=3, max_consecutive_errors=4)

        # Build up repeats
        guard.record_call("bash", {"command": "ls"})
        guard.record_call("bash", {"command": "ls"})

        # Error
        error = ToolResult(tool_call_id="t", content="Err", is_error=True)
        guard.record_result(error)

        # Success resets error
        success = ToolResult(tool_call_id="t", content="OK", is_error=False)
        guard.record_result(success)

        # Error again - count should be 1, not 2
        guard.record_result(error)
        guard.record_result(error)
        warning = guard.record_result(error)

        assert warning is None  # Only 3rd consecutive after reset


# ===========================================================================
# Test NudgeStrategy (~3 tests)
# ===========================================================================


class TestNudgeStrategy:
    """Tests for NudgeStrategy.should_nudge()."""

    def test_empty_response_nudge(self):
        """Empty response should trigger nudge."""
        nudge = NudgeStrategy.should_nudge("", {})
        assert nudge is not None
        assert "empty" in nudge.lower() or "пустой" in nudge.lower()

    def test_vague_response_with_path_nudge(self):
        """Vague response when user gave specific path should nudge."""
        response = "How can I help you?"
        context = {"user_message": "Please read /home/user/file.py"}
        nudge = NudgeStrategy.should_nudge(response, context)
        assert nudge is not None
        assert "path" in nudge.lower() or "файл" in nudge.lower() or "путь" in nudge.lower()

    def test_no_nudge_for_good_response(self):
        """Good response should not trigger nudge."""
        response = "I'll read the file and analyze it."
        context = {"user_message": "Please read file.py", "last_tool_names": []}
        nudge = NudgeStrategy.should_nudge(response, context)
        assert nudge is None

    def test_nudge_after_write_without_read(self):
        """Nudge when model writes but doesn't read after."""
        response = "File written successfully."
        context = {"user_message": "Update file", "last_tool_names": ["write"]}
        nudge = NudgeStrategy.should_nudge(response, context)
        assert nudge is not None
        assert "read" in nudge.lower()


# ===========================================================================
# Test LoopGuard integration (~2 tests)
# ===========================================================================


class TestLoopGuardIntegration:
    """Integration tests for LoopGuard."""

    def test_reset_between_different_calls(self):
        """Repeat count should reset between different call signatures."""
        guard = LoopGuard(max_repeat=1)

        # Two calls with same sig
        guard.record_call("tool1", {"a": 1})
        warning = guard.record_call("tool1", {"a": 1})
        assert warning is not None  # 2nd repeat triggers (max_repeat=1)

    def test_multiple_warning_sequence(self):
        """Test that warnings can be generated multiple times."""
        guard = LoopGuard(max_repeat=1, max_consecutive_errors=2)

        # Trigger repeat warning
        guard.record_call("bash", {"cmd": "x"})
        warning1 = guard.record_call("bash", {"cmd": "x"})
        assert warning1 is not None

        # Reset with different call
        guard.record_call("bash", {"cmd": "y"})

        # Trigger again
        guard.record_call("bash", {"cmd": "x"})
        warning2 = guard.record_call("bash", {"cmd": "x"})
        assert warning2 is not None
