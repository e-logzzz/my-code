"""Base classes and data models for tool calling.

Архитектура:
- ToolCall/ToolResult — data models для передачи между LLM и инструментами
- ToolDefinition — JSON Schema для описания инструмента (передаётся LLM)
- BaseTool — базовый класс для всех инструментов
- ToolRegistry — реестр всех доступных инструментов, авто-форматирование, diff
- HookManager — выполнение shell-команд до/после инструментов
"""

from __future__ import annotations

import hashlib
import json
import logging
import shlex
import subprocess
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Callable

import fnmatch

from my_code.permissions import PermissionChecker, PermissionDecision

logger = logging.getLogger(__name__)


# ============================================================================
# Data Models
# ============================================================================


@dataclass
class ToolCallFunction:
    """Функция внутри tool_call."""

    name: str
    arguments: str  # JSON string — храним как строку, парсим при выполнении


@dataclass
class ToolCall:
    """Вызов инструмента от LLM."""

    id: str
    type: str = "function"
    function: ToolCallFunction | None = None

    @classmethod
    def from_openai(cls, data: dict) -> ToolCall:
        """Создать из формата OpenAI API tool_calls.

        Сохраняет arguments как JSON строку (raw из API).
        Парсинг в dict происходит при выполнении инструмента в ToolRegistry.execute.
        """
        func_data = data.get("function", {})
        raw_arguments = func_data.get("arguments", "{}")
        # Убедимся, что это строка
        if not isinstance(raw_arguments, str):
            raw_arguments = json.dumps(raw_arguments)

        call_id = data.get("id", "")
        if not call_id:
            call_id = f"call_{uuid.uuid4().hex[:12]}"

        return cls(
            id=call_id,
            type=data.get("type", "function"),
            function=ToolCallFunction(
                name=func_data.get("name", ""),
                arguments=raw_arguments,
            ),
        )


@dataclass
class ToolResult:
    """Результат выполнения инструмента."""

    tool_call_id: str
    content: str
    is_error: bool = False

    def to_tool_message(self) -> dict:
        """Преобразовать в формат сообщения для LLM (tool role)."""
        return {
            "role": "tool",
            "tool_call_id": self.tool_call_id,
            "content": self.content,
        }


@dataclass
class ToolDefinition:
    """Описание инструмента в формате JSON Schema (OpenAI-compatible)."""

    name: str
    description: str
    parameters: dict[str, Any]

    def to_openai_format(self) -> dict:
        """Преобразовать в формат OpenAI tools."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


# ============================================================================
# Base Tool
# ============================================================================


class BaseTool(ABC):
    """Базовый класс для всех инструментов."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Уникальное имя инструмента."""
        ...

    @property
    @abstractmethod
    def description(self) -> str:
        """Описание инструмента для LLM."""
        ...

    @property
    @abstractmethod
    def parameters(self) -> dict[str, Any]:
        """JSON Schema параметров инструмента."""
        ...

    def get_definition(self) -> ToolDefinition:
        """Получить полное определение инструмента."""
        return ToolDefinition(
            name=self.name,
            description=self.description,
            parameters=self.parameters,
        )

    @abstractmethod
    def execute(self, **kwargs) -> ToolResult:
        """Выполнить инструмент с переданными параметрами."""
        ...

    @property
    def read_only(self) -> bool:
        """True если инструмент не изменяет состояние файлов/системы."""
        return False

    @property
    def concurrent_safe(self) -> bool:
        """True если можно выполнять параллельно с другими concurrent_safe инструментами."""
        return False

    @property
    def cacheable(self) -> bool:
        """True если результат можно кэшировать (для read_only инструментов)."""
        return self.read_only


# ============================================================================
# Tool Registry
# ============================================================================


