"""Tests for session history module."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from datetime import datetime, timedelta

import pytest

from my_code.llm import LLMMessage
from my_code.tools import ToolCall
from my_code.session_history import (
    SessionHistory,
    SessionRecord,
    SESSIONS_DIR,
    MAX_SESSIONS,
    SESSION_TTL_DAYS,
)


class TestGenerateID:
    """SessionHistory.generate_id() tests."""

    def test_returns_non_empty_string(self):
        sid = SessionHistory.generate_id()
        assert isinstance(sid, str)
        assert len(sid) > 0

    def test_format_yyyymmdd_hhmmss(self):
        sid = SessionHistory.generate_id()
        parts = sid.split("_")
        assert len(parts) == 3
        date_part, time_part, usec_part = parts
        assert len(date_part) == 8
        assert date_part.isdigit()
        assert len(time_part) == 6
        assert time_part.isdigit()
        assert len(usec_part) == 6
        assert usec_part.isdigit()

    def test_called_twice_does_not_crash(self):
        _ = SessionHistory.generate_id()
        _ = SessionHistory.generate_id()


class TestSaveSession:
    """SessionHistory.save_session() tests."""

    def test_basic_save(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        messages = [
            LLMMessage(role="system", content="You are helpful."),
            LLMMessage(role="user", content="Hello!"),
            LLMMessage(role="assistant", content="Hi there!"),
        ]
        sid = sh.save_session(messages, model="test-model", provider="test-provider")

        assert sid != ""
        filepath = tmp_path / f"{sid}.json"
        assert filepath.exists()

        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)

        assert data["session_id"] == sid
        assert data["model"] == "test-model"
        assert data["provider"] == "test-provider"
        assert data["message_count"] == 3
        assert data["preview"] == "Hello!"
        assert len(data["messages"]) == 3

    def test_empty_messages_returns_empty_string(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        sid = sh.save_session([], model="m", provider="p")
        assert sid == ""

    def test_save_with_tool_calls(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        tc = ToolCall.from_openai(
            {
                "id": "call_123",
                "type": "function",
                "function": {
                    "name": "think",
                    "arguments": '{"thought": "hello"}',
                },
            }
        )
        messages = [
            LLMMessage(role="user", content="Think about something."),
            LLMMessage(role="assistant", content="", tool_calls=[tc]),
        ]
        sid = sh.save_session(messages, model="m", provider="p")

        filepath = tmp_path / f"{sid}.json"
        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)

        assistant_msg = data["messages"][1]
        assert assistant_msg["role"] == "assistant"
        assert "tool_calls" in assistant_msg
        assert len(assistant_msg["tool_calls"]) == 1
        assert assistant_msg["tool_calls"][0]["id"] == "call_123"
        assert assistant_msg["tool_calls"][0]["function"]["name"] == "think"

    def test_save_with_tool_call_id(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        messages = [
            LLMMessage(role="tool", content="result", tool_call_id="call_456"),
        ]
        sid = sh.save_session(messages, model="m", provider="p")

        filepath = tmp_path / f"{sid}.json"
        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)

        tool_msg = data["messages"][0]
        assert tool_msg["tool_call_id"] == "call_456"

    def test_save_with_provided_session_id(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        messages = [LLMMessage(role="user", content="hi")]
        sid = sh.save_session(
            messages, model="m", provider="p", session_id="my_custom_id"
        )

        assert sid == "my_custom_id"
        filepath = tmp_path / "my_custom_id.json"
        assert filepath.exists()

    def test_preview_truncated_to_200_chars(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        long_content = "x" * 500
        messages = [LLMMessage(role="user", content=long_content)]
        sid = sh.save_session(messages, model="m", provider="p")

        filepath = tmp_path / f"{sid}.json"
        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)

        assert len(data["preview"]) == 200
        assert data["preview"] == "x" * 200

    def test_creates_session_dir(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        sessions_dir = tmp_path / "sessions"
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", sessions_dir)
        sh = SessionHistory()

        assert not sessions_dir.exists()
        messages = [LLMMessage(role="user", content="hi")]
        sh.save_session(messages, model="m", provider="p")
        assert sessions_dir.exists()


class TestListSessions:
    """SessionHistory.list_sessions() tests."""

    def test_empty_dir_returns_empty_list(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        sessions = sh.list_sessions()
        assert sessions == []

    def test_with_saved_sessions(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        msg = [LLMMessage(role="user", content="hello")]
        sid1 = sh.save_session(msg, model="m1", provider="p1", session_id="session_a")
        sid2 = sh.save_session(msg, model="m2", provider="p2", session_id="session_b")

        sessions = sh.list_sessions(limit=10)
        assert len(sessions) == 2
        assert sessions[0].session_id == "session_b"
        assert sessions[1].session_id == "session_a"
        assert sessions[0].model == "m2"
        assert sessions[1].model == "m1"

    def test_respects_limit(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        msg = [LLMMessage(role="user", content="hello")]
        for i in range(5):
            sh.save_session(msg, model="m", provider="p", session_id=f"s{i}")

        sessions = sh.list_sessions(limit=3)
        assert len(sessions) == 3

    def test_skips_corrupted_files(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        (tmp_path / "good.json").write_text(
            json.dumps(
                {
                    "session_id": "good",
                    "created_at": "",
                    "message_count": 1,
                    "model": "m",
                    "provider": "p",
                    "preview": "",
                }
            )
        )
        (tmp_path / "bad.json").write_text("not json")

        sessions = sh.list_sessions()
        assert len(sessions) == 1
        assert sessions[0].session_id == "good"

    def test_session_record_fields(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        messages = [LLMMessage(role="user", content="test preview")]
        sid = sh.save_session(messages, model="my_model", provider="my_provider")

        sessions = sh.list_sessions()
        assert len(sessions) == 1
        rec = sessions[0]
        assert rec.session_id == sid
        assert rec.message_count == 1
        assert rec.model == "my_model"
        assert rec.provider == "my_provider"
        assert rec.preview == "test preview"
        assert isinstance(rec.created_at, str) and len(rec.created_at) > 0


class TestLoadSession:
    """SessionHistory.load_session() tests."""

    def test_load_existing_session(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        messages = [
            LLMMessage(role="system", content="sys"),
            LLMMessage(role="user", content="hello"),
            LLMMessage(role="assistant", content="world"),
        ]
        sid = sh.save_session(messages, model="m", provider="p")

        loaded = sh.load_session(sid)
        assert loaded is not None
        assert len(loaded) == 3
        assert loaded[0].role == "system"
        assert loaded[0].content == "sys"
        assert loaded[1].role == "user"
        assert loaded[1].content == "hello"
        assert loaded[2].role == "assistant"
        assert loaded[2].content == "world"

    def test_load_non_existing_returns_none(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        loaded = sh.load_session("nonexistent")
        assert loaded is None

    def test_load_with_tool_calls_restoration(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        tc = ToolCall.from_openai(
            {
                "id": "tc_001",
                "type": "function",
                "function": {
                    "name": "think",
                    "arguments": '{"thought": "test"}',
                },
            }
        )
        messages = [
            LLMMessage(role="user", content="hello"),
            LLMMessage(role="assistant", content="", tool_calls=[tc]),
        ]
        sid = sh.save_session(messages, model="m", provider="p")

        loaded = sh.load_session(sid)
        assert loaded is not None
        assert len(loaded) == 2

        restored_msg = loaded[1]
        assert restored_msg.role == "assistant"
        assert restored_msg.tool_calls is not None
        assert len(restored_msg.tool_calls) == 1
        assert restored_msg.tool_calls[0].id == "tc_001"
        assert restored_msg.tool_calls[0].function is not None
        assert restored_msg.tool_calls[0].function.name == "think"
        assert restored_msg.tool_calls[0].function.arguments == '{"thought": "test"}'

    def test_load_with_tool_call_id(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        messages = [
            LLMMessage(role="tool", content="result data", tool_call_id="tc_002"),
        ]
        sid = sh.save_session(messages, model="m", provider="p")

        loaded = sh.load_session(sid)
        assert loaded is not None
        assert loaded[0].role == "tool"
        assert loaded[0].content == "result data"
        assert loaded[0].tool_call_id == "tc_002"


class TestSearch:
    """SessionHistory.search() tests."""

    def test_search_by_content(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        msg_match = [
            LLMMessage(role="user", content="this is about Python programming")
        ]
        msg_no_match = [LLMMessage(role="user", content="something about Java")]
        sh.save_session(msg_match, model="m", provider="p", session_id="match")
        sh.save_session(msg_no_match, model="m", provider="p", session_id="no_match")

        results = sh.search("python")
        assert len(results) == 1
        assert "Python" in results[0].preview

    def test_search_no_match(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        msg = [LLMMessage(role="user", content="hello world")]
        sh.save_session(msg, model="m", provider="p")

        results = sh.search("nonexistent")
        assert results == []

    def test_search_case_insensitive(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        msg = [LLMMessage(role="user", content="Hello World")]
        sh.save_session(msg, model="m", provider="p")

        results_lower = sh.search("hello")
        results_upper = sh.search("HELLO")
        results_mixed = sh.search("hElLo")
        assert len(results_lower) == 1
        assert len(results_upper) == 1
        assert len(results_mixed) == 1

    def test_search_empty_dir(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        results = sh.search("anything")
        assert results == []

    def test_search_with_limit(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        for i in range(5):
            msg = [LLMMessage(role="user", content=f"common word {i}")]
            sh.save_session(msg, model="m", provider="p", session_id=f"s{i}")

        results = sh.search("common", limit=3)
        assert len(results) == 3

    def test_search_in_tool_calls_content(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        tc = ToolCall.from_openai(
            {
                "id": "tc_1",
                "type": "function",
                "function": {
                    "name": "think",
                    "arguments": '{"thought": "secret_keyword"}',
                },
            }
        )
        messages = [
            LLMMessage(role="user", content="do it"),
            LLMMessage(role="assistant", content="", tool_calls=[tc]),
        ]
        sh.save_session(messages, model="m", provider="p")

        results = sh.search("secret_keyword")
        assert len(results) == 1


class TestDeleteSession:
    """SessionHistory.delete_session() tests."""

    def test_delete_existing(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        msg = [LLMMessage(role="user", content="hi")]
        sid = sh.save_session(msg, model="m", provider="p")

        filepath = tmp_path / f"{sid}.json"
        assert filepath.exists()

        result = sh.delete_session(sid)
        assert result is True
        assert not filepath.exists()

    def test_delete_non_existing_returns_false(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        sh = SessionHistory()

        result = sh.delete_session("does_not_exist")
        assert result is False


class TestCleanup:
    """SessionHistory._cleanup() tests."""

    def test_removes_old_sessions(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        monkeypatch.setattr("my_code.session_history.SESSION_TTL_DAYS", 30)
        sh = SessionHistory()

        msg = [LLMMessage(role="user", content="old")]
        sid = sh.save_session(msg, model="m", provider="p", session_id="old_session")

        filepath = tmp_path / "old_session.json"
        assert filepath.exists()

        old_time = (datetime.now() - timedelta(days=31)).timestamp()
        os.utime(filepath, (old_time, old_time))

        sh._cleanup()

        assert not filepath.exists()

    def test_keeps_recent_sessions(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        monkeypatch.setattr("my_code.session_history.SESSION_TTL_DAYS", 30)
        sh = SessionHistory()

        msg = [LLMMessage(role="user", content="recent")]
        sid = sh.save_session(msg, model="m", provider="p")

        sh._cleanup()

        filepath = tmp_path / f"{sid}.json"
        assert filepath.exists()

    def test_removes_excess_sessions(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", tmp_path)
        monkeypatch.setattr("my_code.session_history.MAX_SESSIONS", 3)
        monkeypatch.setattr("my_code.session_history.SESSION_TTL_DAYS", 365)
        sh = SessionHistory()

        msg = [LLMMessage(role="user", content="test")]
        sids = []
        for i in range(5):
            sid = sh.save_session(msg, model="m", provider="p", session_id=f"s{i}")
            sids.append(sid)

        remaining = sorted(tmp_path.glob("*.json"))
        assert len(remaining) == 3
        for f in remaining:
            assert f.stem in sids[-3:]

    def test_noop_when_dir_does_not_exist(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        nonexistent = tmp_path / "nonexistent"
        monkeypatch.setattr("my_code.session_history.SESSIONS_DIR", nonexistent)
        sh = SessionHistory()

        sh._cleanup()


class TestSessionRecord:
    """SessionRecord dataclass tests."""

    def test_default_preview_empty_string(self):
        rec = SessionRecord(
            session_id="s1",
            created_at="now",
            message_count=1,
            model="m",
            provider="p",
        )
        assert rec.preview == ""

    def test_default_tags_empty_list(self):
        rec = SessionRecord(
            session_id="s1",
            created_at="now",
            message_count=1,
            model="m",
            provider="p",
        )
        assert rec.tags == []

    def test_accepts_tags(self):
        rec = SessionRecord(
            session_id="s1",
            created_at="now",
            message_count=1,
            model="m",
            provider="p",
            tags=["tag1", "tag2"],
        )
        assert rec.tags == ["tag1", "tag2"]
