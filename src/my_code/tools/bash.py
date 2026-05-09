"""Bash tool — выполнение команд в терминале.

Аналог bash из Claude Code. Выполняет shell-команды и возвращает вывод.
Включает защиту от опасных команд.
"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
import time

from my_code.tools.base import BaseTool, ToolResult

# Опасные команды, которые блокируются
BLOCKED_COMMANDS = [
    "mkfs",
    "dd if=",
    "sudo",
    "chmod 777",
    "> /dev/sda",
    "wget",
    "curl -o",
    "curl --output",
]

# Максимальная длина команды (защита от очень длинных команд)
MAX_COMMAND_LENGTH = 1000

# Максимальный размер вывода (100KB)
MAX_OUTPUT_SIZE = 100 * 1024

# Таймаут по умолчанию (30 секунд)
DEFAULT_TIMEOUT = 30

# Паттерны для блокировки fork bomb и подобных конструкций
BLOCKED_PATTERNS = [
    re.compile(r':\(\)\s*\{'),          # fork bomb
    re.compile(r'\brm\s+(-rf|--recursive|-r|-rf\s*--no-preserve-root)\b'),  # любая rm с recursive флагами
    re.compile(r'[>|]\s*/dev/sd'),       # запись напрямую на диск
    re.compile(r'mkfs\.\w+'),           # форматирование
]

# Паттерны для команд, только с определёнными аргументами
BLOCKED_COMMAND_COMBOS = [
    (re.compile(r'\bwget\b'), r'\s+--output-document\s*=|>-o\s+'),  # wget с записью (а не просто get запрос)
    (re.compile(r'\bcurl\b'), r'\s*-(o|O|output)\s+'),             # curl с записью в файл
]


def is_command_dangerous(command: str) -> bool:
    """Проверить, не является ли команда опасной."""
    cmd_lower = command.lower().strip()

    if not cmd_lower:
        return False

    # Блокируем очень длинные команды (потенциальная атака через base64)
    if len(cmd_lower) > MAX_COMMAND_LENGTH:
        return True

    # Проверяем по строгим паттернам
    for pattern in BLOCKED_PATTERNS:
        if pattern.search(cmd_lower):
            return True

    # Проверяем по блоку строковых вхождений
    for blocked in BLOCKED_COMMANDS:
        if blocked in cmd_lower:
            return True

    # Проверяем комбинации команд и аргументов
    for cmd_pattern, args_pattern in BLOCKED_COMMAND_COMBOS:
        if cmd_pattern.search(cmd_lower):
            if re.search(args_pattern, cmd_lower):
                return True

    return False


class BashTool(BaseTool):
    """Инструмент для выполнения bash-команд."""

    def __init__(self, timeout: int = DEFAULT_TIMEOUT):
        self.timeout = timeout

    @property
    def name(self) -> str:
        return "bash"

    @property
    def description(self) -> str:
        return (
            "Выполнить команду в bash-терминале. "
            "Команда выполняется в рабочей директории проекта. "
            "Используй для запуска инструментов разработки (git, npm, pytest, etc.), "
            "компиляции, тестов и других терминальных операций. "
            "Вывод обрезается до 100KB. Таймаут: 30 секунд."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "Bash-команда для выполнения",
                },
                "description": {
                    "type": "string",
                    "description": "Краткое описание того, что делает команда (для лога)",
                    "default": "",
                },
                "timeout": {
                    "type": "integer",
                    "description": "Таймаут в секундах (по умолчанию 30)",
                    "default": DEFAULT_TIMEOUT,
                },
            },
            "required": ["command"],
        }

    def execute(
        self,
        command: str,
        description: str = "",
        timeout: int = DEFAULT_TIMEOUT,
    ) -> ToolResult:
        """Выполнить bash-команду."""
        if not command or not command.strip():
            return ToolResult(
                tool_call_id="bash",
                content="❌ Команда не может быть пустой",
                is_error=True,
            )

        # Используем timeout из параметров или из конструктора
        effective_timeout = timeout if timeout and timeout > 0 else self.timeout

        # Проверка на опасные команды
        if is_command_dangerous(command):
            return ToolResult(
                tool_call_id="bash",
                content=(
                    f"❌ Команда заблокирована системой безопасности:\n"
                    f"  {command}\n\n"
                    f"Эта команда может быть опасной для системы."
                ),
                is_error=True,
            )

        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=effective_timeout,
                cwd=os.getcwd(),
                executable="/bin/bash",
            )

            stdout = result.stdout or ""
            stderr = result.stderr or ""

            # Обрезаем вывод
            output = stdout
            if stderr:
                if output:
                    output += "\n" + ("=" * 40) + "\nSTDERR:\n" + stderr
                else:
                    output = stderr

            if len(output) > MAX_OUTPUT_SIZE:
                output = output[:MAX_OUTPUT_SIZE]
                output += f"\n\n... (вывод обрезан, полный размер: {len(output)} bytes)"

            exit_code = result.returncode

            if exit_code == 0:
                status = "✅ Команда выполнена успешно"
            else:
                status = f"❌ Команда завершилась с кодом {exit_code}"

            header = f"{status}"
            if description:
                header += f" ({description})"

            if output:
                full_output = f"{header}\n{output}"
            else:
                full_output = f"{header}\n(команда не выдала вывода)"

            return ToolResult(
                tool_call_id="bash",
                content=full_output,
                is_error=(exit_code != 0),
            )

        except subprocess.TimeoutExpired:
            return ToolResult(
                tool_call_id="bash",
                content=f"❌ Команда превысила таймаут ({timeout}с):\n  {command}",
                is_error=True,
            )
        except Exception as e:
            return ToolResult(
                tool_call_id="bash",
                content=f"❌ Ошибка выполнения команды: {e}",
                is_error=True,
            )
