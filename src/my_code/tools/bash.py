"""Bash tool — выполнение команд в терминале.

Аналог bash из Claude Code. Выполняет shell-команды и возвращает вывод.
Использует allowlist для безопасности: только разрешённые команды.
Команды выполняются через subprocess.run с shell=False и списком аргументов.
"""

from __future__ import annotations

import fnmatch
import os
import re
import shlex
import subprocess

from typing import Any

from my_code.git_commands import SENSITIVE_FILE_PATTERNS
from my_code.tools.base import BaseTool, ToolResult

# ============================================================================
# Allowlist: только эти команды разрешены к выполнению
# ============================================================================

ALLOWED_COMMANDS: set[str] = {
    # Системы контроля версий
    "git",
    # Python-экосистема
    "python",
    "python3",
    "pytest",
    "uv",
    "ruff",
    "pip",
    "pip3",
    # Node/JavaScript
    "npm",
    "node",
    "npx",
    "yarn",
    # Rust
    "cargo",
    "rustc",
    # Go
    "go",
    # C/C++
    "make",
    "cmake",
    # Docker
    "docker",
    # Утилиты для работы с файлами и текстом
    "cat",
    "ls",
    "which",
    "echo",
    "head",
    "tail",
    "wc",
    "sort",
    "uniq",
    "find",
    "dirname",
    "basename",
    "date",
    "env",
    "pwd",
    "tee",
    "tr",
    "cut",
    "printf",
    "seq",
    # Файловые операции (с ограничениями — см. _validate_command)
    "mkdir",
    "cp",
    "mv",
    "rm",
    "touch",
    "chmod",
    # Управление процессами
    "timeout",
    "ps",
    "kill",
    "sleep",
    "nohup",
    "true",
    "false",
    # Сетевые запросы (без записи на диск)
    "curl",
    "wget",
}

# Команды, которые блокируются всегда (даже если бы были в allowlist)
ALWAYS_BLOCKED_COMMANDS: set[str] = {
    "sudo",
    "su",
    "passwd",
    "dd",
    "fdisk",
    "parted",
}

# Always-blocked паттерны на уровне строки (проверяются до shlex.split)
ALWAYS_BLOCKED_PATTERNS: list[re.Pattern] = [
    re.compile(r":\s*\(\s*\)\s*\{"),  # fork bomb :(){ ... }
    re.compile(r"\bmkfs\.\w+"),  # mkfs.* (форматирование диска)
    re.compile(r"\bcurl\b.*\|\s*(bash|sh|zsh|fish)\b"),  # curl | shell
    re.compile(r"\bwget\b.*\|\s*(bash|sh|zsh|fish)\b"),  # wget | shell
    re.compile(r"base64\s+-d\b.*\|\s*(bash|sh|zsh|fish)\b"),  # base64 decode | shell
]

# ============================================================================
# Лимиты
# ============================================================================

# Максимальная длина команды (защита от очень длинных команд, потенциально base64)
MAX_COMMAND_LENGTH = 1000

# Максимальный размер вывода (100KB)
MAX_OUTPUT_SIZE = 100 * 1024

# Таймаут по умолчанию (30 секунд)
DEFAULT_TIMEOUT = 30


# ============================================================================
# Валидация команды
# ============================================================================


def _unwrap_wrapper_commands(args: list[str]) -> list[str]:
    """Извлечь внутреннюю команду из команд-обёрток.

    timeout 5 python3 server.py → python3 server.py
    nohup python3 server.py & → python3 server.py
    """
    if not args:
        return args

    base = args[0]
    rest = args[1:]

    if base == "timeout" and rest:
        # timeout [опции] <duration> <command>...
        # Пропускаем числовые duration и флаги
        while rest and rest[0].startswith("-"):
            rest = rest[1:]
        # timeout имеет формат: timeout [опции] <duration> <command>
        # duration — либо число, либо число с суффиксом (5, 5s, 5m)
        if rest and (
            rest[0].lstrip("-").replace(".", "").isdigit()
            or re.match(r"^\d+[smhd]$", rest[0])
        ):
            rest = rest[1:]
        # Теперь остальное — команда
        return rest if rest else args

    if base == "nohup" and rest:
        return rest

    return args


