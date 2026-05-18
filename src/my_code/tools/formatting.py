"""Auto-formatting for code files — запуск ruff после write/edit.

При записи файлов через write/edit инструменты автоматически
форматирует код через ruff (если включено в конфиге).
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class FormatResult:
    """Результат форматирования."""

    formatted: bool
    diff: str = ""
    error: str | None = None


def ruff_format(file_path: Path, extra_args: str = "") -> FormatResult:
    """Отформатировать Python файл через ruff.

    Args:
        file_path: Путь к файлу
        extra_args: Дополнительные аргументы ruff

    Returns:
        FormatResult: был ли файл изменён
    """
    if file_path.suffix != ".py":
        return FormatResult(formatted=False)

    try:
        # Сначала проверяем, нужно ли форматирование
        check_args = ["ruff", "format", "--check", str(file_path)]
        if extra_args:
            check_args = (
                ["ruff", "format", "--check"] + extra_args.split() + [str(file_path)]
            )

        check = subprocess.run(
            check_args,
            capture_output=True,
            text=True,
            timeout=30,
        )

        if check.returncode == 0:
            # Уже отформатировано
            return FormatResult(formatted=False)

        # Форматируем
        format_args = ["ruff", "format", str(file_path)]
        if extra_args:
            format_args = ["ruff", "format"] + extra_args.split() + [str(file_path)]

        result = subprocess.run(
            format_args,
            capture_output=True,
            text=True,
            timeout=30,
        )

        if result.returncode != 0:
            return FormatResult(
                formatted=False,
                error=result.stderr.strip(),
            )

        return FormatResult(formatted=True, diff="Файл отформатирован через ruff")

    except subprocess.TimeoutExpired:
        return FormatResult(formatted=False, error="Timeout при форматировании")
    except FileNotFoundError:
        # ruff не установлен — пропускаем
        return FormatResult(formatted=False)
    except Exception as e:
        return FormatResult(formatted=False, error=str(e))


def can_format(file_path: str | Path) -> bool:
    """Проверить, поддерживается ли форматирование для файла.

    Args:
        file_path: Путь к файлу

    Returns:
        True если файл можно отформатировать
    """
    path = Path(file_path)
    return path.suffix == ".py"
