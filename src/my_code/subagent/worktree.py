"""Git worktree utilities for sub-agent isolation.

When enabled, each sub-agent can work in an isolated git worktree,
preventing conflicts when multiple agents modify the same repository.
"""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


def is_git_repo(path: Optional[Path] = None) -> bool:
    """Check if the given path is inside a git repository.

    Args:
        path: Directory to check. Defaults to current working directory.

    Returns:
        True if the path is inside a git repo.
    """
    if path is None:
        path = Path.cwd()

    try:
        result = subprocess.run(
            ["git", "rev-parse", "--git-dir"],
            cwd=str(path),
            capture_output=True,
            text=True,
            timeout=10,
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        return False


def get_git_root(path: Optional[Path] = None) -> Optional[Path]:
    """Get the root directory of the git repository.

    Args:
        path: Directory inside the repo. Defaults to current working directory.

    Returns:
        Path to repo root, or None if not a git repo.
    """
    if path is None:
        path = Path.cwd()

    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=str(path),
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode == 0:
            return Path(result.stdout.strip())
        return None
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        return None


def create_worktree(base_dir: Path) -> tuple[Path, str]:
    """Create a new git worktree for sub-agent isolation.

    Creates a worktree at {base_dir}/.my-code/worktrees/<name>/
    with a new branch based on the current HEAD.

    Args:
        base_dir: Base directory of the project (git repo root or cwd).

    Returns:
        Tuple of (worktree_path, branch_name).

    Raises:
        RuntimeError: If not a git repo or worktree creation fails.
    """
    # Verify it's a git repo
    repo_root = get_git_root(base_dir)
    if repo_root is None:
        raise RuntimeError(
            f"Not a git repository: {base_dir}. "
            "Worktree isolation requires a git repository."
        )

    import uuid

    branch_name = f"subagent/{uuid.uuid4().hex[:12]}"
    wt_base = repo_root / ".my-code" / "worktrees"
    wt_path = wt_base / branch_name.replace("/", "-")

    try:
        # Create worktree
        subprocess.run(
            ["git", "worktree", "add", "--detach", str(wt_path), "HEAD", "-b", branch_name],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        logger.info("Created worktree at %s (branch: %s)", wt_path, branch_name)
        return wt_path, branch_name

    except subprocess.CalledProcessError as e:
        raise RuntimeError(
            f"Failed to create git worktree: {e.stderr.strip() or e.stdout.strip() or e}"
        ) from e
    except subprocess.TimeoutExpired:
        raise RuntimeError("Timed out creating git worktree") from None
    except FileNotFoundError:
        raise RuntimeError("git not found in PATH") from None


def remove_worktree(wt_path: Path, branch: str, base_dir: Path) -> None:
    """Remove a previously created worktree.

    Args:
        wt_path: Path to the worktree directory.
        branch: Branch name associated with the worktree.
        base_dir: Base directory of the project.

    Raises:
        RuntimeError: If removal fails.
    """
    repo_root = get_git_root(base_dir)
    if repo_root is None:
        raise RuntimeError("Not a git repository")

    try:
        # Remove worktree
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(wt_path)],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        logger.info("Removed worktree at %s", wt_path)
    except subprocess.CalledProcessError as e:
        logger.warning(
            "Failed to remove worktree %s: %s",
            wt_path,
            e.stderr.strip() or e.stdout.strip() or e,
        )
    except FileNotFoundError:
        pass

    # Clean up branch (local only)
    try:
        subprocess.run(
            ["git", "branch", "-D", branch],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        pass

    # Clean up worktree directory if it still exists
    try:
        if wt_path.exists():
            import shutil

            shutil.rmtree(wt_path, ignore_errors=True)
    except OSError:
        pass