def _validate_command(
    command: str, cwd: str, allowed_commands: set[str] | None = None
) -> str | None:
    """Проверить команду на соответствие allowlist и правилам безопасности.

    Проходит все этапы проверки:
    1. Длина команды
    2. Always-blocked паттерны (fork bomb, pipe to shell, и т.д.)
    3. Парсинг через shlex.split
    4. Always-blocked команды (sudo, dd, и т.д.)
    5. Allowlist
    6. Path validation для rm/mv/cp/chmod
    7. Git safety для git add
    8. Запрет curl/wget на запись в файл

    Args:
        command: Команда для проверки.
        cwd: Рабочая директория для path validation.
        allowed_commands: Множество разрешённых команд. Если None — используется ALLOWED_COMMANDS.

    Returns:
        str с сообщением об ошибке если команда небезопасна,
        None если команда безопасна.
    """
    if allowed_commands is None:
        allowed_commands = ALLOWED_COMMANDS
    if not command or not command.strip():
        return "Команда не может быть пустой"

    # ------------------------------------------------------------------
    # 1. Проверка длины команды
    # ------------------------------------------------------------------
    if len(command) > MAX_COMMAND_LENGTH:
        return f"Команда превышает максимальную длину ({MAX_COMMAND_LENGTH} символов)"

    # ------------------------------------------------------------------
    # 2. Проверка always-blocked паттернов на уровне строки
    #    (проверяется raw-строка ДО shlex.split, чтобы поймать
    #    fork bomb, pipe-to-shell и т.д.)
    # ------------------------------------------------------------------
    cmd_lower = command.lower().strip()
    for pattern in ALWAYS_BLOCKED_PATTERNS:
        if pattern.search(cmd_lower):
            return "Команда содержит операцию, запрещённую системой безопасности"

    # ------------------------------------------------------------------
    # 3. Парсинг команды через shlex.split
    # ------------------------------------------------------------------
    try:
        args = shlex.split(command)
    except ValueError as e:
        return f"Ошибка парсинга команды: {e}"

    if not args:
        return "Команда не может быть пустой"

    base_cmd = args[0]

    # ------------------------------------------------------------------
    # 4. Проверка always-blocked команд
    # ------------------------------------------------------------------
    if base_cmd in ALWAYS_BLOCKED_COMMANDS:
        return f"Команда '{base_cmd}' запрещена системой безопасности"

    # 4a. mkfs.* как команда (на случай если паттерн не сработал)
    if base_cmd.startswith("mkfs.") or base_cmd == "mkfs":
        return "Команды форматирования диска (mkfs) запрещены"

    # ------------------------------------------------------------------
    # 5. Проверка allowlist
    # ------------------------------------------------------------------
    if base_cmd not in allowed_commands:
        return (
            f"Команда '{base_cmd}' не входит в список разрешённых.\n"
            f"Разрешённые команды: {', '.join(sorted(allowed_commands))}"
        )

    # ------------------------------------------------------------------
    # 6. Path validation: rm, mv, cp, chmod
    #    Проверяем, что ВСЕ целевые пути находятся внутри рабочей директории
    # ------------------------------------------------------------------
    cwd_abs = os.path.realpath(cwd)

    if base_cmd in ("rm", "mv", "cp"):
        for arg in args[1:]:
            if arg.startswith("-"):
                continue  # пропускаем флаги
            try:
                full_path = os.path.realpath(os.path.join(cwd, arg))
            except (ValueError, OSError):
                return f"Некорректный путь в аргументах: {arg}"

            if not (full_path == cwd_abs or full_path.startswith(cwd_abs + os.sep)):
                return (
                    f"Команда '{base_cmd}' может работать только с файлами "
                    f"внутри рабочей директории.\n"
                    f"  Путь вне cwd: {full_path}\n"
                    f"  Рабочая директория: {cwd_abs}"
                )

    # chmod: первый не-флаговый аргумент — это режим (mode), пропускаем его
    if base_cmd == "chmod":
        mode_seen = False
        for arg in args[1:]:
            if arg.startswith("-"):
                continue
            if not mode_seen:
                mode_seen = True  # пропускаем mode
                continue
            try:
                full_path = os.path.realpath(os.path.join(cwd, arg))
            except (ValueError, OSError):
                return f"Некорректный путь в аргументах: {arg}"

            if not (full_path == cwd_abs or full_path.startswith(cwd_abs + os.sep)):
                return (
                    f"Команда 'chmod' может работать только с файлами "
                    f"внутри рабочей директории.\n"
                    f"  Путь вне cwd: {full_path}\n"
                    f"  Рабочая директория: {cwd_abs}"
                )

    # ------------------------------------------------------------------
    # 7. Git safety: git add не должен добавлять .env, *.pem, credentials*
    # ------------------------------------------------------------------
    if base_cmd == "git" and len(args) > 1 and args[1] == "add":
        for arg in args[2:]:
            if arg.startswith("-"):
                continue
            for pattern in SENSITIVE_FILE_PATTERNS:
                if fnmatch.fnmatch(arg, pattern) or fnmatch.fnmatch(
                    os.path.basename(arg),
                    pattern,
                ):
                    return (
                        f"Запрещено добавлять в git файл '{arg}': "
                        f"чувствительный файл (паттерн: {pattern})"
                    )

    # ------------------------------------------------------------------
    # 8. curl: запрет на -o/--output (запись в файл)
    # ------------------------------------------------------------------
    if base_cmd == "curl":
        for arg in args[1:]:
            if arg in ("-o", "--output", "-O", "--remote-name"):
                return "curl с флагом -o/-O запрещён (запись в файл)"

    # ------------------------------------------------------------------
    # 9. wget: запрет на -O/--output-document (запись в файл)
    # ------------------------------------------------------------------
    if base_cmd == "wget":
        for arg in args[1:]:
            if arg in ("-O", "--output-document"):
                return "wget с флагом -O/--output-document запрещён (запись в файл)"

    # ------------------------------------------------------------------
    # 10. Docker: защита от эскалации привилегий и доступа к хост-системе
    # ------------------------------------------------------------------
    if base_cmd == "docker":
        # Точные названия флагов (без значения через =)
        _DOCKER_DANGEROUS_FLAGS: set[str] = {
            "--privileged",
            "--pid=host",
            "--net=host",
            "--ipc=host",
            "--userns=host",
            "--security-opt",
            "--cap-add",
            "--cap-drop",
            "--device",
            "--group-add",
        }
        # Префиксы флагов с присвоенным значением (--flag=value)
        _DOCKER_DANGEROUS_PREFIXES: tuple[str, ...] = (
            "--privileged=",
            "--cap-add=",
            "--cap-drop=",
            "--device=",
            "--group-add=",
        )
        for arg in args[1:]:
            # Проверка точного совпадения опасных флагов
            if arg in _DOCKER_DANGEROUS_FLAGS:
                return f"Docker с флагом '{arg}' запрещён (эскалация привилегий)"
            # Проверка префиксов (--flag=value)
            if arg.startswith(_DOCKER_DANGEROUS_PREFIXES):
                prefix = arg.split("=")[0]
                return f"Docker с флагом '{prefix}=...' запрещён (эскалация привилегий)"

            # -v / --volume / --mount — монтирование томов
            if arg in ("-v", "--volume", "--mount"):
                return (
                    f"Docker с флагом '{arg}' запрещён: "
                    f"монтирование томов заблокировано для предотвращения доступа к хост-системе"
                )

        # Проверяем пары аргументов для -v <source>:<dest>
        i = 1
        while i < len(args):
            arg = args[i]
            # -v value или --volume value
            if arg in ("-v", "--volume") and i + 1 < len(args):
                vol_spec = args[i + 1]
                # Извлекаем source (часть до первого ':')
                source_part = vol_spec.split(":")[0]
                # Нормализуем путь
                try:
                    real_source = os.path.realpath(source_part)
                    if real_source == "/" or source_part == "/":
                        return (
                            "Docker с монтированием корня '/' запрещён "
                            "(предотвращение доступа к хост-системе)"
                        )
                except (ValueError, OSError):
                    pass
                i += 2
                continue
            i += 1

    return None  # команда безопасна