class ToolRegistry:
    """Реестр всех доступных инструментов.

    Позволяет:
    - Регистрировать инструменты
    - Получать их определения для LLM
    - Выполнять инструменты по имени
    - Авто-форматирование кода после write/edit
    - Отслеживание diff изменений
    """

    def __init__(self):
        self._tools: dict[str, BaseTool] = {}
        # Кэш результатов для cacheable (read-only) инструментов
        self._cache: dict[str, ToolResult] = {}
        self._cache_max_size: int = 64
        # Опциональные коллбэки для пост-процессинга
        self.on_before_execute: Callable[[ToolCall], None] | None = None
        """Вызывается перед выполнением инструмента (для snapshot)."""
        self.on_after_execute: Callable[[ToolCall, ToolResult], None] | None = None
        """Вызывается после выполнения (для форматирования/diff)."""
        # Permission checker (заменяет старый permission_mode)
        self.permission_checker: PermissionChecker | None = None
        """Проверка разрешений для инструментов."""
        # Hook manager
        self.hook_manager: HookManager | None = None
        """Менеджер хуков (shell-команды до/после инструментов)."""

    def register(self, tool: BaseTool) -> None:
        """Зарегистрировать инструмент."""
        if tool.name in self._tools:
            raise ValueError(f"Инструмент '{tool.name}' уже зарегистрирован")
        self._tools[tool.name] = tool

    def get(self, name: str) -> BaseTool | None:
        """Получить инструмент по имени."""
        return self._tools.get(name)

    def get_definitions(self) -> list[dict]:
        """Получить определения всех инструментов в OpenAI-формате."""
        return [
            tool.get_definition().to_openai_format() for tool in self._tools.values()
        ]

    def execute(self, tool_call: ToolCall) -> ToolResult:
        """Выполнить инструмент на основе ToolCall.

        Поддерживает хуки:
        - permission_checker: проверка разрешений (DENY/PROMPT/ALLOW)
        - on_before_execute: для снятия снепшотов (diff)
        - HookManager.run_pre: для shell-хуков перед инструментом
        - on_after_execute: для авто-форматирования и записи diff
        - HookManager.run_post: для shell-хуков после инструмента
        """
        if not tool_call.function:
            return ToolResult(
                tool_call_id=tool_call.id,
                content="❌ Ошибка: инструмент вызван без function",
                is_error=True,
            )

        tool = self.get(tool_call.function.name)
        if not tool:
            return ToolResult(
                tool_call_id=tool_call.id,
                content=f"❌ Неизвестный инструмент: {tool_call.function.name}. "
                f"Доступны: {', '.join(self._tools.keys())}",
                is_error=True,
            )

        # Парсим arguments из JSON строки в dict для передачи в execute
        try:
            parsed_args = json.loads(tool_call.function.arguments)
        except (json.JSONDecodeError, TypeError) as e:
            return ToolResult(
                tool_call_id=tool_call.id,
                content=f"❌ Ошибка парсинга arguments для {tool_call.function.name}: {e}",
                is_error=True,
            )

        if not isinstance(parsed_args, dict):
            return ToolResult(
                tool_call_id=tool_call.id,
                content=f"❌ Ошибка: arguments для {tool_call.function.name} должны быть JSON объектом",
                is_error=True,
            )

        # Cache check: для cacheable инструментов возвращаем кэшированный результат
        if tool.cacheable:
            cache_key = self._cache_key(tool_call.function.name, parsed_args)
            cached = self._cache.get(cache_key)
            if cached is not None:
                return cached

        # Permission check (через PermissionChecker)
        if self.permission_checker:
            decision = self.permission_checker.check(
                tool_name=tool_call.function.name,
                tool_read_only=tool.read_only,
                tool_params=parsed_args,
            )
            if decision == PermissionDecision.DENY:
                return ToolResult(
                    tool_call_id=tool_call.id,
                    content=f"⛔ Denied: {tool_call.function.name} не разрешён"
                    f" в текущем режиме ({self.permission_checker.mode.value})",
                    is_error=True,
                )
            elif decision == PermissionDecision.PROMPT:
                granted = self.permission_checker.ask_user(
                    tool_name=tool_call.function.name,
                    description=f"Run {tool_call.function.name}?",
                )
                if not granted:
                    return ToolResult(
                        tool_call_id=tool_call.id,
                        content=f"⛔ Denied by user: {tool_call.function.name}",
                        is_error=True,
                    )

        # HookManager: pre-hooks
        if self.hook_manager:
            try:
                hook_errors = self.hook_manager.run_pre(
                    tool_call.function.name,
                    parsed_args,
                )
                if hook_errors:
                    # Если есть блокирующие ошибки — прерываем
                    return ToolResult(
                        tool_call_id=tool_call.id,
                        content="⛔ Pre-hooks заблокировали выполнение:\n"
                        + "\n".join(hook_errors),
                        is_error=True,
                    )
            except Exception as e:
                logger.debug("HookManager.run_pre failed: %s", e)

        # Хук: перед выполнением (для snapshot файла)
        if self.on_before_execute:
            try:
                self.on_before_execute(tool_call)
            except Exception as e:
                logger.debug("on_before_execute hook failed: %s", e)

        # Выполняем инструмент
        try:
            result = tool.execute(**parsed_args)
        except Exception as e:
            result = ToolResult(
                tool_call_id=tool_call.id,
                content=f"❌ Ошибка при выполнении {tool_call.function.name}: {e}",
                is_error=True,
            )

        # Хук: после выполнения (для форматирования и diff)
        if self.on_after_execute and not result.is_error:
            try:
                self.on_after_execute(tool_call, result)
            except Exception as e:
                logger.debug("on_after_execute hook failed: %s", e)

        # HookManager: post-hooks
        if self.hook_manager and not result.is_error:
            try:
                self.hook_manager.run_post(tool_call.function.name, parsed_args, result)
            except Exception as e:
                logger.debug("HookManager.run_post failed: %s", e)

        # Кэширование результата для cacheable инструментов
        if tool.cacheable and not result.is_error:
            cache_key = self._cache_key(tool_call.function.name, parsed_args)
            self._cache[cache_key] = result
            # FIFO eviction: удаляем самый старый элемент при превышении лимита
            if len(self._cache) > self._cache_max_size:
                self._cache.pop(next(iter(self._cache)))

        # Инвалидация кэша после write/edit/bash (состояние файлов изменилось)
        if tool_call.function.name in ("write", "edit", "bash") and not result.is_error:
            self.invalidate_cache()

        return result

    @property
    def tool_names(self) -> list[str]:
        """Список имён всех зарегистрированных инструментов."""
        return list(self._tools.keys())

    @staticmethod
    def _cache_key(name: str, params: dict) -> str:
        """Сгенерировать ключ кэша для вызова инструмента.

        Использует SHA256 от (имя_инструмента + JSON_параметров).
        JSON сериализуется с sort_keys для детерминированности.
        """
        raw = json.dumps([name, params], sort_keys=True, default=str)
        return hashlib.sha256(raw.encode()).hexdigest()

    def invalidate_cache(self) -> None:
        """Полностью очистить кэш результатов.

        Вызывается после write/edit/bash, так как эти инструменты
        могут изменить содержимое файлов, которое кэшировали read/glob/grep.
        """
        self._cache.clear()
        logger.debug("ToolRegistry cache invalidated")


