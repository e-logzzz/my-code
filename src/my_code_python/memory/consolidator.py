"""Memory Consolidation (Dream system).

Реализует фоновый процесс консолидации памяти:
1. MemoryScanner — сканирует историю сессий, ищет паттерны и кандидатов
2. MemoryConsolidator — управляет полным циклом: scan → extract → consolidate → prune
3. MemoryPruner — удаляет устаревшие, противоречивые или малополезные воспоминания

Основан на архитектуре Claude Code Dream system (autoDream).
"""

from __future__ import annotations

import datetime
import logging
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from my_code_python.memory.store import (
    MemoryEntry,
    check_conflict,
    delete_memory,
    load_index,
    save_memory,
)
from my_code_python.memory.types import DEFAULT_CONSOLIDATION

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Lock file name inside memory directory
CONSOLIDATION_LOCK_FILE = ".consolidate-lock"
# Stale lock threshold (1 hour — process likely dead)
LOCK_STALE_SECONDS = 3600
# Scan throttle (even if time gate passes, don't scan more often)
SCAN_THROTTLE_SECONDS = 600  # 10 minutes
# How many recent sessions to scan per consolidation
DEFAULT_SCAN_LIMIT = 10


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------


@dataclass
class SessionScanResult:
    """Результат сканирования одной сессии."""

    session_id: str
    created_at: str
    message_count: int
    preview: str
    candidates: list["MemoryCandidate"] = field(default_factory=list)
    summary: str = ""


@dataclass
class MemoryCandidate:
    """Кандидат на сохранение в память, найденный при сканировании."""

    name: str
    description: str
    content: str
    type: str = "extracted"
    confidence: float = 0.5
    source_session: str = ""
    pattern_type: str = ""  # architecture, bug, style, preference, fact

    def to_entry(self, scope: str = "user") -> MemoryEntry:
        """Convert to a MemoryEntry for saving."""
        return MemoryEntry(
            name=self.name,
            description=self.description,
            content=self.content,
            type=self.type,
            scope=scope,
            confidence=self.confidence,
            source="consolidator",
        )


@dataclass
class ConsolidationResult:
    """Результат полного цикла консолидации."""

    scanned_sessions: int = 0
    candidates_found: int = 0
    memories_saved: int = 0
    memories_merged: int = 0
    memories_pruned: int = 0
    contradictions_found: int = 0
    duration_seconds: float = 0.0
    errors: list[str] = field(default_factory=list)

    @property
    def summary(self) -> str:
        """Human-readable summary."""
        parts = [
            f"📊 Consolidation completed in {self.duration_seconds:.1f}s",
            f"   Sessions scanned: {self.scanned_sessions}",
            f"   Candidates found: {self.candidates_found}",
            f"   Memories saved: {self.memories_saved}",
            f"   Memories merged: {self.memories_merged}",
            f"   Memories pruned: {self.memories_pruned}",
            f"   Contradictions resolved: {self.contradictions_found}",
        ]
        if self.errors:
            parts.append(f"   Errors: {len(self.errors)}")
            for err in self.errors[:3]:
                parts.append(f"     ⚠️ {err}")
        return "\n".join(parts)


@dataclass
class PruneStats:
    """Статистика по хранилищу памяти."""

    total_entries: int = 0
    by_type: dict[str, int] = field(default_factory=dict)
    by_scope: dict[str, int] = field(default_factory=dict)
    by_source: dict[str, int] = field(default_factory=dict)
    oldest_entry_days: float = 0.0
    newest_entry_days: float = 0.0
    average_confidence: float = 1.0


# ---------------------------------------------------------------------------
# Consolidation Lock
# ---------------------------------------------------------------------------