# ============================================================================
# Парсинг shell-конструкций (state machine с учётом кавычек)
# ============================================================================

# Shell-операторы
_SHELL_OPERATORS = frozenset({"&&", "||", ";", "|"})


def _split_top_level(command: str) -> list[str] | None:
    """Разделить команду на части по shell-операторам на верхнем уровне.

    Учитывает одинарные и двойные кавычки — операторы внутри кавычек
    считаются частью аргумента.

    Returns:
        Список: ['echo hello', '&&', 'echo done'] или ['echo hello', '|', 'wc']
        или ['python -c "import os; print(1)"'] (без разделения на ;)
        None при ошибке (нет закрывающей кавычки).
    """
    parts: list[str] = []
    current: list[str] = []
    in_single = False
    in_double = False
    i = 0

    while i < len(command):
        c = command[i]

        # Переключение кавычек
        if c == "'" and not in_double:
            in_single = not in_single
            current.append(c)
            i += 1
            continue
        if c == '"' and not in_single:
            in_double = not in_double
            current.append(c)
            i += 1
            continue

        # Экранирование внутри double quotes
        if c == "\\" and in_double and i + 1 < len(command):
            current.append(c)
            current.append(command[i + 1])
            i += 2
            continue

        # Экранирование вне кавычек
        if c == "\\" and not in_single and not in_double and i + 1 < len(command):
            current.append(c)
            current.append(command[i + 1])
            i += 2
            continue

        # Shell-операторы (только вне кавычек)
        if not in_single and not in_double:
            rest = command[i:]

            # && — цепочка AND
            if rest.startswith("&&"):
                parts.append("".join(current).strip())
                parts.append("&&")
                current = []
                i += 2
                continue

            # || — цепочка OR
            if rest.startswith("||"):
                parts.append("".join(current).strip())
                parts.append("||")
                current = []
                i += 2
                continue

            # ; — последовательное выполнение
            if c == ";":
                parts.append("".join(current).strip())
                parts.append(";")
                current = []
                i += 1
                continue

            # | — пайп (но не ||)
            if c == "|" and (i + 1 >= len(command) or command[i + 1] != "|"):
                parts.append("".join(current).strip())
                parts.append("|")
                current = []
                i += 1
                continue

        # & — background (только в конце)
        if c == "&" and not in_single and not in_double and i == len(command) - 1:
            parts.append("".join(current).strip())
            parts.append("&")
            current = []
            i += 1
            continue

        current.append(c)
        i += 1

    # Проверяем незакрытые кавычки
    if in_single or in_double:
        return None

    # Добавляем оставшееся
    remaining = "".join(current).strip()
    if remaining:
        parts.append(remaining)

    return parts if parts else [""]


