"""Permission system: 3 режима + PermissionRequest диалоги.

Режимы:
- auto: разрешено всё, кроме write/edit/bash (их спрашиваем)
- accept-all: всё разрешено (как текущий BUILD)
- manual: каждое действие спрашиваем
- plan: только read-only + запись в plan file
"""

from __future__ import annotations
from enum import Enum
from typing import Optional, Callable
from dataclasses import dataclass
import os
import logging
import fnmatch

logger = logging.getLogger(__name__)

PROTECTED_DIRS: list[str] = [
    ".git", "node_modules", "__pycache__", ".venv", "venv",
    ".env", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    ".egg-info", "dist", "build",
]


class PermissionMode(str, Enum):
    AUTO = "auto"
    ACCEPT_ALL = "accept-all"
    MANUAL = "manual"
    PLAN = "plan"

class PermissionDecision(str, Enum):
    ALLOW = "allow"
    DENY = "deny"
    PROMPT = "prompt"  # спросить пользователя

@dataclass
class PermissionRule:
    """Правило разрешения с поддержкой wildcard-матчинга.

    Атрибуты:
        pattern: человекопонятное описание правила (например, "write:*.py")
        allow: True = разрешает, False = запрещает
        tool_pattern: fnmatch-шаблон для имени инструмента
        param_pattern: опциональный fnmatch-шаблон для значений параметров
    """

    pattern: str
    allow: bool
    tool_pattern: str
    param_pattern: str | None = None

    def matches(self, tool_name: str, params: dict) -> bool:
        """Проверить, подходит ли правило под данный вызов инструмента.

        Сначала проверяется tool_pattern через fnmatch.
        Если задан param_pattern — проверяется хотя бы одно значение параметра.
        """
        if not fnmatch.fnmatch(tool_name, self.tool_pattern):
            return False
        if self.param_pattern is not None:
            for key, value in params.items():
                if fnmatch.fnmatch(str(value), self.param_pattern):
                    return True
            return False
        return True


class PermissionRequest:
    """Запрос разрешения пользователю."""
    def __init__(self, tool_name: str, description: str):
        self.tool_name = tool_name
        self.description = description
        self.granted: Optional[bool] = None  # None = ещё не ответили
    
    def approve(self) -> None:
        self.granted = True
    
    def deny(self) -> None:
        self.granted = False

