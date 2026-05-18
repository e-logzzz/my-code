"""Tests for the file_diff module — DiffTracker, snapshot_before, record_change, etc."""

from __future__ import annotations

from pathlib import Path

import pytest

from my_code.file_diff import DiffRecord, DiffTracker, FileSnapshot


# ============================================================================
# Tests for snapshot_before
# ============================================================================


class TestSnapshotBefore:
    def test_existing_file_saves_snapshot(self, tmp_path: Path):
        file = tmp_path / "test.py"
        file.write_text("print('hello')")

        tracker = DiffTracker()
        tracker.snapshot_before(str(file))

        assert str(file) in tracker._snapshots
        snap = tracker._snapshots[str(file)]
        assert snap.content == "print('hello')"
        assert isinstance(snap.timestamp, float)
        assert snap.timestamp > 0

    def test_non_existing_file_does_nothing(self, tmp_path: Path):
        tracker = DiffTracker()
        tracker.snapshot_before(str(tmp_path / "nonexistent.py"))

        assert len(tracker._snapshots) == 0

    def test_file_with_content_captured_correctly(self, tmp_path: Path):
        file = tmp_path / "data.txt"
        content = "line1\nline2\nline3\n"
        file.write_text(content)

        tracker = DiffTracker()
        tracker.snapshot_before(str(file))

        snap = tracker._snapshots[str(file)]
        assert snap.content == content
        assert snap.path == file


# ============================================================================
# Tests for record_change
# ============================================================================


class TestRecordChange:
    def test_change_recorded(self, tmp_path: Path):
        file = tmp_path / "test.py"
        file.write_text("old content")

        tracker = DiffTracker()
        tracker.snapshot_before(str(file))
        record = tracker.record_change(str(file), "new content", "edit")

        assert record is not None
        assert record.file_path == str(file)
        assert record.old_content == "old content"
        assert record.new_content == "new content"
        assert record.tool_name == "edit"
        assert record.lines_changed > 0
        assert len(record.diff_text) > 0
        assert isinstance(record.timestamp, float)

    def test_no_change_returns_none(self, tmp_path: Path):
        file = tmp_path / "test.py"
        content = "same content"
        file.write_text(content)

        tracker = DiffTracker()
        tracker.snapshot_before(str(file))
        record = tracker.record_change(str(file), content, "write")

        assert record is None

    def test_new_file_without_snapshot(self, tmp_path: Path):
        tracker = DiffTracker()
        record = tracker.record_change(
            str(tmp_path / "new.py"), "new file content", "write"
        )

        assert record is not None
        assert record.old_content == ""
        assert record.new_content == "new file content"
        assert record.lines_changed > 0

    def test_multiple_changes_to_same_file(self, tmp_path: Path):
        file = tmp_path / "test.py"
        file.write_text("v1")

        tracker = DiffTracker()

        tracker.snapshot_before(str(file))
        r1 = tracker.record_change(str(file), "v2", "edit")
        assert r1 is not None
        assert r1.lines_changed == 2

        file.write_text("v2")
        tracker.snapshot_before(str(file))
        r2 = tracker.record_change(str(file), "v3", "edit")
        assert r2 is not None
        assert r2.old_content == "v2"
        assert r2.new_content == "v3"

    def test_record_change_removes_snapshot(self, tmp_path: Path):
        file = tmp_path / "test.py"
        file.write_text("content")

        tracker = DiffTracker()
        tracker.snapshot_before(str(file))
        assert str(file) in tracker._snapshots

        tracker.record_change(str(file), "new content", "edit")
        assert str(file) not in tracker._snapshots


# ============================================================================
# Tests for get_session_diffs
# ============================================================================


class TestGetSessionDiffs:
    def test_empty(self):
        tracker = DiffTracker()
        diffs = tracker.get_session_diffs()

        assert diffs == []

    def test_with_records(self, tmp_path: Path):
        tracker = DiffTracker()
        file = tmp_path / "a.txt"
        file.write_text("old")

        tracker.snapshot_before(str(file))
        tracker.record_change(str(file), "new", "write")

        diffs = tracker.get_session_diffs()
        assert len(diffs) == 1
        assert diffs[0].file_path == str(file)

    def test_returns_copy(self, tmp_path: Path):
        tracker = DiffTracker()
        file = tmp_path / "a.txt"
        file.write_text("old")

        tracker.snapshot_before(str(file))
        tracker.record_change(str(file), "new", "write")

        diffs = tracker.get_session_diffs()
        diffs.append("tampered")

        assert len(tracker.get_session_diffs()) == 1