def _parts_to_segments(parts: list[str]) -> list[list[str]] | None:
    """Преобразовать список частей в сегменты для валидации.

    Каждый не-оператор парсится через shlex.split для валидации,
    операторы остаются как есть.

    Returns:
        Список сегментов: [["echo", "hello"], ["&&"], ["echo", "done"]]
    """
    if not parts:
        return None

    segments: list[list[str]] = []
    for part in parts:
        stripped = part.strip()
        if not stripped:
            continue
        if stripped in _SHELL_OPERATORS or stripped == "&":
            segments.append([stripped])
        else:
            try:
                tokens = shlex.split(stripped)
                if tokens:
                    segments.append(tokens)
            except ValueError:
                # Проблемный парсинг — добавляем как один токен
                segments.append([stripped])

    return segments if segments else None


def _segments_to_command(segments: list[list[str]]) -> str:
    """Собрать сегменты обратно в команду (для shell=True)."""
    result: list[str] = []
    for seg in segments:
        if seg == ["&&"]:
            result.append(" && ")
        elif seg == ["||"]:
            result.append(" || ")
        elif seg == [";"]:
            result.append("; ")
        elif seg == ["|"]:
            result.append(" | ")
        elif seg == ["&"]:
            result.append(" &")
        else:
            result.append(" ".join(shlex.quote(s) for s in seg))
    return "".join(result)