class ConsolidationLock:
    """File-based lock for consolidation process.

    Uses the memory directory's lock file. The mtime of the lock file IS the
    lastConsolidatedAt timestamp. This follows the same pattern as Claude
    Code's consolidationLock.ts.
    """

    def __init__(self, memory_dir: str | Path) -> None:
        self._lock_path = Path(memory_dir) / CONSOLIDATION_LOCK_FILE

    def read_last_consolidated_at(self) -> float:
        """Read the mtime of the lock file as lastConsolidatedAt.

        Returns:
            Timestamp in seconds since epoch, or 0 if no lock file.
        """
        try:
            return self._lock_path.stat().st_mtime
        except (OSError, FileNotFoundError):
            return 0.0

    def try_acquire(self) -> float | None:
        """Try to acquire the consolidation lock.

        Returns:
            Previous mtime (for rollback) or None if lock is held by another process.
        """
        # Check existing lock
        now = time.time()

        try:
            prior_mtime = self._lock_path.stat().st_mtime
            age = now - prior_mtime

            # If lock exists and is recent, check if holder is alive
            if age < LOCK_STALE_SECONDS:
                try:
                    holder_pid_str = self._lock_path.read_text().strip()
                    if holder_pid_str:
                        holder_pid = int(holder_pid_str)
                        if _is_process_running(holder_pid):
                            logger.debug(
                                "Consolidation lock held by PID %s "
                                "(age=%.0fs)",
                                holder_pid,
                                age,
                            )
                            return None
                except (OSError, ValueError):
                    pass  # Stale lock — reclaim
        except (OSError, FileNotFoundError):
            prior_mtime = 0.0

        # Acquire: write our PID
        try:
            self._lock_path.parent.mkdir(parents=True, exist_ok=True)
            self._lock_path.write_text(str(os.getpid()), encoding="utf-8")
        except OSError as exc:
            logger.warning("Cannot write consolidation lock: %s", exc)
            return None

        # Verify we won the race (last writer wins)
        try:
            verify = self._lock_path.read_text(encoding="utf-8").strip()
            if verify != str(os.getpid()):
                return None  # Lost the race
        except OSError:
            return None

        return prior_mtime

    def rollback(self, prior_mtime: float) -> None:
        """Rollback the lock mtime after a failed consolidation.

        Args:
            prior_mtime: Previous mtime to restore (0 = remove file).
        """
        try:
            if prior_mtime <= 0:
                self._lock_path.unlink(missing_ok=True)
            else:
                # Write empty PID and restore mtime
                self._lock_path.write_text("", encoding="utf-8")
                os.utime(self._lock_path, (prior_mtime, prior_mtime))
        except OSError as exc:
            logger.warning("Cannot rollback consolidation lock: %s", exc)

    def record_consolidation(self) -> None:
        """Stamp the lock file after manual consolidation."""
        try:
            self._lock_path.parent.mkdir(parents=True, exist_ok=True)
            self._lock_path.write_text(str(os.getpid()), encoding="utf-8")
        except OSError as exc:
            logger.warning("Cannot record consolidation: %s", exc)

    @property
    def lock_path(self) -> Path:
        return self._lock_path


# ---------------------------------------------------------------------------
# Pattern extraction heuristics
# ---------------------------------------------------------------------------

# Patterns that indicate architectural decisions
_ARCHITECTURE_PATTERNS = [
    r"\b(choose|chose|selected|decided|migrate|migrating|refactor)\s+.+",
    r"\b(architecture|architectural)\b",
    r"\b(rewrite|rewriting|restructur)\w*\b",
    r"\b(database|db|backend|frontend|api)\s+(decision|choice|selection)\b",
    r"\b(replace|swap|switch)\s+\w+\s+(with|to)\s+\w+",
]

# Patterns that indicate bugs / issues
_BUG_PATTERNS = [
    r"\b(bug|bugfix|hotfix|fix|fixed|fixing)\b",
    r"\b(error|exception|traceback|crash|panic)\b",
    r"\b(issue|problem|broken|failing|failed)\b",
    r"\b(regression|workaround|patch|vulnerability)\b",
]

# Patterns that indicate coding style preferences
_STYLE_PATTERNS = [
    r"\b(style|convention|conventions)\b",
    r"\b(prefer|preferred|preference)\s+\w+",
    r"\b(always|never)\s+(use|add|include|write|avoid)\b",
    r"\b(format|formatting|lint|linter)\b",
    r"\b(type\s*hint|typehint|annotation|annotations)\b",
    r"\b(naming|naming convention|naming style)\b",
]

# Patterns for user preferences
_PREFERENCE_PATTERNS = [
    r"\b(I\s+(prefer|like|use|want|need|would rather)\b)",
    r"\b(preference|preferences|favorite|favourite)\b",
    r"\b(I\s+don't\s+like|I\s+hate|I\s+love|I\s+enjoy)\b",
]

# Patterns for facts about the project
_FACT_PATTERNS = [
    r"\b(project\s+uses|built\s+with|written\s+in)\b",
    r"\b(main\s+module|entry\s+point|root\s+package)\b",
    r"\b(dependency|dependencies|library|framework)\s+(is|are|used)\b",
    r"\b(version|release|branch)\s+\d+",
]


def _detect_pattern_type(text: str) -> list[tuple[str, str]]:
    """Detect pattern types in text using heuristics.

    Args:
        text: The text to analyze.

    Returns:
        List of (pattern_type, matched_fragment) tuples.
    """
    found: list[tuple[str, str]] = []

    import re as _re

    for pattern in _ARCHITECTURE_PATTERNS:
        m = _re.search(pattern, text, _re.IGNORECASE)
        if m:
            found.append(("architecture", m.group(0)))
            break

    for pattern in _BUG_PATTERNS:
        m = _re.search(pattern, text, _re.IGNORECASE)
        if m:
            found.append(("bug", m.group(0)))
            break

    for pattern in _STYLE_PATTERNS:
        m = _re.search(pattern, text, _re.IGNORECASE)
        if m:
            found.append(("style", m.group(0)))
            break

    for pattern in _PREFERENCE_PATTERNS:
        m = _re.search(pattern, text, _re.IGNORECASE)
        if m:
            found.append(("preference", m.group(0)))
            break

    for pattern in _FACT_PATTERNS:
        m = _re.search(pattern, text, _re.IGNORECASE)
        if m:
            found.append(("fact", m.group(0)))
            break

    return found


