"""Tests for git_commands module.

Uses tmp_path to create temporary git repos for integration testing.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from my_code.git_commands import (
    GitCommitResult,
    GitDiffResult,
    GitPRResult,
    create_commit,
    create_pr,
    get_diff,
    is_git_repo,
)


# ============================================================================
# Helpers
# ============================================================================


def git_init(repo: Path) -> None:
    """Initialize a git repo at *repo* with minimal config."""
    subprocess.run(["git", "init"], cwd=repo, capture_output=True, timeout=10)
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=repo, capture_output=True, timeout=5,
    )
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=repo, capture_output=True, timeout=5,
    )


def git_commit(repo: Path, message: str = "initial") -> None:
    """Stage all and commit inside *repo*."""
    subprocess.run(["git", "add", "-A"], cwd=repo, capture_output=True, timeout=5)
    subprocess.run(
        ["git", "commit", "-m", message],
        cwd=repo, capture_output=True, timeout=5,
    )


# ============================================================================
# is_git_repo
# ============================================================================


class TestIsGitRepo:
    def test_in_git_repo(self, tmp_path: Path) -> None:
        git_init(tmp_path)
        assert is_git_repo(tmp_path) is True

    def test_in_non_git_dir(self, tmp_path: Path) -> None:
        assert is_git_repo(tmp_path) is False

    def test_non_existent_path(self, tmp_path: Path) -> None:
        p = tmp_path / "does_not_exist"
        assert is_git_repo(p) is False

    def test_defaults_to_cwd(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """When called with no path, falls back to Path.cwd()."""
        monkeypatch.chdir(tmp_path := Path.cwd() / "tmp_test_cwd")
        tmp_path.mkdir(parents=True, exist_ok=True)
        assert is_git_repo() is False
        git_init(tmp_path)
        assert is_git_repo() is True


# ============================================================================
# get_diff
# ============================================================================


class TestGetDiff:
    def test_no_changes(self, tmp_path: Path) -> None:
        git_init(tmp_path)
        result: GitDiffResult = get_diff()
        assert result.has_changes is False
        assert result.staged == ""
        assert result.unstaged == ""

    def test_with_unstaged_changes(self, tmp_path: Path) -> None:
        git_init(tmp_path)
        (tmp_path / "file.txt").write_text("hello")
        result: GitDiffResult = get_diff()
        assert result.has_changes is True
        assert "file.txt" in result.unstaged

    def test_with_staged_changes(self, tmp_path: Path) -> None:
        git_init(tmp_path)
        (tmp_path / "file.txt").write_text("hello")
        subprocess.run(
            ["git", "add", "file.txt"],
            cwd=tmp_path, capture_output=True, timeout=5,
        )
        result: GitDiffResult = get_diff()
        assert result.has_changes is True
        assert "file.txt" in result.staged

    def test_not_in_git_repo(self, tmp_path: Path) -> None:
        result: GitDiffResult = get_diff()
        assert result.has_changes is False
        assert result.staged == ""
        assert result.unstaged == ""


# ============================================================================
# create_commit
# ============================================================================


class TestCreateCommit:
    def test_successful_commit(self, tmp_path: Path) -> None:
        git_init(tmp_path)
        (tmp_path / "a.txt").write_text("content")
        result: GitCommitResult = create_commit("feat: add a.txt")
        assert result.success is True
        assert result.message == "feat: add a.txt"
        assert result.commit_hash is not None
        assert len(result.commit_hash) == 40  # full SHA

    def test_no_changes_to_commit(self, tmp_path: Path) -> None:
        git_init(tmp_path)
        git_commit(tmp_path)
        result: GitCommitResult = create_commit("nothing")
        assert result.success is False
        assert "Нет изменений для коммита" in result.error

    def test_git_not_found(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("PATH", tmp_path / "empty_bin")
        result: GitCommitResult = create_commit("msg")
        assert result.success is False
        assert result.error == "git не найден в системе"

    def test_after_amend(self, tmp_path: Path) -> None:
        """Ensure commit hash is extracted correctly."""
        git_init(tmp_path)
        (tmp_path / "b.txt").write_text("b")
        result: GitCommitResult = create_commit("second")
        assert result.success is True
        commit_hash = result.commit_hash
        # Make another commit and check hash differs
        (tmp_path / "c.txt").write_text("c")
        result2: GitCommitResult = create_commit("third")
        assert result2.success is True
        assert result2.commit_hash != commit_hash


# ============================================================================
# create_pr
# ============================================================================


class TestCreatePR:
    def test_gh_not_found(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("PATH", tmp_path / "empty_bin")
        result: GitPRResult = create_pr()
        assert result.success is False
        assert "GitHub CLI (gh) не найден" in result.error

    def test_returns_result_dataclass(self) -> None:
        """Verify return type even when gh is missing."""
        result = create_pr()
        assert isinstance(result, GitPRResult)
        assert result.success is False
