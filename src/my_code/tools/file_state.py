"""File state cache — tracks file mtime for staleness detection.

Inspired by Claude Code's FileStateCache.
Prevents edit tools from modifying stale files.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass
class FileState:
    """Состояние файла на момент последнего чтения."""

    path: str
    mtime: float  # Время последнего изменения
    size: int  # Размер файла
    read_at: float  # Когда был прочитан


class FileStateCache:
    """LRU-кэш состояния файлов с mtime-проверкой.

    Позволяет детектировать stale reads:
    - При read: сохраняем mtime + content hash
    - При edit: проверяем, не изменился ли файл с момента чтения
    """

    def __init__(self, max_size: int = 64, ttl_seconds: float = 300.0):
        self._cache: dict[str, FileState] = {}
        self._access_order: list[str] = []
        self._max_size = max_size
        self._ttl_seconds = ttl_seconds

    def record_read(self, path: str) -> None:
        """Записать, что файл был прочитан."""
        normalized = str(Path(path).resolve())
        try:
            stat = os.stat(normalized)
            state = FileState(
                path=normalized,
                mtime=stat.st_mtime,
                size=stat.st_size,
                read_at=time.time(),
            )
            self._cache[normalized] = state
            self._touch(normalized)
        except OSError:
            pass

    def is_stale(self, path: str) -> bool:
        """Проверить, изменился ли файл с момента последнего чтения.

        Returns True если:
        - Файл не читали (нет в кэше)
        - Файл изменился (mtime отличается)
        - Запись в кэше устарела (TTL истёк)
        """
        normalized = str(Path(path).resolve())
        state = self._cache.get(normalized)
        if state is None:
            return True

        # Проверка TTL
        if time.time() - state.read_at > self._ttl_seconds:
            self._evict(normalized)
            return True

        try:
            current_mtime = os.stat(normalized).st_mtime
            return current_mtime != state.mtime
        except OSError:
            return True

    def invalidate(self, path: str) -> None:
        """Инвалидировать кэш для файла."""
        normalized = str(Path(path).resolve())
        self._evict(normalized)

    def invalidate_all(self) -> None:
        """Полностью очистить кэш."""
        self._cache.clear()
        self._access_order.clear()

    def _touch(self, key: str) -> None:
        """Переместить ключ в конец очереди (LRU)."""
        if key in self._access_order:
            self._access_order.remove(key)
        self._access_order.append(key)
        # LRU eviction
        while len(self._cache) > self._max_size:
            oldest = self._access_order.pop(0)
            self._cache.pop(oldest, None)

    def _evict(self, key: str) -> None:
        """Удалить ключ из кэша."""
        self._cache.pop(key, None)
        if key in self._access_order:
            self._access_order.remove(key)