def _is_process_running(pid: int) -> bool:
    """Check if a process with the given PID is running."""
    try:
        os.kill(pid, 0)
        return True
    except (OSError, ProcessLookupError):
        return False


# Maximum length for extracted content snippets
_MAX_SNIPPET_LENGTH = 500


# ---------------------------------------------------------------------------
# MemoryScanner
# ---------------------------------------------------------------------------


class MemoryScanner:
    """Сканирует историю сессий для выявления паттернов и кандидатов.

    Анализирует логи сессий ищет:
    - Архитектурные решения (выбор БД, фреймворка, подходов)
    - Баги и проблемы (частые ошибки, регрессии)
    - Стиль кода (конвенции, предпочтения форматирования)
    - Предпочтения пользователя (инструменты, подходы)
    - Факты о проекте (структура, зависимости)
    """

    def __init__(
        self,
        max_candidates: int = 10,
        min_confidence: float = 0.3,
    ) -> None:
        self.max_candidates = max_candidates
        self.min_confidence = min_confidence

    # ------------------------------------------------------------------ #
    # Scan sessions
    # ------------------------------------------------------------------ #

    def scan_recent_sessions(
        self,
        limit: int = DEFAULT_SCAN_LIMIT,
        since_timestamp: float | None = None,
    ) -> list[SessionScanResult]:
        """Анализирует последние N сессий и возвращает кандидатов.

        Args:
            limit: Сколько последних сессий просканировать.
            since_timestamp: Вернуть только сессии, изменённые после этого
                             timestamp (epoch). None = все последние.

        Returns:
            Список SessionScanResult с найденными кандидатами.
        """
        from my_code_python.session_history import SessionHistory

        history = SessionHistory()
        sessions = history.list_sessions(limit=limit)
        results: list[SessionScanResult] = []

        for session in sessions:
            # Filter by modification time if requested
            if since_timestamp is not None:
                session_dir = history.sessions_dir()
                session_file = session_dir / f"{session.session_id}.json"
                try:
                    mtime = session_file.stat().st_mtime
                    if mtime <= since_timestamp:
                        continue
                except OSError:
                    continue

            # Load full session content
            messages = history.load_session(session.session_id)
            if not messages:
                continue

            # Analyze the session
            session_data = {
                "session_id": session.session_id,
                "created_at": session.created_at,
                "message_count": session.message_count,
                "messages": [
                    {
                        "role": msg.role,
                        "content": msg.content,
                        "tool_calls": msg.tool_calls,
                    }
                    for msg in messages
                ],
            }

            candidates = self.extract_patterns(session_data)
            if candidates:
                results.append(
                    SessionScanResult(
                        session_id=session.session_id,
                        created_at=session.created_at,
                        message_count=session.message_count,
                        preview=session.preview,
                        candidates=candidates,
                        summary=self._summarize_session(session_data),
                    )
                )

        return results

    # ------------------------------------------------------------------ #
    # Extract patterns from session data
    # ------------------------------------------------------------------ #

    def extract_patterns(self, session_data: dict) -> list[MemoryCandidate]:
        """Извлекает паттерны из данных сессии.

        Args:
            session_data: Словарь с данными сессии:
                - session_id: str
                - messages: list[dict] с role, content

        Returns:
            Список MemoryCandidate с найденными паттернами.
        """
        candidates: list[MemoryCandidate] = []
        session_id = session_data.get("session_id", "unknown")
        messages = session_data.get("messages", [])

        # Combine message contents for analysis
        assistant_texts: list[str] = []
        user_texts: list[str] = []
        tool_texts: list[str] = []

        for msg in messages:
            role = msg.get("role", "") if isinstance(msg, dict) else getattr(msg, "role", "")
            content = msg.get("content", "") if isinstance(msg, dict) else getattr(msg, "content", "")
            if not content:
                continue
            if role == "assistant":
                assistant_texts.append(content)
            elif role == "user":
                user_texts.append(content)
            elif role == "tool":
                tool_texts.append(content)

        full_text = "\n".join(assistant_texts + user_texts)

        # 1. Detect architectural decisions in assistant messages
        arch_candidates = self._find_architecture_decisions(
            "\n".join(assistant_texts), session_id
        )
        candidates.extend(arch_candidates[:2])

        # 2. Detect bug patterns
        bug_candidates = self._find_bug_patterns(
            full_text, session_id
        )
        candidates.extend(bug_candidates[:2])

        # 3. Detect coding style
        style_candidates = self._find_style_patterns(
            "\n".join(assistant_texts), session_id
        )
        candidates.extend(style_candidates[:2])

        # 4. Detect user preferences
        preference_candidates = self._find_preferences(
            "\n".join(user_texts), session_id
        )
        candidates.extend(preference_candidates[:2])

        # 5. Detect project facts
        fact_candidates = self._find_facts(
            full_text, session_id
        )
        candidates.extend(fact_candidates[:2])

        # Deduplicate by name
        seen_names: set[str] = set()
        unique_candidates: list[MemoryCandidate] = []
        for c in candidates:
            if c.name not in seen_names:
                seen_names.add(c.name)
                unique_candidates.append(c)

        return unique_candidates[: self.max_candidates]

    # ------------------------------------------------------------------ #
    # Specific pattern detectors
    # ------------------------------------------------------------------ #

    def _find_architecture_decisions(
        self, text: str, session_id: str
    ) -> list[MemoryCandidate]:
        """Find architectural decisions in text."""
        candidates: list[MemoryCandidate] = []
        if not text:
            return candidates

        for line in text.split("\n"):
            line = line.strip()
            if not line:
                continue
            matches = _detect_pattern_type(line)
            for ptype, fragment in matches:
                if ptype != "architecture":
                    continue
                # Extract a meaningful name
                name = self._make_candidate_name(fragment, "arch")
                description = self._truncate(
                    f"Architecture decision: {fragment}", 120
                )
                confidence = self._estimate_confidence(ptype, fragment)
                if confidence >= self.min_confidence:
                    candidates.append(
                        MemoryCandidate(
                            name=name,
                            description=description,
                            content=self._truncate(line, _MAX_SNIPPET_LENGTH),
                            type="decision",
                            confidence=confidence,
                            source_session=session_id,
                            pattern_type=ptype,
                        )
                    )
        return candidates

    def _find_bug_patterns(
        self, text: str, session_id: str
    ) -> list[MemoryCandidate]:
        """Find bug/issue patterns in text."""
        candidates: list[MemoryCandidate] = []
        if not text:
            return candidates

        bug_lines: list[str] = []
        for line in text.split("\n"):
            line = line.strip()
            if not line:
                continue
            matches = _detect_pattern_type(line)
            if any(pt == "bug" for pt, _ in matches):
                bug_lines.append(line)

        # Group related bug lines
        if bug_lines:
            combined = " ".join(bug_lines[:3])
            name = self._make_candidate_name(combined, "bug")
            description = self._truncate(
                f"Bug pattern: {bug_lines[0]}", 120
            )
            confidence = self._estimate_confidence("bug", combined)
            if confidence >= self.min_confidence:
                candidates.append(
                    MemoryCandidate(
                        name=name,
                        description=description,
                        content=self._truncate(combined, _MAX_SNIPPET_LENGTH),
                        type="context",
                        confidence=confidence,
                        source_session=session_id,
                        pattern_type="bug",
                    )
                )
        return candidates

    def _find_style_patterns(
        self, text: str, session_id: str
    ) -> list[MemoryCandidate]:
        """Find coding style patterns in text."""
        candidates: list[MemoryCandidate] = []
        if not text:
            return candidates

        for line in text.split("\n"):
            line = line.strip()
            if not line:
                continue
            matches = _detect_pattern_type(line)
            for ptype, fragment in matches:
                if ptype != "style":
                    continue
                name = self._make_candidate_name(fragment, "style")
                description = self._truncate(
                    f"Coding style: {fragment}", 120
                )
                confidence = self._estimate_confidence(ptype, fragment)
                if confidence >= self.min_confidence:
                    candidates.append(
                        MemoryCandidate(
                            name=name,
                            description=description,
                            content=self._truncate(line, _MAX_SNIPPET_LENGTH),
                            type="rule",
                            confidence=confidence,
                            source_session=session_id,
                            pattern_type=ptype,
                        )
                    )
        return candidates

    def _find_preferences(
        self, text: str, session_id: str
    ) -> list[MemoryCandidate]:
        """Find user preferences in text."""
        candidates: list[MemoryCandidate] = []
        if not text:
            return candidates

        for line in text.split("\n"):
            line = line.strip()
            if not line:
                continue
            matches = _detect_pattern_type(line)
            for ptype, fragment in matches:
                if ptype != "preference":
                    continue
                name = self._make_candidate_name(fragment, "pref")
                description = self._truncate(
                    f"User preference: {fragment}", 120
                )
                confidence = self._estimate_confidence(ptype, fragment)
                if confidence >= self.min_confidence:
                    candidates.append(
                        MemoryCandidate(
                            name=name,
                            description=description,
                            content=self._truncate(line, _MAX_SNIPPET_LENGTH),
                            type="user",
                            confidence=confidence,
                            source_session=session_id,
                            pattern_type=ptype,
                        )
                    )
        return candidates

    def _find_facts(
        self, text: str, session_id: str
    ) -> list[MemoryCandidate]:
        """Find project facts in text."""
        candidates: list[MemoryCandidate] = []
        if not text:
            return candidates

        for line in text.split("\n"):
            line = line.strip()
            if not line:
                continue
            matches = _detect_pattern_type(line)
            for ptype, fragment in matches:
                if ptype != "fact":
                    continue
                name = self._make_candidate_name(fragment, "fact")
                description = self._truncate(
                    f"Project fact: {fragment}", 120
                )
                confidence = self._estimate_confidence(ptype, fragment)
                if confidence >= self.min_confidence:
                    candidates.append(
                        MemoryCandidate(
                            name=name,
                            description=description,
                            content=self._truncate(line, _MAX_SNIPPET_LENGTH),
                            type="project",
                            confidence=confidence,
                            source_session=session_id,
                            pattern_type=ptype,
                        )
                    )
        return candidates

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #

    @staticmethod
    def _make_candidate_name(fragment: str, prefix: str = "candidate") -> str:
        """Create a candidate name from a text fragment."""
        # Extract key terms
        words = re.findall(r"[a-zA-Z_]\w+", fragment)
        # Filter short/common words
        keywords = [w for w in words if len(w) > 3 and w.lower() not in {
            "this", "that", "with", "from", "have", "been", "were",
            "when", "what", "which", "their", "there",
        }]
        # Take up to 3 meaningful keywords
        key_terms = keywords[:3]
        if key_terms:
            name = f"{prefix}-{'-'.join(k.lower() for k in key_terms)}"
        else:
            name = f"{prefix}-{int(time.time())}"

        return name[:60]

    @staticmethod
    def _estimate_confidence(pattern_type: str, fragment: str) -> float:
        """Estimate confidence for a candidate based on pattern strength.

        Returns:
            Confidence score 0.0-1.0.
        """
        length = len(fragment)
        # Longer, more specific fragments = higher confidence
        base = 0.3
        if length > 80:
            base = 0.7
        elif length > 40:
            base = 0.5
        # Architecture decisions are usually explicit
        if pattern_type == "architecture":
            base += 0.1
        # Bug patterns with specific filenames/errors are reliable
        if pattern_type == "bug" and re.search(r"File|Error|Exception|line \d+", fragment):
            base += 0.15
        return min(base, 1.0)

    @staticmethod
    def _truncate(text: str, max_length: int) -> str:
        """Truncate text to max_length, adding ellipsis if needed."""
        if len(text) <= max_length:
            return text
        return text[: max_length - 3] + "..."

    @staticmethod
    def _summarize_session(session_data: dict) -> str:
        """Create a brief summary of session content."""
        messages = session_data.get("messages", [])
        user_msgs = [m for m in messages if m.get("role") == "user"]
        assistant_msgs = [m for m in messages if m.get("role") == "assistant"]

        summary_parts = []
        if user_msgs:
            first_user = user_msgs[0].get("content", "")[:150]
            summary_parts.append(f"User: {first_user}")
        if assistant_msgs:
            last_assistant = assistant_msgs[-1].get("content", "")[:100]
            summary_parts.append(f"→ {last_assistant}")

        return " | ".join(summary_parts)