# ============================================================================
# Tests for format_diff_panel
# ============================================================================


class TestFormatDiffPanel:
    def test_with_diff_text(self):
        record = DiffRecord(
            file_path="/path/to/file.py",
            old_content="old line\n",
            new_content="new line\n",
            diff_text="--- a/file.py\n+++ b/file.py\n@@ -1 +1 @@\n-old line\n+new line\n",
            lines_changed=2,
            tool_name="edit",
            timestamp=100.0,
        )
        tracker = DiffTracker()
        result = tracker.format_diff_panel(record)

        assert "/path/to/file.py" in result
        assert "(edit)" in result
        assert "Изменено строк: 2" in result
        assert "-old line" in result
        assert "+new line" in result

    def test_new_file_no_diff(self):
        record = DiffRecord(
            file_path="/path/to/new.py",
            old_content="",
            new_content="new content\n",
            diff_text="",
            lines_changed=1,
            tool_name="write",
            timestamp=100.0,
        )
        tracker = DiffTracker()
        result = tracker.format_diff_panel(record)

        assert "Новый файл" in result
        assert "/path/to/new.py" in result
        assert "(write)" in result

    def test_truncation_with_max_lines(self):
        diff_lines = [f" {i}\n" for i in range(10)] + [f"+{i}\n" for i in range(10)]
        header = "--- a/file\n+++ b/file\n@@ -1 +1 @@\n"
        diff_text = header + "".join(diff_lines)

        record = DiffRecord(
            file_path="/path/to/file.py",
            old_content="old\n",
            new_content="new\n",
            diff_text=diff_text,
            lines_changed=10,
            tool_name="edit",
            timestamp=100.0,
        )
        tracker = DiffTracker()
        result = tracker.format_diff_panel(record, max_lines=5)

        lines = result.split("\n")
        assert "и ещё" in lines[-1]


# ============================================================================
# Tests for DiffTracker.clear
# ============================================================================


class TestClear:
    def test_clears_snapshots_and_diffs(self, tmp_path: Path):
        file = tmp_path / "test.py"
        file.write_text("old")

        tracker = DiffTracker()
        tracker.snapshot_before(str(file))
        tracker.record_change(str(file), "new", "edit")

        assert len(tracker._snapshots) == 0  # snapshot was popped by record_change
        assert len(tracker._diffs) == 1

        tracker.clear()
        assert len(tracker._snapshots) == 0
        assert len(tracker._diffs) == 0

    def test_clear_with_snapshots_only(self, tmp_path: Path):
        file = tmp_path / "test.py"
        file.write_text("old")

        tracker = DiffTracker()
        tracker.snapshot_before(str(file))
        assert len(tracker._snapshots) == 1
        assert len(tracker._diffs) == 0

        tracker.clear()
        assert len(tracker._snapshots) == 0
        assert len(tracker._diffs) == 0


# ============================================================================
# Tests for DiffRecord dataclass
# ============================================================================


class TestDiffRecordDataclass:
    def test_all_fields_present(self):
        record = DiffRecord(
            file_path="/test.py",
            old_content="old",
            new_content="new",
            diff_text="@@ -1 +1 @@\n-old\n+new\n",
            lines_changed=2,
            tool_name="edit",
            timestamp=123.45,
        )

        assert record.file_path == "/test.py"
        assert record.old_content == "old"
        assert record.new_content == "new"
        assert record.diff_text == "@@ -1 +1 @@\n-old\n+new\n"
        assert record.lines_changed == 2
        assert record.tool_name == "edit"
        assert record.timestamp == 123.45

    def test_default_timestamp_not_none(self):
        import time

        record = DiffRecord(
            file_path="/test.py",
            old_content="",
            new_content="",
            diff_text="",
            lines_changed=0,
            tool_name="write",
            timestamp=time.time(),
        )
        assert record.timestamp > 0
