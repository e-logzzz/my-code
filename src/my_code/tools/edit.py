"""Edit tool — точная замена текста в файлах.

Аналог edit из Claude Code. Выполняет поиск и замену exact string в файле.
Безопаснее write, так как не перезаписывает весь файл.
"""

from __future__ import annotations


from my_code.tools.base import BaseTool, ToolResult
from my_code.tools.read import resolve_safe_path


class EditTool(BaseTool):
    """Инструмент для редактирования файлов (exact string replacement)."""

    @property
    def name(self) -> str:
        return "edit"

    @property
    def description(self) -> str:
        return (
            "Внести изменения в существующий файл. Находит указанный текст "
            "(old_string) и заменяет его на новый (new_string). "
            "Замена работает по exact match — найди уникальный контекст вокруг "
            "изменяемого участка для однозначного совпадения. "
            "Для создания новых файлов используй write."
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
                "old_string": {
                    "type": "string",
                    "description": "Текст, который нужно заменить (exact match, включая пробелы и отступы)",
                },
                "new_string": {
                    "type": "string",
                    "description": "Новый текст, который заменит old_string",
                },
            },
            "required": ["file_path", "old_string", "new_string"],
        }

    @property
    def read_only(self) -> bool:
        return False

    @property
    def concurrent_safe(self) -> bool:
        return False

    @property
    def cacheable(self) -> bool:
        return False

    def execute(self, file_path: str, old_string: str, new_string: str) -> ToolResult:
        """Выполнить замену текста в файле."""
        safe_path = resolve_safe_path(file_path)
        if safe_path is None:
            return ToolResult(
                tool_call_id="edit",
                content=f"❌ Ошибка: путь '{file_path}' вне рабочей директории",
                is_error=True,
            )

        if not safe_path.exists():
            return ToolResult(
                tool_call_id="edit",
                content=f"❌ Файл не найден: {file_path}",
                is_error=True,
            )

        if not old_string:
            return ToolResult(
                tool_call_id="edit",
                content="❌ old_string не может быть пустым",
                is_error=True,
            )

        try:
            content = safe_path.read_text(encoding="utf-8")
        except Exception as e:
            return ToolResult(
                tool_call_id="edit",
                content=f"❌ Ошибка чтения файла: {e}",
                is_error=True,
            )

        # Нормализация line endings (CRLF → LF) для точного сравнения
        old_string_normalized = old_string.replace("\r\n", "\n").replace("\r", "\n")
        content_normalized = content.replace("\r\n", "\n").replace("\r", "\n")

        if old_string_normalized not in content_normalized:
            # Попробуем без учёта trailing whitespace в каждой строке
            old_stripped = "\n".join(
                line.rstrip() for line in old_string_normalized.split("\n")
            )
            content_stripped = "\n".join(
                line.rstrip() for line in content_normalized.split("\n")
            )
            if old_stripped in content_stripped:
                old_string_normalized = old_stripped
                content_normalized = content_stripped
                old_string = "\n".join(line.rstrip() for line in old_string.split("\n"))
                content = "\n".join(line.rstrip() for line in content.split("\n"))
            else:
                # Поиск ближайшей похожей строки для подсказки
                old_lines = old_string_normalized.split("\n")
                content_lines = content_normalized.split("\n")
                hint = ""
                for i, ol in enumerate(old_lines[:3]):
                    ol_stripped = ol.strip()
                    if len(ol_stripped) > 5:
                        for j, cl in enumerate(content_lines):
                            if ol_stripped in cl:
                                hint = (
                                    f"\n\nПодсказка: похожая строка найдена на строке {j + 1}:\n"
                                    f"  Ищем: {ol_stripped[:80]}\n"
                                    f"  Нашли: {cl.strip()[:80]}"
                                )
                                break
                        if hint:
                            break

                return ToolResult(
                    tool_call_id="edit",
                    content=(
                        f"❌ Строка для замены не найдена в файле.\n"
                        f"Убедись, что old_string в точности соответствует тексту в файле.\n"
                        f"Попробуй скопировать текст прямо из read() вывода.\n\n"
                        f"Искомый текст (первые 100 символов):\n{old_string_normalized[:100]}"
                        f"{hint}"
                    ),
                    is_error=True,
                )
        else:
            # Normalized match succeeded — синхронизируем для замены при необходимости
            if old_string not in content:
                old_string = old_string_normalized
                content = content_normalized

        count = content.count(old_string)
        if count > 1:
            return ToolResult(
                tool_call_id="edit",
                content=(
                    f"❌ Найдено {count} совпадений. Укажи больше контекста "
                    f"в old_string для однозначного совпадения."
                ),
                is_error=True,
            )

        new_content = content.replace(old_string, new_string, 1)

        try:
            safe_path.write_text(new_content, encoding="utf-8")
        except Exception as e:
            return ToolResult(
                tool_call_id="edit",
                content=f"❌ Ошибка записи файла: {e}",
                is_error=True,
            )

        # Подсчитываем изменения
        old_lines = old_string.count("\n") + 1
        new_lines = new_string.count("\n") + 1
        diff = new_lines - old_lines

        # Первые 3 строки new_string для контекста изменений
        new_preview_lines = new_string.split("\n")[:3]
        new_preview = "\n".join(new_preview_lines)
        if new_string.count("\n") >= 3:
            new_preview += "\n   ..."

        return ToolResult(
            tool_call_id="edit",
            content=(
                f"✅ Файл изменён: {file_path}\n"
                f"   Заменено: {old_lines} строк(и) → {new_lines} строк(и) "
                f"({'+' if diff > 0 else ''}{diff} строк)\n"
                f"   Новый текст (первые {len(new_preview_lines)} строк):\n{new_preview}"
            ),
        )