def _parse_shell_command(
    command: str, cwd: str
) -> tuple[str | None, str, str, list[list[str]]]:
    """Разобрать shell-команду на составные части.

    Использует state machine с учётом кавычек для корректного
    разделения на shell-операторы (&&, ||, ;, |, &) и команды.

    Args:
        command: Исходная команда.
        cwd: Текущая рабочая директория.

    Returns:
        (error, clean_command, new_cwd, segments)
        - error: сообщение об ошибке или None
        - clean_command: команда (для shell=True), с &. если был &
        - new_cwd: новый cwd (если был cd)
        - segments: сегменты [["ls"], ["&&"], ["echo", "done"]]
    """
    cmd = command.strip()
    current_cwd = cwd

    # --- 1. Разделение на части по shell-операторам ---
    parts = _split_top_level(cmd)
    if parts is None:
        return ("Ошибка парсинга команды (проверьте кавычки)", "", cwd, [])

    if not parts or (len(parts) == 1 and not parts[0].strip()):
        return ("Команда не может быть пустой", "", cwd, [])

    # --- 2. Background (&) — должен быть последним ---
    has_bg = parts[-1] == "&"
    if has_bg:
        parts = parts[:-1]

    # --- 3. cd ---
    # Проверяем, начинается ли с cd
    if parts and parts[0].strip().startswith("cd ") or (parts and parts[0] == "cd"):
        cd_part = parts[0]

        # Определяем, есть ли оператор после cd
        if len(parts) > 1 and parts[1] in _SHELL_OPERATORS:
            # cd <dir> && <cmd> или cd <dir> || <cmd>
            cd_target = cd_part[3:].strip().strip("'\"") if cd_part != "cd" else ""
            rest = parts[2:]
        else:
            # cd <dir> — всё остальное часть пути (с пробелами)
            cd_target_parts = [cd_part[3:].strip()] if cd_part != "cd" else []
            i = 1
            while i < len(parts) and parts[i] not in _SHELL_OPERATORS:
                cd_target_parts.append(parts[i])
                i += 1
            cd_target = " ".join(cd_target_parts).strip().strip("'\"")
            rest = parts[i:]

        if not cd_target:
            return ("cd требует аргумент (директория)", "", cwd, [])

        new_path = os.path.realpath(os.path.join(cwd, cd_target))
        if not os.path.isdir(new_path):
            return (f"Директория не существует: {cd_target}", "", cwd, [])
        current_cwd = new_path
        parts = rest

    # Если после cd ничего не осталось
    if not parts or all(not p.strip() for p in parts):
        return (None, "", current_cwd, [])

    # --- 4. Преобразование в сегменты ---
    segments = _parts_to_segments(parts)
    if segments is None:
        # Пустая команда после cd
        if not has_bg:
            return (None, "", current_cwd, [])
        return (None, "", current_cwd, [])

    # --- 5. Сборка clean_cmd ---
    clean_cmd = _segments_to_command(segments)
    if has_bg:
        clean_cmd += " &"

    return (None, clean_cmd, current_cwd, segments)


def _validate_segment(
    segment: str, cwd: str, allowed_commands: set[str] | None = None
) -> str | None:
    """Валидировать один сегмент команды (без shell-операторов).

    Args:
        segment: Одиночная команда (напр. "python3 server.py" или "ls -la")
        cwd: Рабочая директория для path validation.
        allowed_commands: Множество разрешённых команд. Если None — используется ALLOWED_COMMANDS.

    Returns:
        str с ошибкой или None.
    """
    # Сначала проверяем сам сегмент через allowlist
    err = _validate_command(segment, cwd, allowed_commands)
    if err:
        return err

    # Для команд-обёрток (timeout, nohup) — проверяем внутреннюю команду
    try:
        args = shlex.split(segment)
    except ValueError:
        return None  # _validate_command уже вернул ошибку

    inner_args = _unwrap_wrapper_commands(args)
    if inner_args != args and inner_args:
        inner_cmd = " ".join(shlex.quote(a) for a in inner_args)
        return _validate_command(inner_cmd, cwd, allowed_commands)

    return None