# ============================================================================
# Hook Manager
# ============================================================================


class HookManager:
    """Менеджер хуков — выполняет команды до/после инструментов.

    Хуки настраиваются в конфиге (HooksConfig) и позволяют выполнять
    произвольные shell-команды до или после вызова инструмента.
    """

    def __init__(self, config: Any) -> None:
        """Инициализация менеджера хуков.

        Args:
            config: HooksConfig с pre_tool_use и post_tool_use списками.
        """
        self.config = config

    def run_pre(self, tool_name: str, params: dict) -> list[str]:
        """Запустить pre-хуки. Возвращает список ошибок."""
        errors: list[str] = []
        for hook in self.config.pre_tool_use:
            if self._matches(hook.matcher, tool_name):
                cmd = self._format_command(hook.command, tool_name, params)
                err = self._execute(hook, cmd)
                if err:
                    errors.append(err)
                    if hook.blocking:
                        break
        return errors

    def run_post(self, tool_name: str, params: dict, result: ToolResult) -> None:
        """Запустить post-хуки."""
        for hook in self.config.post_tool_use:
            if self._matches(hook.matcher, tool_name):
                cmd = self._format_command(hook.command, tool_name, params)
                self._execute(hook, cmd)

    def _matches(self, pattern: str, tool_name: str) -> bool:
        """Проверить, подходит ли хуку инструмент."""
        for p in pattern.split("|"):
            p = p.strip().lower()
            if fnmatch.fnmatch(tool_name, p):
                return True
            if p == "edit" and tool_name in ("write", "edit"):
                return True
        return False

    def _format_command(self, command: str, tool_name: str, params: dict) -> str:
        """Подставить переменные в команду хука."""
        cmd = command
        cmd = cmd.replace("{tool}", tool_name)
        cmd = cmd.replace("{file_path}", params.get("file_path", ""))
        cmd = cmd.replace("{command}", params.get("command", ""))
        return cmd

    def _execute(self, hook: Any, command: str) -> str | None:
        """Выполнить команду хука (shell=False, список аргументов).

        Безопасность: команда выполняется как список аргументов через shell=False,
        что предотвращает shell-инъекции через параметры инструментов.
        """
        if not command.strip():
            return None
        try:
            args = shlex.split(command)
            if not args:
                return None
            result = subprocess.run(
                args,
                shell=False,
                capture_output=True,
                text=True,
                timeout=hook.timeout,
            )
            if result.returncode != 0:
                return f"Hook failed: {command}\n{result.stderr[:200]}"
        except subprocess.TimeoutExpired:
            return f"Hook timeout: {command}"
        except Exception as e:
            return f"Hook error: {e}"
        return None
