"""Skill executor — выполнение скиллов.

Поддерживает два режима:
- inline: промпт скилла добавляется как user message + AgentLoop
- fork: создаётся отдельный sub-agent с новой историей сообщений
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from my_code_python.agent import AgentLoop
from my_code_python.llm import LLMMessage
from my_code_python.skill.loader import SkillDef, substitute_arguments

if TYPE_CHECKING:
    from my_code_python.tools import ToolRegistry

logger = logging.getLogger(__name__)

# Системный промпт для fork-режима
_FORK_SYSTEM_PROMPT = """Ты — ассистент, выполняющий специализированную задачу.
Следуй инструкциям скилла точно и предоставь результат.
Не вызывай инструменты без необходимости.
Когда задача выполнена — напиши краткий отчёт о результате."""


class SkillExecutor:
    """Выполняет скиллы в inline или fork режиме."""

    def __init__(
        self,
        provider: Any,
        tool_registry: ToolRegistry,
        ui: Any,
    ) -> None:
        """
        Args:
            provider: LLM-провайдер (BaseLLMProvider).
            tool_registry: Реестр инструментов.
            ui: UI-хендлер (UiHandler) для отображения.
        """
        self.provider = provider
        self.tool_registry = tool_registry
        self.ui = ui

    def execute_inline(
        self,
        skill: SkillDef,
        args_str: str,
        messages: list[LLMMessage],
    ) -> str:
        """Inline-выполнение скилла.

        Добавляет промпт скилла как user message и запускает AgentLoop.

        Args:
            skill: Скилл для выполнения.
            args_str: Аргументы от пользователя (строка).
            messages: История сообщений (будет пополнена).

        Returns:
            Текстовый ответ от LLM.
        """
        # Подставляем аргументы в промпт
        prompt = skill.prompt
        if args_str:
            prompt = substitute_arguments(
                prompt=prompt,
                args_str=args_str,
                arg_names=skill.arguments or [],
            )

        # Добавляем промпт скилла как user message
        skill_message = LLMMessage(
            role="user",
            content=(
                f"[Skill: {skill.name}]\n"
                f"{skill.description}\n\n"
                f"## Инструкция\n{prompt}\n\n"
                f"{'Аргументы: ' + args_str if args_str else ''}"
            ),
        )
        messages.append(skill_message)

        # Запускаем AgentLoop
        agent_loop = AgentLoop(
            provider=self.provider,
            tool_registry=self.tool_registry,
            on_tool_call=getattr(self.ui, "on_tool_call", None),
            on_tool_result=getattr(self.ui, "on_tool_result", None),
        )

        response = agent_loop.run(messages)

        if response and response.content:
            return response.content

        return "✅ Скилл выполнен."

    def execute_fork(
        self,
        skill: SkillDef,
        args_str: str,
        config: Any = None,  # noqa: ARG002
    ) -> str:
        """Fork-выполнение скилла (sub-agent).

        Создаёт новый AgentLoop с отдельной историей сообщений.
        Использует отдельный LLM-вызов, не смешивая с основной историей.

        Args:
            skill: Скилл для выполнения.
            args_str: Аргументы от пользователя (строка).
            config: Конфигурация (для создания нового провайдера).

        Returns:
            Текстовый ответ от sub-agent.
        """
        # Подставляем аргументы в промпт
        prompt = skill.prompt
        if args_str:
            prompt = substitute_arguments(
                prompt=prompt,
                args_str=args_str,
                arg_names=skill.arguments or [],
            )

        # Создаём отдельную историю сообщений для fork
        fork_messages: list[LLMMessage] = [
            LLMMessage(
                role="system",
                content=_FORK_SYSTEM_PROMPT,
            ),
            LLMMessage(
                role="user",
                content=(
                    f"## Скилл: {skill.name}\n"
                    f"{skill.description}\n\n"
                    f"### Инструкция\n{prompt}\n\n"
                    f"### Ресурсы\n"
                    f"Доступные инструменты: {', '.join(skill.tools) if skill.tools else 'все'}\n"
                    f"{'Аргументы: ' + args_str if args_str else ''}\n\n"
                    f"Выполни задачу и предоставь результат."
                ),
            ),
        ]

        # Создаём fork AgentLoop
        fork_loop = AgentLoop(
            provider=self.provider,
            tool_registry=self.tool_registry,
        )

        response = fork_loop.run(fork_messages)

        if response and response.content:
            return response.content

        return "✅ Fork-скилл выполнен."