class PermissionChecker:
    """Проверка разрешений с 3 режимами.
    
    Заменяет старый permission_mode из ToolRegistry.
    """
    
    def __init__(
        self,
        mode: PermissionMode = PermissionMode.AUTO,
        rules: list[PermissionRule] | None = None,
    ):
        self.mode = mode
        self.rules: list[PermissionRule] = rules or []
        self._prompt_callback: Optional[Callable[[PermissionRequest], None]] = None
    
    def set_prompt_callback(self, callback: Callable[[PermissionRequest], None]) -> None:
        """Установить callback для отображения диалога пользователю."""
        self._prompt_callback = callback
    
    def validate_input(self, tool_name: str, params: dict | None = None) -> list[str]:
        """Фаза 1: валидация входных данных инструмента по правилам безопасности.

        Проверяет:
        - Файловые пути не выходят за пределы проекта (нет ../)
        - Файловые пути не находятся в защищённых директориях
        - Bash-команды не содержат опасных паттернов
        - Параметры инструмента имеют корректные типы

        Возвращает:
            Список сообщений об ошибках валидации (пустой = валидно)
        """
        errors: list[str] = []
        params = params or {}

        # Проверка file_path параметров на выход за пределы проекта
        for key, value in params.items():
            if "path" in key.lower() or "file" in key.lower():
                if isinstance(value, str) and value.strip():
                    normalized = os.path.normpath(value)
                    # Проверка на попытку выхода за пределы (../)
                    if normalized.startswith("..") or "/.." in normalized:
                        errors.append(
                            f"Параметр '{key}' содержит '../' — выход за пределы проекта"
                        )
                    # Проверка на защищённые директории
                    for protected in PROTECTED_DIRS:
                        if f"/{protected}/" in f"/{normalized}/" or normalized == protected:
                            errors.append(
                                f"Параметр '{key}' указывает в защищённую директорию: {protected}"
                            )
                            break

        # Проверка bash-команд
        if tool_name == "bash":
            command = params.get("command", "")
            if not isinstance(command, str):
                errors.append("Параметр 'command' должен быть строкой")
            elif command.strip():
                dangerous = [
                    "sudo", "su ", "chmod 777", "chown", "dd if=",
                    "> /dev/", "mkfs.", "fdisk", "parted", ":(){",
                    "bash -c", "sh -c", "eval ", "`", "$(",
                ]
                for d in dangerous:
                    if d in command:
                        errors.append(
                            f"Bash-команда содержит опасный паттерн: {d!r}"
                        )
                        break

        # Проверка типов параметров для известных инструментов
        if tool_name == "write" or tool_name == "edit":
            file_path = params.get("file_path")
            if file_path is not None and not isinstance(file_path, str):
                errors.append("Параметр 'file_path' должен быть строкой")
            content = params.get("content")
            if content is not None and not isinstance(content, str):
                errors.append("Параметр 'content' должен быть строкой")

        if tool_name in ("read", "glob"):
            file_path = params.get("file_path")
            if file_path is not None and not isinstance(file_path, str):
                errors.append("Параметр 'file_path' должен быть строкой")
            pattern = params.get("pattern")
            if pattern is not None and not isinstance(pattern, str):
                errors.append("Параметр 'pattern' должен быть строкой")

        return errors

    def check_permissions(
        self, tool_name: str, tool_read_only: bool, params: dict | None = None
    ) -> PermissionDecision:
        """Фаза 2: проверка правил пользовательских разрешений.

        Шаги:
        1. Сначала проверяются deny_rules (wildcard fnmatch)
        2. Затем проверяются allow_rules (wildcard fnmatch)
        3. Затем применяется логика на основе режима (существующая логика check())

        deny_rules имеют приоритет над allow_rules.
        """
        params = params or {}

        # Шаг 1 и 2: применение правил (deny имеет приоритет)
        for rule in self.rules:
            if rule.matches(tool_name, params):
                if not rule.allow:
                    logger.debug(
                        "Правило-запрет сработало: %s (tool=%s, params=%s)",
                        rule.pattern, tool_name, params,
                    )
                    return PermissionDecision.DENY

        for rule in self.rules:
            if rule.matches(tool_name, params):
                if rule.allow:
                    logger.debug(
                        "Правило-разрешение сработало: %s (tool=%s, params=%s)",
                        rule.pattern, tool_name, params,
                    )
                    return PermissionDecision.ALLOW

        # Шаг 3: режимная логика (существующее поведение)
        return PermissionDecision.PROMPT

    def check(self, tool_name: str, tool_read_only: bool = False, 
              tool_params: dict | None = None, plan_file: str = "") -> PermissionDecision:
        """Двухфазная проверка разрешения на выполнение инструмента.

        Фаза 1 — validate_input: проверка входных данных на безопасность.
        Фаза 2 — check_permissions: проверка правил и режима.

        Для ACCEPT_ALL и MANUAL валидация пропускается (обратная совместимость).
        """
        tool_params = tool_params or {}

        # ACCEPT_ALL и MANUAL пропускают двухфазную проверку (обратная совместимость)
        if self.mode == PermissionMode.ACCEPT_ALL:
            return PermissionDecision.ALLOW
        
        if self.mode == PermissionMode.MANUAL:
            return PermissionDecision.PROMPT

        # Фаза 1: валидация входных данных (для PLAN и AUTO)
        validation_errors = self.validate_input(tool_name, tool_params)
        if validation_errors:
            for err in validation_errors:
                logger.warning("Валидация не пройдена: %s", err)
            return PermissionDecision.DENY

        # Фаза 2: проверка правил
        rule_decision = self.check_permissions(tool_name, tool_read_only, tool_params)
        if rule_decision != PermissionDecision.PROMPT:
            return rule_decision

        if self.mode == PermissionMode.PLAN:
            if tool_name in ("read", "glob", "grep", "think", "web_fetch", "docs_search"):
                return PermissionDecision.ALLOW
            if tool_name in ("write", "edit") and plan_file:
                target = (tool_params or {}).get("file_path", "")
                if target and os.path.normpath(target) == os.path.normpath(plan_file):
                    return PermissionDecision.ALLOW
                return PermissionDecision.DENY
            if tool_name == "bash":
                # Safe bash check
                cmd = (tool_params or {}).get("command", "")
                return self._check_safe_bash(cmd)
            return PermissionDecision.DENY
        
        # AUTO mode
        if tool_read_only:
            return PermissionDecision.ALLOW
        if tool_name == "bash":
            cmd = (tool_params or {}).get("command", "")
            return self._check_safe_bash(cmd)
        # write, edit, и другие мутирующие — спросить
        return PermissionDecision.PROMPT
    
    def _check_safe_bash(self, command: str) -> PermissionDecision:
        """Проверить, безопасна ли bash команда для auto режима."""
        if not command:
            return PermissionDecision.DENY
        
        stripped = command.strip()
        
        # Всегда опасные паттерны
        dangerous = ["sudo", "su ", "chmod 777", "chown", "dd if=", 
                     "> /dev/", "mkfs.", "fdisk", "parted", ":(){", 
                     "bash -c", "sh -c", "eval ", "`", "$("]
        for d in dangerous:
            if d in stripped:
                return PermissionDecision.PROMPT
        
        # Безопасные команды (read-only info)
        safe_prefixes = ["ls", "cat", "head", "tail", "echo", "pwd", "which",
                         "python --version", "node --version", "git status",
                         "git diff", "git log", "git branch", "pytest --collect-only",
                         "pip list", "npm list", "ruff", "uv run pytest"]
        # Если команда начинается с безопасного префикса — разрешить
        for prefix in safe_prefixes:
            if stripped.startswith(prefix):
                return PermissionDecision.ALLOW
        
        # Всё остальное — спросить
        return PermissionDecision.PROMPT
    
    def ask_user(self, tool_name: str, description: str) -> bool:
        """Запросить разрешение у пользователя через callback.
        
        Returns: True если разрешено, False если запрещено.
        """
        req = PermissionRequest(tool_name, description)
        if self._prompt_callback:
            self._prompt_callback(req)
        # Если callback не установлен — по умолчанию запрещаем
        return bool(req.granted)
