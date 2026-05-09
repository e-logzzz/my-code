"""Git-команды для my-code: /diff, /commit, /pr.

Предоставляет функции для взаимодействия с git из чата.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class GitDiffResult:
    """Результат git diff."""

    staged: str
    unstaged: str
    has_changes: bool


@dataclass
class GitCommitResult:
    """Результат git commit."""

    success: bool
    message: str
    commit_hash: str | None = None
    error: str | None = None


@dataclass
class GitPRResult:
    """Результат создания PR."""

    success: bool
    url: str | None = None
    error: str | None = None


def is_git_repo(path: Path | None = None) -> bool:
    """Проверить, находимся ли в git-репозитории.

    Args:
        path: Путь для проверки (по умолчанию cwd)

    Returns:
        True если текущая директория — git-репозиторий
    """
    check_dir = path or Path.cwd()
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--git-dir"],
            cwd=check_dir,
            capture_output=True,
            timeout=5,
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


def get_diff() -> GitDiffResult:
    """Получить staged и unstaged diff.

    Returns:
        GitDiffResult с содержимым diff
    """
    try:
        # Unstaged changes (working tree vs index)
        unstaged = subprocess.run(
            ["git", "diff"],
            capture_output=True, text=True, timeout=10,
        )
        # Staged changes (index vs last commit)
        staged = subprocess.run(
            ["git", "diff", "--cached"],
            capture_output=True, text=True, timeout=10,
        )
        has_changes = bool(unstaged.stdout.strip() or staged.stdout.strip())
        return GitDiffResult(
            staged=staged.stdout.strip(),
            unstaged=unstaged.stdout.strip(),
            has_changes=has_changes,
        )
    except subprocess.TimeoutExpired:
        return GitDiffResult(
            staged="", unstaged="", has_changes=False,
        )
    except FileNotFoundError:
        return GitDiffResult(
            staged="", unstaged="", has_changes=False,
        )


def create_commit(message: str) -> GitCommitResult:
    """Создать коммит: git add -A + git commit.

    Args:
        message: Сообщение коммита

    Returns:
        GitCommitResult с результатом
    """
    try:
        # Stage all changes
        add_result = subprocess.run(
            ["git", "add", "-A"],
            capture_output=True, text=True, timeout=10,
        )
        if add_result.returncode != 0:
            return GitCommitResult(
                success=False,
                message=message,
                error=f"git add failed: {add_result.stderr.strip()}",
            )

        # Check if there's anything to commit
        diff_result = subprocess.run(
            ["git", "diff", "--cached", "--quiet"],
            capture_output=True, timeout=10,
        )
        if diff_result.returncode == 0:
            return GitCommitResult(
                success=False,
                message=message,
                error="Нет изменений для коммита",
            )

        # Create commit
        commit_result = subprocess.run(
            ["git", "commit", "-m", message],
            capture_output=True, text=True, timeout=10,
        )
        if commit_result.returncode != 0:
            return GitCommitResult(
                success=False,
                message=message,
                error=commit_result.stderr.strip(),
            )

        # Extract commit hash
        hash_result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=5,
        )
        commit_hash = hash_result.stdout.strip() if hash_result.returncode == 0 else None

        return GitCommitResult(
            success=True,
            message=message,
            commit_hash=commit_hash,
        )

    except subprocess.TimeoutExpired as e:
        return GitCommitResult(
            success=False,
            message=message,
            error=f"Timeout: {e}",
        )
    except FileNotFoundError:
        return GitCommitResult(
            success=False,
            message=message,
            error="git не найден в системе",
        )


def create_pr() -> GitPRResult:
    """Создать Pull Request через gh CLI.

    Требует установленного GitHub CLI (gh).

    Returns:
        GitPRResult с URL PR или ошибкой
    """
    try:
        # Проверяем, установлен ли gh
        which_gh = subprocess.run(
            ["which", "gh"],
            capture_output=True, timeout=5,
        )
        if which_gh.returncode != 0:
            return GitPRResult(
                success=False,
                error="GitHub CLI (gh) не найден. Установи: https://cli.github.com",
            )

        # Создаём PR
        result = subprocess.run(
            ["gh", "pr", "create", "--fill"],
            capture_output=True, text=True, timeout=30,
        )
        if result.returncode != 0:
            return GitPRResult(
                success=False,
                error=result.stderr.strip(),
            )

        return GitPRResult(
            success=True,
            url=result.stdout.strip(),
        )

    except subprocess.TimeoutExpired:
        return GitPRResult(
            success=False,
            error="Timeout при создании PR",
        )
    except FileNotFoundError:
        return GitPRResult(
            success=False,
            error="Не удалось выполнить команду",
        )