# ---------------------------------------------------------------------------
# MemoryPruner
# ---------------------------------------------------------------------------


class MemoryPruner:
    """Управляет очисткой устаревшей памяти.

    Отвечает за:
    - Удаление воспоминаний старше N дней
    - Поиск и удаление противоречивых воспоминаний
    - Статистику по хранилищу памяти
    """

    def __init__(self) -> None:
        self.logger = logger

    # ------------------------------------------------------------------ #
    # Prune by age
    # ------------------------------------------------------------------ #

    def prune_old(self, max_age_days: int = 90, scope: str = "all") -> int:
        """Удалить воспоминания старше N дней.

        Args:
            max_age_days: Максимальный возраст в днях.
            scope: "user", "project", or "all".

        Returns:
            Количество удалённых воспоминаний.
        """
        now = datetime.datetime.now()
        removed = 0
        entries = load_index(scope)

        for entry in entries:
            # Determine the file timestamp
            try:
                file_path = Path(entry.file_path)
                if file_path.exists():
                    mtime = file_path.stat().st_mtime
                else:
                    continue
            except (OSError, ValueError):
                continue

            age_days = (time.time() - mtime) / 86400

            # Skip high-confidence or recently used memories
            if entry.confidence >= 0.9 and age_days < max_age_days * 1.5:
                continue
            if entry.last_used_at:
                try:
                    last_used = datetime.datetime.fromisoformat(entry.last_used_at)
                    last_used_age = (now - last_used).days
                    if last_used_age < max_age_days * 0.5:
                        # Recently used — keep even if old
                        continue
                except (ValueError, TypeError):
                    pass

            if age_days > max_age_days:
                if delete_memory(entry.name, entry.scope):
                    removed += 1
                    self.logger.info(
                        "Pruned old memory: %s (age=%.0fd, type=%s, scope=%s)",
                        entry.name,
                        age_days,
                        entry.type,
                        entry.scope,
                    )

        return removed

    # ------------------------------------------------------------------ #
    # Contradiction detection
    # ------------------------------------------------------------------ #

    def prune_contradictions(self, scope: str = "all") -> list[str]:
        """Найти и удалить противоречивые воспоминания.

        Противоречие = два воспоминания с одинаковым conflict_group
        или сильно различающимся содержанием на одну тему.

        Args:
            scope: "user", "project", or "all".

        Returns:
            Список удалённых имён воспоминаний.
        """
        entries = load_index(scope)
        removed: list[str] = []

        # Group by conflict_group
        groups: dict[str, list[MemoryEntry]] = {}
        for entry in entries:
            if entry.conflict_group:
                groups.setdefault(entry.conflict_group, []).append(entry)

        # For each group, keep only the highest-confidence entry
        for group, group_entries in groups.items():
            if len(group_entries) < 2:
                continue

            # Sort by confidence descending
            sorted_entries = sorted(
                group_entries, key=lambda e: e.confidence, reverse=True
            )

            # Keep the best, delete the rest
            for entry in sorted_entries[1:]:
                if delete_memory(entry.name, entry.scope):
                    removed.append(entry.name)
                    self.logger.info(
                        "Pruned contradictory memory: %s (group=%s, "
                        "confidence=%s, kept=%s)",
                        entry.name,
                        group,
                        entry.confidence,
                        sorted_entries[0].name,
                    )

        # Also find implicit contradictions: same slug, different content
        slugs: dict[str, list[MemoryEntry]] = {}
        for entry in entries:
            from my_code_python.memory.store import _slugify

            slug = _slugify(entry.name)
            slugs.setdefault(slug, []).append(entry)

        for slug, slug_entries in slugs.items():
            if len(slug_entries) < 2:
                continue
            # Different names with same slug = likely duplicate
            unique_names = {e.name for e in slug_entries}
            if len(unique_names) > 1:
                # Sort by confidence, keep best
                sorted_entries = sorted(
                    slug_entries, key=lambda e: e.confidence, reverse=True
                )
                for entry in sorted_entries[1:]:
                    if delete_memory(entry.name, entry.scope):
                        removed.append(entry.name)
                        self.logger.info(
                            "Pruned duplicate slug: %s → %s "
                            "(kept %s)",
                            entry.name,
                            slug,
                            sorted_entries[0].name,
                        )

        return removed

    # ------------------------------------------------------------------ #
    # Prune low-value memories
    # ------------------------------------------------------------------ #

    def prune_low_confidence(
        self, min_confidence: float = 0.2, scope: str = "all"
    ) -> int:
        """Удалить воспоминания с низкой уверенностью.

        Args:
            min_confidence: Минимальная confidence для сохранения.
            scope: "user", "project", or "all".

        Returns:
            Количество удалённых.
        """
        entries = load_index(scope)
        removed = 0

        for entry in entries:
            if entry.confidence < min_confidence:
                if delete_memory(entry.name, entry.scope):
                    removed += 1
                    self.logger.info(
                        "Pruned low-confidence memory: %s "
                        "(confidence=%s, type=%s)",
                        entry.name,
                        entry.confidence,
                        entry.type,
                    )

        return removed

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #

    def get_stats(self, scope: str = "all") -> PruneStats:
        """Статистика: сколько, каких типов, возраст, источники.

        Args:
            scope: "user", "project", or "all".

        Returns:
            PruneStats с полной статистикой.
        """
        entries = load_index(scope)

        stats = PruneStats(total_entries=len(entries))

        now = time.time()
        max_age = 0.0
        min_age = float("inf")

        for entry in entries:
            # By type
            stats.by_type[entry.type] = stats.by_type.get(entry.type, 0) + 1

            # By scope
            stats.by_scope[entry.scope] = stats.by_scope.get(entry.scope, 0) + 1

            # By source
            stats.by_source[entry.source] = stats.by_source.get(entry.source, 0) + 1

            # Age
            try:
                fp = Path(entry.file_path)
                if fp.exists():
                    mtime = fp.stat().st_mtime
                    age_days = (now - mtime) / 86400
                    max_age = max(max_age, age_days)
                    min_age = min(min_age, age_days)
            except OSError:
                pass

        stats.oldest_entry_days = max_age
        stats.newest_entry_days = min_age if min_age != float("inf") else 0.0

        # Average confidence
        if entries:
            stats.average_confidence = sum(
                e.confidence for e in entries
            ) / len(entries)

        return stats


