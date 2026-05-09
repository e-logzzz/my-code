"""Agent Loop — основной цикл взаимодействия LLM с инструментами.

Алгоритм:
1. Отправить сообщение пользователя + историю + инструменты в LLM
2. Если LLM вернула текст — показать пользователю, завершить
3. Если LLM вернула tool_calls — выполнить их, добавить результаты в историю
4. Повторить шаг 1 (максимум 20 раундов)
"""

from __future__ import annotations

from typing import Callable

from my_code.llm.base import BaseLLMProvider, LLMMessage, LLMResponse
from my_code.tools import ToolCall, ToolRegistry, ToolResult

# Максимальное количество раундов tool calling
MAX_TOOL_ROUNDS = 20

# Максимальное количество инструментов за один раунд
MAX_TOOLS_PER_ROUND = 5


class AgentLoop:
    """Цикл агента: LLM → инструменты → LLM → ... → ответ."""

    def __init__(
        self,
        provider: BaseLLMProvider,
        tool_registry: ToolRegistry,
        on_tool_call: Callable[[ToolCall], None] | None = None,
        on_tool_result: Callable[[ToolResult], None] | None = None,
    ):
        """
        Args:
            provider: LLM провайдер
            tool_registry: Реестр инструментов
            on_tool_call: Коллбэк при вызове инструмента (для UI)
            on_tool_result: Коллбэк при получении результата (для UI)
        """
        self.provider = provider
        self.tool_registry = tool_registry
        self.on_tool_call = on_tool_call
        self.on_tool_result = on_tool_result

    def run(
        self,
        messages: list[LLMMessage],
        max_rounds: int = MAX_TOOL_ROUNDS,
    ) -> LLMResponse:
        """Запустить цикл агента.

        Args:
            messages: История сообщений (будет пополняться)
            max_rounds: Максимум раундов tool calling

        Returns:
            Финальный LLMResponse с текстовым ответом
        """
        tools = self.tool_registry.get_definitions()

        for _round in range(max_rounds):
            # 1. Отправляем запрос LLM
            response = self.provider.chat(
                messages=messages,
                tools=tools if tools else None,
            )

            # Проверка: провайдер может вернуть None или пустой ответ
            if not response:
                return LLMResponse(
                    content="❌ Модель не вернула ответ. Попробуй другой провайдер или модель.",
                    model=self.provider.model,
                    provider=self.provider.name,
                )

            if not response.content and not response.has_tool_calls:
                # Модель вернула пустой ответ без вызова инструментов.
                # Некоторые модели (qwen3.5:9b) могут вернуть пустой content.
                return LLMResponse(
                    content="✅ Готово. Что ещё нужно сделать?",
                    model=self.provider.model,
                    provider=self.provider.name,
                    usage=response.usage,
                )

            if response.has_tool_calls:
                # 2. Добавляем ответ с tool_calls в историю
                messages.append(LLMMessage(
                    role="assistant",
                    content=response.content,
                    tool_calls=response.tool_calls,
                ))

                # 3. Выполняем инструменты (не более MAX_TOOLS_PER_ROUND)
                tool_calls_to_run = response.tool_calls[:MAX_TOOLS_PER_ROUND]
                total_tc = len(response.tool_calls)
                if total_tc > MAX_TOOLS_PER_ROUND:
                    # Уведомляем, что часть инструментов не будет выполнена
                    skipped = total_tc - MAX_TOOLS_PER_ROUND
                    warning_msg = (
                        f"⚠️ Модель вернула {total_tc} инструментов, "
                        f"но выполняется только {MAX_TOOLS_PER_ROUND}. "
                        f"Пропущено: {skipped}."
                    )
                    messages.append(LLMMessage(
                        role="tool",
                        content=warning_msg,
                        tool_call_id="system",
                        name="system",
                    ))

                for tc in tool_calls_to_run:
                    if self.on_tool_call:
                        self.on_tool_call(tc)

                    result = self.tool_registry.execute(tc)

                    if self.on_tool_result:
                        self.on_tool_result(result)

                    # 4. Добавляем результат в историю
                    messages.append(LLMMessage(
                        role="tool",
                        content=result.content,
                        tool_call_id=result.tool_call_id,
                        name=tc.function.name if tc.function else None,
                    ))

                # 5. Продолжаем цикл
                continue
            else:
                # LLM дала текстовый ответ — завершаем
                return response

        # Превышен лимит раундов
        return LLMResponse(
            content="❌ Превышен лимит раундов tool calling. "
                    "Попробуй упростить задачу или разбить её на шаги.",
            model=self.provider.model,
            provider=self.provider.name,
        )
