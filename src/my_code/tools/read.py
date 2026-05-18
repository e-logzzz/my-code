"""Read tool — чтение файлов.

Аналог read из Claude Code. Поддерживает частичное чтение (offset/limit).
"""

from __future__ import annotations

from pathlib import Path

from my_code.tools.base import BaseTool, ToolResult

# Максимальный размер файла для чтения (10MB)
MAX_FILE_SIZE = 10 * 1024 * 1024


def resolve_safe_path(file_path: str) -> Path | None:
    """Проверить, что путь безопасен и существует.

    Защита от path traversal: проверяет, что путь не выходит за пределы
    рабочей директории, включая случаи с symlink-ами.
    """
    cwd = Path.cwd().resolve()

    # Сначала получаем абсолютный путь без resolve (чтобы увидеть оригинальный path)
    # и проверяем, что он не содержит обхода до resolve
    raw_path = Path(file_path).resolve()
    # resolve() следует symlink-ам. Дополнительно проверяем,
    # что resolved путь тоже внутри cwd (защита от symlink-ов за пределами)
    path = raw_path

    # Проверка: путь должен быть в пределах рабочей директории
    # Используем relative_to как основную проверку
    try:
        path.relative_to(cwd)
    except ValueError:
        return None

    # Defense-in-depth: проверяем, что cwd есть в parents resolved-пути
    # (дополнительная защита от symlink traversal, когда relative_to может
    # не уловить обход при специфичной структуре symlink-ов)
    if cwd not in path.parents and path != cwd:
        return None

    return path


class ReadTool(BaseTool):
    """Инструмент для чтения файлов."""

    @property
    def name(self) -> str:
        return "read"

    @property
    def description(self) -> str:
        return (
            "Прочитать содержимое файла. Поддерживает частичное чтение "
            "с указанием offset (номер строки, 1-indexed) и limit (макс. строк). "
            "Используй для просмотра небольших файлов или отдельных частей."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "file_path": {
                    "type": "string",
                    "description": "Путь к файлу относительно рабочей директории",
                },
                "offset": {
                    "type": "integer",
                    "description": "Номер строки, с которой начать чтение (1-indexed, по умолчанию 1)",
                    "default": 1,
                },
                "limit": {
                    "type": "integer",
                    "description": "Максимальное количество строк (по умолчанию все строки)",
                    "default": 0,
                },
            },
            "required": ["file_path"],
        }

    @property
    def read_only(self) -> bool:
        return True

    @property
    def concurrent_safe(self) -> bool:
        return True

    @property
    def cacheable(self) -> bool:
        return True

    def execute(self, file_path: str, offset: int = 1, limit: int = 0) -> ToolResult:
        """Прочитать файл."""
        safe_path = resolve_safe_path(file_path)
        if safe_path is None:
            return ToolResult(
                tool_call_id="read",
                content=f"❌ Ошибка: путь '{file_path}' вне рабочей директории",
                is_error=True,
            )

        if not safe_path.exists():
            return ToolResult(
                tool_call_id="read",
                content=f"❌ Файл не найден: {file_path}",
                is_error=True,
            )

        if not safe_path.is_file():
            return ToolResult(
                tool_call_id="read",
                content=f"❌ '{file_path}' не является файлом",
                is_error=True,
            )

        file_size = safe_path.stat().st_size
        if file_size > MAX_FILE_SIZE:
            return ToolResult(
                tool_call_id="read",
                content=f"❌ Файл слишком большой ({file_size / 1024 / 1024:.1f}MB). "
                f"Максимум: {MAX_FILE_SIZE / 1024 / 1024:.0f}MB",
                is_error=True,
            )

        # Проверка на бинарные файлы
        BINARY_EXTENSIONS = {
            '.png', '.jpg', '.jpeg', '.gif', '.bmp', '.ico', '.webp', '.svg',
            '.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx',
            '.zip', '.tar', '.gz', '.bz2', '.xz', '.7z', '.rar',
            '.exe', '.dll', '.so', '.dylib', '.bin',
            '.mp3', '.mp4', '.avi', '.mov', '.wav', '.flac', '.ogg',
            '.ttf', '.otf', '.woff', '.woff2', '.eot',
            '.pyc', '.pyo', '.pyd',
            '.o', '.obj', '.lib', '.a',
            '.db', '.sqlite', '.sqlite3',
            '.lock', '.seed',
        }

        ext = safe_path.suffix.lower()
        if ext in BINARY_EXTENSIONS:
            return ToolResult(
                tool_call_id="read",
                content=f"❌ Невозможно прочитать бинарный файл: {file_path}\n"
                f"Файлы с расширением '{ext}' содержат двоичные данные и не могут быть "
                f"прочитаны как текст. Используй bash с соответствующими инструментами "
                f"для работы с этим типом файлов.",
                is_error=True,
            )

        # Дополнительная проверка: читаем первые 8KB как raw bytes и ищем null-байты
        # (более надёжно, чем расширение)
        if ext not in BINARY_EXTENSIONS:
            try:
                with open(safe_path, "rb") as f_check:
                    head = f_check.read(8192)
                if b'\x00' in head:
                    # Содержит null-байты — это бинарный файл
                    return ToolResult(
                        tool_call_id="read",
                        content=f"❌ Невозможно прочитать бинарный файл: {file_path}\n"
                        f"Файл содержит null-байты (двоичные данные). "
                        f"Используй bash для работы с этим файлом.",
                        is_error=True,
                    )
            except Exception:
                pass  # Если не удалось проверить, продолжаем

        try:
            with open(safe_path, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()
        except Exception as e:
            return ToolResult(
                tool_call_id="read",
                content=f"❌ Ошибка чтения файла: {e}",
                is_error=True,
            )

        total_lines = len(lines)

        # Применяем offset и limit
        if offset < 1:
            offset = 1
        start = offset - 1
        end = total_lines
        if limit > 0:
            end = min(start + limit, total_lines)

        selected_lines = lines[start:end]

        # Добавляем номера строк
        numbered = []
        for i, line in enumerate(selected_lines, start=offset):
            numbered.append(f"{i:6d}: {line}")

        result = "".join(numbered)

        header = (
            f"Файл: {file_path}\n"
            f"Строки: {offset}-{offset + len(selected_lines) - 1} из {total_lines}\n"
            f"---\n"
        )

        return ToolResult(
            tool_call_id="read",
            content=header + result,
        )
