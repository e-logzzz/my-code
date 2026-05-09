"""Project Context — авто-загрузка правил проекта из MY_CODE.md.

При запуске my-code ищет MY_CODE.md в текущей директории
и в родительских (до корня /). Если находит — добавляет
содержимое в system prompt, чтобы LLM следовала правилам проекта.

Формат MY_CODE.md:
```markdown
# MY_CODE.md
## Стек
- Python, FastAPI, PostgreSQL

## Правила
- Документируем все функции
- Не используем any
```
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional


# Имена файлов, которые ищем (в порядке приоритета)
CONTEXT_FILENAMES = [
    "MY_CODE.md",
    "CLAUDE.md",
    ".my-code.md",
    ".claude.md",
]

# Максимальный размер файла контекста (10 KB)
MAX_CONTEXT_SIZE = 10 * 1024


@dataclass
class ProjectContext:
    """Контекст проекта из MY_CODE.md."""

    content: str
    source_path: Path
    sections: Dict[str, str] = field(default_factory=dict)

    def to_system_prompt_block(self) -> str:
        """Форматировать в блок для system prompt."""
        if not self.content:
            return ""
        return (
            "\n[Project Context]\n"
            "Ниже — контекст текущего проекта. Следуй этим правилам "
            "при работе с кодом:\n"
            f"{self.content.strip()}\n"
            "[/Project Context]"
        )


def parse_sections(content: str) -> Dict[str, str]:
    """Разбить MY_CODE.md на секции по ## заголовкам.

    Args:
        content: Содержимое MY_CODE.md

    Returns:
        Dict {название_секции: содержимое_секции}
    """
    sections: Dict[str, str] = {}
    current_section = "__header__"
    current_lines: list[str] = []

    for line in content.split("\n"):
        if line.startswith("## "):
            if current_lines:
                sections[current_section] = "\n".join(current_lines).strip()
            current_section = line[3:].strip()
            current_lines = []
        else:
            current_lines.append(line)

    if current_lines:
        sections[current_section] = "\n".join(current_lines).strip()

    return sections


def find_project_context(
    start_path: Path | None = None,
    max_size: int = MAX_CONTEXT_SIZE,
) -> ProjectContext | None:
    """Найти MY_CODE.md начиная от start_path вверх до корня.

    Алгоритм:
    1. Начинаем с start_path (или Path.cwd())
    2. Ищем файлы из CONTEXT_FILENAMES по очереди
    3. Если нашли — читаем и возвращаем ProjectContext
    4. Если нет — поднимаемся в parent директорию
    5. Повторяем до корня (/)

    Args:
        start_path: Путь для начала поиска (по умолчанию cwd)
        max_size: Максимальный размер файла в байтах

    Returns:
        ProjectContext или None, если файл не найден
    """
    current = (start_path or Path.cwd()).resolve()

    while True:
        for filename in CONTEXT_FILENAMES:
            context_file = current / filename
            if context_file.is_file():
                # Проверяем размер
                size = context_file.stat().st_size
                if size > max_size:
                    continue  # Слишком большой, ищем другой файл

                try:
                    content = context_file.read_text(encoding="utf-8")
                    sections = parse_sections(content)
                    return ProjectContext(
                        content=content,
                        source_path=context_file,
                        sections=sections,
                    )
                except (OSError, UnicodeDecodeError):
                    continue  # Не смогли прочитать, ищем дальше

        # Поднимаемся в parent
        parent = current.parent
        if parent == current:  # Дошли до корня /
            break
        current = parent

    return None