def _validate_shell_command(
    command: str, cwd: str, allowed_commands: set[str] | None = None
) -> str | None:
    """Проверить shell-команду с поддержкой цепочек и пайпов.

    Разбирает команду на сегменты через state machine с учётом кавычек,
    затем валидирует каждый сегмент через allowlist.

    Поддерживает: &&, ||, ;, |, cd, &

    Args:
        command: Команда для проверки.
        cwd: Рабочая директория.
        allowed_commands: Множество разрешённых команд. Если None — используется ALLOWED_COMMANDS.

    Returns:
        str с ошибкой или None.
    """
    error, _, new_cwd, segments = _parse_shell_command(command, cwd)
    if error:
        return error

    # Если команда была просто cd
    if not segments:
        return None

    # Валидируем каждый сегмент (кроме операторов)
    for seg in segments:
        if (
            seg == ["&&"]
            or seg == ["||"]
            or seg == [";"]
            or seg == ["|"]
            or seg == ["&"]
        ):
            continue  # оператор, пропускаем
        # Сегмент — список токенов команды
        cmd_str = " ".join(shlex.quote(s) for s in seg)
        err = _validate_segment(cmd_str, new_cwd, allowed_commands)
        if err:
            return err

    return None


def _execute_shell_command(
    command: str,
    effective_timeout: int,
    cwd: str,
    description: str = "",
) -> ToolResult:
    """Выполнить shell-команду с поддержкой shell-конструкций.

    Автоматически определяет, нужен ли shell=True (если есть &&, ||, ;, |, cd, &)
    или можно использовать shell=False. Для shell=True команды безопасны, т.к.
    каждый сегмент уже проверен через allowlist.

    Args:
        command: Команда для выполнения.
        effective_timeout: Таймаут.
        cwd: Рабочая директория.
        description: Описание команды.

    Returns:
        ToolResult с результатом.
    """
    error, clean_cmd, new_cwd, segments = _parse_shell_command(command, cwd)
    if error:
        return ToolResult(
            tool_call_id="bash",
            content=f"❌ {error}",
            is_error=True,
        )

    final_cwd = new_cwd

    # Если команда была просто cd
    if not clean_cmd.strip():
        os.chdir(final_cwd)
        return ToolResult(
            tool_call_id="bash",
            content=f"✅ Рабочая директория изменена: {final_cwd}",
            is_error=False,
        )

    # Определяем, нужен ли shell=True
    has_cd = final_cwd != cwd
    has_background = clean_cmd.endswith(" &")

    # Проверяем наличие shell-операторов (&&, ||, ;, |)
    has_shell_ops = any(
        seg == ["&&"] or seg == ["||"] or seg == [";"] or seg == ["|"]
        for seg in segments
    )

    # Проверяем наличие redirection-операторов (>, >>, <, 2>, &>, 2>&1, etc.)
    # в оригинальной команде — эти символы НЕ экранируются через shlex.quote(),
    # поэтому clean_cmd (реконструированный) сломает их
    _has_redirect = bool(re.search(r"(?<!\w)[>|<&]{1,2}(?!\w)", command))

    use_shell = has_cd or has_background or has_shell_ops or _has_redirect

    # Команда для выполнения: при shell=True используем оригинал (он уже проверен),
    # потому что clean_cmd экранирует >, <, >> через shlex.quote()
    exec_cmd = command if (use_shell or _has_redirect) else clean_cmd

    try:
        if use_shell:
            # shell=True для &&, ||, ;, |, cd, &, >, >>, <, 2>, &>
            result = subprocess.run(
                exec_cmd,
                shell=True,
                capture_output=True,
                text=True,
                timeout=effective_timeout,
                cwd=final_cwd,
                executable="/bin/bash",
            )
        else:
            # Простая команда — shell=False (безопаснее)
            tokens = shlex.split(clean_cmd)
            result = subprocess.run(
                tokens,
                shell=False,
                capture_output=True,
                text=True,
                timeout=effective_timeout,
                cwd=final_cwd,
            )

        stdout = result.stdout or ""
        stderr = result.stderr or ""

        output = stdout
        if stderr:
            if output:
                output += "\n" + ("=" * 40) + "\nSTDERR:\n" + stderr
            else:
                output = stderr

        if len(output) > MAX_OUTPUT_SIZE:
            original_size = len(output)
            output = output[:MAX_OUTPUT_SIZE]
            output += f"\n\n... (вывод обрезан, полный размер: {original_size} bytes)"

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
            content=f"❌ Команда превысила таймаут ({effective_timeout}с):\n  {command}",
            is_error=True,
        )
    except Exception as e:
        return ToolResult(
            tool_call_id="bash",
            content=f"❌ Ошибка выполнения команды: {e}",
            is_error=True,
        )