# ---------------------------------------------------------------------------
# MemoryConsolidator
# ---------------------------------------------------------------------------


class MemoryConsolidator:
    """Управляет консолидацией памяти (Dream system).

    Полный цикл:
    1. Scan — сканирование сессий через MemoryScanner
    2. Extract — извлечение кандидатов
    3. Consolidate — сохранение/объединение
    4. Prune — очистка устаревшего

    Использует ConsolidationLock для координации между процессами.
    """

    def __init__(
        self,
        config: Any | None = None,
        scanner: MemoryScanner | None = None,
        pruner: MemoryPruner | None = None,
    ) -> None:
        self.config = config
        self.scanner = scanner or MemoryScanner(
            max_candidates=getattr(
                config,
                "consolidation_max_candidates",
                DEFAULT_CONSOLIDATION["max_candidates_per_scan"],
            )
            if config
            else DEFAULT_CONSOLIDATION["max_candidates_per_scan"],
        )
        self.pruner = pruner or MemoryPruner()

        # Memory dir for lock file
        from my_code_python.memory.store import get_memory_dir

        self._user_memory_dir = get_memory_dir("user")
        self._lock = ConsolidationLock(self._user_memory_dir)

        # Track message count for auto-trigger
        self._last_message_count: int = 0
        self._last_consolidation_time: float = 0.0

    # ------------------------------------------------------------------ #
    # Main API
    # ------------------------------------------------------------------ #

    def consolidate(self, scope: str = "all") -> ConsolidationResult:
        """Запустить полный цикл: scan → extract → consolidate → prune.

        Args:
            scope: "user", "project", or "all".

        Returns:
            ConsolidationResult с деталями выполненной работы.
        """
        start_time = time.time()
        result = ConsolidationResult()

        # --- Phase 1: Scan sessions ---
        since_lock = self._lock.read_last_consolidated_at()
        scan_limit = getattr(
            self.config,
            "consolidation_min_sessions",
            DEFAULT_CONSOLIDATION["min_sessions_between_runs"],
        )

        scan_results = self.scanner.scan_recent_sessions(
            limit=max(scan_limit, 5),
            since_timestamp=since_lock if since_lock > 0 else None,
        )

        result.scanned_sessions = len(scan_results)

        # --- Phase 2: Extract candidates ---
        all_candidates: list[MemoryCandidate] = []
        for sr in scan_results:
            all_candidates.extend(sr.candidates)

        result.candidates_found = len(all_candidates)

        # --- Phase 3: Consolidate (save new memories) ---
        saved_count = 0
        merged_count = 0

        for candidate in all_candidates:
            entry = candidate.to_entry(scope="user" if scope in ("user", "all") else scope)

            # Check for existing memory with same slug
            conflict = check_conflict(entry, entry.scope)
            if conflict:
                existing = conflict["existing"]
                # Merge: combine content if new info
                if candidate.confidence > existing.confidence:
                    # Higher confidence — overwrite
                    entry.confidence = candidate.confidence
                    entry.source = "consolidator"
                    save_memory(entry, entry.scope)
                    merged_count += 1
                else:
                    # Lower confidence — skip
                    continue
            else:
                # Check if candidate already exists by name
                existing_entries = load_index(entry.scope)
                existing_names = {e.name for e in existing_entries}

                if entry.name in existing_names:
                    # Update existing
                    save_memory(entry, entry.scope)
                    merged_count += 1
                else:
                    # New memory
                    save_memory(entry, entry.scope)
                    saved_count += 1

        result.memories_saved = saved_count
        result.memories_merged = merged_count

        # --- Phase 4: Prune ---
        if self.config and getattr(self.config, "prune_auto", True):
            max_age = getattr(
                self.config,
                "prune_max_age_days",
                DEFAULT_CONSOLIDATION["max_age_days"],
            )

            # Prune old
            try:
                result.memories_pruned = self.pruner.prune_old(
                    max_age_days=max_age, scope=scope
                )
            except Exception as exc:
                result.errors.append(f"Prune old failed: {exc}")

            # Prune contradictions
            try:
                contradictions = self.pruner.prune_contradictions(scope=scope)
                result.contradictions_found = len(contradictions)
            except Exception as exc:
                result.errors.append(f"Prune contradictions failed: {exc}")

        # Record consolidation timestamp
        self._lock.record_consolidation()
        self._last_consolidation_time = time.time()

        result.duration_seconds = time.time() - start_time
        logger.info("Consolidation result: %s", result.summary)

        return result

    # ------------------------------------------------------------------ #
    # Session-level consolidation
    # ------------------------------------------------------------------ #

    def consolidate_from_session(
        self, session_id: str, messages: list, scope: str = "all"
    ) -> list[str]:
        """Консолидировать новые воспоминания из завершённой сессии.

        Args:
            session_id: ID завершённой сессии.
            messages: Список сообщений сессии.
            scope: "user" or "project".

        Returns:
            Список имён сохранённых воспоминаний.
        """
        saved_names: list[str] = []

        session_data = {
            "session_id": session_id,
            "created_at": datetime.datetime.now().isoformat(),
            "message_count": len(messages),
            "messages": [
                {
                    "role": getattr(m, "role", "") if not isinstance(m, dict) else m.get("role", ""),
                    "content": getattr(m, "content", "") if not isinstance(m, dict) else m.get("content", ""),
                    "tool_calls": getattr(m, "tool_calls", None) if not isinstance(m, dict) else m.get("tool_calls"),
                }
                for m in messages
            ],
        }

        candidates = self.scanner.extract_patterns(session_data)

        for candidate in candidates:
            effective_scope = "user" if scope in ("user", "all") else scope
            entry = candidate.to_entry(scope=effective_scope)

            # Only save if no conflict or candidate has higher confidence
            conflict = check_conflict(entry, effective_scope)
            if conflict:
                existing = conflict["existing"]
                if candidate.confidence > existing.confidence:
                    save_memory(entry, effective_scope)
                    saved_names.append(entry.name)
            else:
                save_memory(entry, effective_scope)
                saved_names.append(entry.name)

        return saved_names

    # ------------------------------------------------------------------ #
    # Suggestion & Trigger
    # ------------------------------------------------------------------ #

    def suggest_consolidation(
        self, current_message_count: int = 0
    ) -> bool:
        """Проверить, нужна ли консолидация.

        Условия:
        1. Прошло достаточно времени с последней консолидации
        2. Накопилось достаточно новых сообщений
        3. Есть новые сессии для анализа

        Args:
            current_message_count: Текущее количество сообщений в сессии.

        Returns:
            True если консолидация рекомендуется.
        """
        # Time gate
        min_hours = getattr(
            self.config,
            "consolidation_min_hours",
            DEFAULT_CONSOLIDATION["min_hours_between_runs"],
        )
        last_at = self._lock.read_last_consolidated_at()
        hours_since = (time.time() - last_at) / 3600 if last_at > 0 else float("inf")

        if hours_since < min_hours and last_at > 0:
            self._last_message_count = current_message_count
            return False

        # Message count gate (don't consolidate empty sessions)
        min_messages = getattr(
            self.config,
            "consolidation_min_messages",
            DEFAULT_CONSOLIDATION["min_messages_trigger"],
        )

        # If message count has grown enough since last check
        if current_message_count > 0:
            delta = current_message_count - self._last_message_count
            if delta < min_messages:
                return False

        self._last_message_count = current_message_count

        # Session gate: check if there are enough new sessions
        min_sessions = getattr(
            self.config,
            "consolidation_min_sessions",
            DEFAULT_CONSOLIDATION["min_sessions_between_runs"],
        )

        from my_code_python.session_history import SessionHistory

        history = SessionHistory()
        sessions = history.list_sessions(limit=min_sessions + 1)

        if last_at > 0:
            # Count sessions touched since last consolidation
            new_sessions = 0
            for s in sessions:
                session_file = history.sessions_dir() / f"{s.session_id}.json"
                try:
                    mtime = session_file.stat().st_mtime
                    if mtime > last_at:
                        new_sessions += 1
                except OSError:
                    continue

            if new_sessions < min_sessions:
                return False

        return True

    # ------------------------------------------------------------------ #
    # Lock management
    # ------------------------------------------------------------------ #

    @property
    def last_consolidated_at(self) -> float:
        """Timestamp of last consolidation (epoch seconds)."""
        return self._lock.read_last_consolidated_at()

    @property
    def hours_since_last_consolidation(self) -> float:
        """Hours since last consolidation."""
        last_at = self.last_consolidated_at
        if last_at <= 0:
            return float("inf")
        return (time.time() - last_at) / 3600

    # ------------------------------------------------------------------ #
    # Factory
    # ------------------------------------------------------------------ #

    @classmethod
    def from_config(cls, config: Any) -> "MemoryConsolidator":
        """Create a MemoryConsolidator from a Config object.

        Args:
            config: Config object (or any object with consolidation fields).

        Returns:
            Configured MemoryConsolidator.
        """
        memory_cfg = getattr(config, "memory", config)  # Support both Config and MemoryConfig
        return cls(
            config=memory_cfg,
            scanner=MemoryScanner(
                max_candidates=getattr(
                    memory_cfg,
                    "consolidation_max_candidates",
                    DEFAULT_CONSOLIDATION["max_candidates_per_scan"],
                ),
                min_confidence=0.3,
            ),
        )
