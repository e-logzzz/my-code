"""Tests for ChatSession git / history / auto-save handlers."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from my_code.chat import ChatSession
from my_code.config import Config
from my_code.file_diff import DiffRecord
from my_code.git_commands import GitCommitResult, GitDiffResult, GitPRResult
from my_code.llm import LLMMessage
from my_code.session_history import SessionRecord


@pytest.fixture
def config():
    config = Config()
    config.llm.provider = "ollama"
    config.llm.model = "test-model"
    config.git.auto_summary = False
    config.project.enabled = False
    config.formatting.enabled = False
    return config


@pytest.fixture
def chat_session(config, monkeypatch):
    monkeypatch.setattr(
        "my_code.chat.ChatSession._init_provider", lambda self: None
    )
    session = ChatSession(config)
    session.messages = [LLMMessage(role="system", content="test")]
    return session


# ========================================================================
# _check_git_repo
# ========================================================================


class TestCheckGitRepo:
    def test_in_git_repo(self, chat_session, monkeypatch):
        monkeypatch.setattr("my_code.git_commands.is_git_repo", lambda: True)
        assert chat_session._check_git_repo() is True

    def test_not_git_repo(self, chat_session, monkeypatch):
        monkeypatch.setattr("my_code.git_commands.is_git_repo", lambda: False)
        with patch("my_code.chat.console.print") as mock_print:
            assert chat_session._check_git_repo() is False
        mock_print.assert_called_once()


# ========================================================================
# _handle_git_diff
# ========================================================================


class TestHandleGitDiff:
    def test_no_git_repo(self, chat_session, monkeypatch):
        monkeypatch.setattr("my_code.git_commands.is_git_repo", lambda: False)
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._handle_git_diff()
        mock_print.assert_called_once()

    def test_no_changes(self, chat_session, monkeypatch):
        monkeypatch.setattr("my_code.git_commands.is_git_repo", lambda: True)
        monkeypatch.setattr(
            "my_code.git_commands.get_diff",
            MagicMock(return_value=GitDiffResult(staged="", unstaged="", has_changes=False)),
        )
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._handle_git_diff()
        mock_print.assert_called_once()
        # print_system now wraps content in a Panel, check renderable content
        panel = mock_print.call_args[0][0]
        assert "Нет изменений" in panel.renderable

    def test_with_changes(self, chat_session, monkeypatch):
        monkeypatch.setattr("my_code.git_commands.is_git_repo", lambda: True)
        monkeypatch.setattr(
            "my_code.git_commands.get_diff",
            MagicMock(return_value=GitDiffResult(
                staged="+def foo(): pass",
                unstaged="-old code",
                has_changes=True,
            )),
        )
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._handle_git_diff()
        assert mock_print.call_count == 2


# ========================================================================
# _handle_session_diffs
# ========================================================================


class TestHandleSessionDiffs:
    def test_no_diffs(self, chat_session):
        chat_session.diff_tracker = MagicMock()
        chat_session.diff_tracker.get_session_diffs.return_value = []
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._handle_session_diffs()
        mock_print.assert_called_once()

    def test_with_diffs(self, chat_session):
        diff = DiffRecord(
            file_path="test.py",
            old_content="",
            new_content="new",
            diff_text="+new",
            lines_changed=1,
            tool_name="write",
            timestamp=1000.0,
        )
        chat_session.diff_tracker = MagicMock()
        chat_session.diff_tracker.get_session_diffs.return_value = [diff]
        chat_session.diff_tracker.format_diff_panel.return_value = "formatted"
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._handle_session_diffs()
        assert mock_print.call_count >= 2


# ========================================================================
# _handle_git_commit
# ========================================================================


class TestHandleGitCommit:
    def test_no_git_repo(self, chat_session, monkeypatch):
        monkeypatch.setattr("my_code.git_commands.is_git_repo", lambda: False)
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._handle_git_commit("test message")
        mock_print.assert_called_once()

    def test_success(self, chat_session, monkeypatch):
        monkeypatch.setattr("my_code.git_commands.is_git_repo", lambda: True)
        monkeypatch.setattr(
            "my_code.git_commands.create_commit",
            MagicMock(return_value=GitCommitResult(
                success=True, message="test message", commit_hash="abc123",
            )),
        )
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._handle_git_commit("test message")
        assert mock_print.call_count == 2

    def test_failure(self, chat_session, monkeypatch):
        monkeypatch.setattr("my_code.git_commands.is_git_repo", lambda: True)
        monkeypatch.setattr(
            "my_code.git_commands.create_commit",
            MagicMock(return_value=GitCommitResult(
                success=False, message="test", error="something went wrong",
            )),
        )
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._handle_git_commit("test message")
        assert mock_print.call_count == 2


# ========================================================================
# _handle_git_pr
# ========================================================================


class TestHandleGitPr:
    def test_no_git_repo(self, chat_session, monkeypatch):
        monkeypatch.setattr("my_code.git_commands.is_git_repo", lambda: False)
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._handle_git_pr()
        mock_print.assert_called_once()

    def test_success(self, chat_session, monkeypatch):
        monkeypatch.setattr("my_code.git_commands.is_git_repo", lambda: True)
        monkeypatch.setattr(
            "my_code.git_commands.create_pr",
            MagicMock(return_value=GitPRResult(
                success=True, url="https://github.com/owner/repo/pull/1",
            )),
        )
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._handle_git_pr()
        assert mock_print.call_count == 2

    def test_failure(self, chat_session, monkeypatch):
        monkeypatch.setattr("my_code.git_commands.is_git_repo", lambda: True)
        monkeypatch.setattr(
            "my_code.git_commands.create_pr",
            MagicMock(return_value=GitPRResult(
                success=False, error="branch has no upstream",
            )),
        )
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._handle_git_pr()
        assert mock_print.call_count == 2


# ========================================================================
# _handle_history
# ========================================================================


class TestHandleHistory:
    @pytest.fixture
    def mock_history(self, monkeypatch):
        inst = MagicMock()
        monkeypatch.setattr("my_code.session_history.SessionHistory", lambda: inst)
        return inst

    def test_list_no_sessions(self, chat_session, mock_history):
        mock_history.list_sessions.return_value = []
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._handle_history("")
        mock_print.assert_called_once()

    def test_list_with_sessions(self, chat_session, mock_history):
        mock_history.list_sessions.return_value = [
            SessionRecord(
                session_id="abc", created_at="2025-01-01T00:00:00",
                message_count=5, model="test", provider="ollama",
                preview="hello world",
            ),
        ]
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._handle_history("")
        assert mock_print.call_count >= 2

    def test_list_explicit(self, chat_session, mock_history):
        mock_history.list_sessions.return_value = []
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._handle_history("list")
        mock_print.assert_called_once()

    def test_search_found(self, chat_session, mock_history):
        mock_history.search.return_value = [
            SessionRecord(
                session_id="xyz", created_at="2025-02-01T00:00:00",
                message_count=3, model="test", provider="ollama",
                preview="some result",
            ),
        ]
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._handle_history("search hello")
        mock_history.search.assert_called_once_with("hello", limit=10)
        assert mock_print.call_count >= 2

    def test_search_not_found(self, chat_session, mock_history):
        mock_history.search.return_value = []
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._handle_history("search hello")
        mock_print.assert_called_once()

    def test_load_success(self, chat_session, mock_history):
        messages = [LLMMessage(role="user", content="hi")]
        mock_history.load_session.return_value = messages
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._handle_history("load abc123")
        mock_history.load_session.assert_called_once_with("abc123")
        assert len(chat_session.messages) == 2
        mock_print.assert_called_once()

    def test_load_not_found(self, chat_session, mock_history):
        mock_history.load_session.return_value = None
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._handle_history("load abc123")
        mock_print.assert_called_once()

    def test_delete_success(self, chat_session, mock_history):
        mock_history.delete_session.return_value = True
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._handle_history("delete abc123")
        mock_history.delete_session.assert_called_once_with("abc123")
        mock_print.assert_called_once()

    def test_delete_not_found(self, chat_session, mock_history):
        mock_history.delete_session.return_value = False
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._handle_history("delete abc123")
        mock_print.assert_called_once()

    def test_unknown_format(self, chat_session, mock_history):
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._handle_history("unknown args")
        mock_print.assert_called_once()


# ========================================================================
# _auto_show_diffs
# ========================================================================


class TestAutoShowDiffs:
    def test_no_diffs(self, chat_session):
        chat_session.diff_tracker = MagicMock()
        chat_session.diff_tracker.get_session_diffs.return_value = []
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._auto_show_diffs()
        mock_print.assert_not_called()

    def test_with_diffs(self, chat_session):
        diff = DiffRecord(
            file_path="test.py",
            old_content="",
            new_content="new",
            diff_text="+new",
            lines_changed=1,
            tool_name="write",
            timestamp=1000.0,
        )
        chat_session.diff_tracker = MagicMock()
        chat_session.diff_tracker.get_session_diffs.return_value = [diff]
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._auto_show_diffs()
        mock_print.assert_called_once()


# ========================================================================
# _auto_save_session
# ========================================================================


class TestAutoSaveSession:
    def test_only_system_prompt_skips(self, chat_session):
        chat_session.messages = [LLMMessage(role="system", content="test")]
        with patch("my_code.chat.console.print") as mock_print:
            chat_session._auto_save_session()
        mock_print.assert_not_called()

    def test_saves_session(self, chat_session, monkeypatch):
        chat_session.messages = [
            LLMMessage(role="system", content="test"),
            LLMMessage(role="user", content="hello"),
        ]
        inst = MagicMock()
        inst.save_session.return_value = "new-session-id"
        monkeypatch.setattr("my_code.session_history.SessionHistory", lambda: inst)

        with patch("my_code.chat.console.print") as mock_print:
            chat_session._auto_save_session()

        inst.save_session.assert_called_once()
        assert chat_session._session_id == "new-session-id"
        mock_print.assert_called_once()

    def test_exception_handling(self, chat_session, monkeypatch):
        chat_session.messages = [
            LLMMessage(role="system", content="test"),
            LLMMessage(role="user", content="hello"),
        ]
        inst = MagicMock()
        inst.save_session.side_effect = Exception("disk full")
        monkeypatch.setattr("my_code.session_history.SessionHistory", lambda: inst)

        with patch("my_code.chat.console.print") as mock_print:
            chat_session._auto_save_session()

        mock_print.assert_called_once()