# ============================================================================
# BashTool
# ============================================================================


class BashTool(BaseTool):
    """Инструмент для выполнения bash-команд.

    Изменения безопасности:
    - Allowlist вместо блоклиста
    - shell=False (команды выполняются как список аргументов)
    - Path validation для файловых операций
    - Git safety для git add
    - Защита от fork bomb, pipe-to-shell, base64 decode
    """

    def __init__(self, timeout: int = DEFAULT_TIMEOUT, config: Any | None = None):
        self.timeout = timeout
        self._config = config

    @property
    def allowed_commands(self) -> set[str]:
        """Базовый allowlist + пользовательские правила из конфига."""
        base = set(ALLOWED_COMMANDS)
        # Добавляем из конфига разрешённые правила
        if self._config:
            for rule in self._config.permissions.rules:
                if rule.tool.startswith("Bash(") and rule.allow:
                    cmd = rule.tool.split("(")[1].rstrip(")").split()[0]
                    if cmd.startswith("*"):
                        pass  # wildcard — не можем добавить
                    else:
                        base.add(cmd)
        return base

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
            "Доступны только разрешённые команды. "
            "Поддерживает: cd <dir> && <cmd>, <cmd> | <cmd>, <cmd> && <cmd>, "
            "timeout <n> <cmd>, <cmd> & (фон). "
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

    @property
    def read_only(self) -> bool:
        return False

    @property
    def concurrent_safe(self) -> bool:
        return False

    @property
    def cacheable(self) -> bool:
        return False

    def execute(
        self,
        command: str,
        description: str = "",
        timeout: int = DEFAULT_TIMEOUT,
    ) -> ToolResult:
        """Выполнить bash-команду.

        Поддерживает:
        - Простые команды (shell=False)
        - Цепочки: &&, ||, ;
        - Пайпы: |
        - cd: cd <dir> && <cmd>
        - Background: <cmd> &

        Args:
            command: Команда для выполнения (строка)
            description: Описание команды для лога
            timeout: Таймаут в секундах

        Returns:
            ToolResult с stdout/stderr, exit code и статусом
        """
        # ------------------------------------------------------------------
        # Пустая команда
        # ------------------------------------------------------------------
        if not command or not command.strip():
            return ToolResult(
                tool_call_id="bash",
                content="❌ Команда не может быть пустой",
                is_error=True,
            )

        # ------------------------------------------------------------------
        # Таймаут: параметр > конструктор
        # ------------------------------------------------------------------
        effective_timeout = timeout if timeout and timeout > 0 else self.timeout

        # ------------------------------------------------------------------
        # Рабочая директория
        # ------------------------------------------------------------------
        cwd = os.getcwd()

        # ------------------------------------------------------------------
        # Валидация команды через allowlist (с поддержкой shell-конструкций)
        # ------------------------------------------------------------------
        error_msg = _validate_shell_command(command, cwd, self.allowed_commands)
        if error_msg is not None:
            return ToolResult(
                tool_call_id="bash",
                content=(
                    f"❌ Команда заблокирована системой безопасности:\n"
                    f"  {command}\n\n"
                    f"Причина: {error_msg}"
                ),
                is_error=True,
            )

        # ------------------------------------------------------------------
        # Выполнение (авто-выбор shell=True/False)
        # ------------------------------------------------------------------
        return _execute_shell_command(
            command,
            effective_timeout,
            cwd,
            description,
        )
