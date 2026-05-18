"""Base LLM provider interface."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Generator

if TYPE_CHECKING:
    from my_code.tools import ToolCall


@dataclass
class LLMResponse:
    """Ответ от LLM.

    Если модель вызвала инструменты — content может быть пустым,
    а tool_calls содержит список вызовов.
    Если модель ответила текстом — content непустой, tool_calls пуст.
    """

    content: str = ""
    model: str = ""
    provider: str = ""
    tool_calls: list[ToolCall] | None = None
    """Список вызовов инструментов от модели."""
    usage: dict | None = None
    """Информация о использовании токенов (prompt_tokens, completion_tokens, total_tokens)."""

    @property
    def has_tool_calls(self) -> bool:
        """Был ли вызван хотя бы один инструмент."""
        return bool(self.tool_calls)


@dataclass
class LLMMessage:
    """Сообщение в истории чата.

    Поддерживает все роли: system, user, assistant, tool.
    """

    role: str  # "system", "user", "assistant", "tool"
    content: str = ""
    tool_calls: list[ToolCall] | None = None
    """Вызовы инструментов (только для role='assistant')."""
    tool_call_id: str | None = None
    """ID вызова инструмента (только для role='tool')."""
    name: str | None = None
    """Имя инструмента (только для role='tool')."""


def _ensure_json_string(value: Any) -> str:
    """Преобразовать значение в JSON-строку, если это не строка.

    OpenAI API требует arguments как JSON string.
    После fix #1 ToolCallFunction.arguments уже строка, но на случай
    обратной совместимости обрабатываем оба варианта.
    """
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


class BaseLLMProvider(ABC):
    """Абстрактный базовый класс для LLM-провайдеров."""

    def __init__(self, model: str, **kwargs):
        self.model = model
        self.extra_kwargs = kwargs

    @abstractmethod
    def chat(
        self,
        messages: list[LLMMessage],
        tools: list[dict] | None = None,
        **kwargs,
    ) -> LLMResponse:
        """Отправить сообщения и получить ответ.

        Args:
            messages: История сообщений
            tools: Список определений инструментов в OpenAI-формате
            **kwargs: Дополнительные параметры (temperature, max_tokens, etc.)

        Returns:
            LLMResponse с content (текст) и/или tool_calls (вызовы инструментов)
        """
        ...

    @abstractmethod
    def count_tokens(self, text: str) -> int:
        """Подсчитать количество токенов в тексте (приблизительно)."""
        ...

    def chat_stream(
        self,
        messages: list[LLMMessage],
        tools: list[dict] | None = None,
        **kwargs,
    ) -> Generator[tuple[str, Any], None, None]:
        """Потоковый ответ LLM.

        Генерирует кортежи (event_type, data):
        - ("content", str) — очередной токен/фрагмент текста
        - ("tool_calls", list[ToolCall]) — готовые вызовы инструментов
        - ("done", LLMResponse) — завершение, финальный ответ

        По умолчанию использует не-потоковый chat() и выдаёт всё сразу.
        Переопределяется в провайдерах, поддерживающих streaming.
        """
        response = self.chat(messages=messages, tools=tools, **kwargs)
        if response and response.has_tool_calls:
            yield ("tool_calls", response.tool_calls)
        elif response:
            yield ("content", response.content)
        yield ("done", response if response else LLMResponse(content=""))

    def prepare_messages(self, messages: list[LLMMessage]) -> list[dict]:
        """Преобразовать LLMMessage в формат для API.

        Поддерживает:
        - system/user/assistant — базовые роли
        - assistant с tool_calls — вызовы инструментов
        - tool — результаты инструментов
        """
        result = []
        for msg in messages:
            entry: dict[str, Any] = {"role": msg.role}

            if msg.role == "tool":
                entry["content"] = msg.content
                entry["tool_call_id"] = msg.tool_call_id or ""
            elif msg.role == "assistant" and msg.tool_calls:
                # Для assistant с tool_calls: content может быть строкой или отсутствовать
                # Некоторые API (Ollama/GLM) не принимают content: null
                msg_dict: dict[str, Any] = {
                    "role": "assistant",
                    "content": msg.content or "",
                }
                tool_calls_data = []
                for tc in msg.tool_calls:
                    args = tc.function.arguments if tc.function else "{}"
                    if not isinstance(args, str):
                        args = json.dumps(args)
                    tool_calls_data.append(
                        {
                            "id": tc.id,
                            "type": tc.type or "function",
                            "function": {
                                "name": tc.function.name if tc.function else "",
                                "arguments": args,
                            },
                        }
                    )
                msg_dict["tool_calls"] = tool_calls_data
                entry = msg_dict
                # Больше не используем continue — entry уже содержит нужные данные
                # и будет добавлена в result через result.append(entry)
            else:
                entry["content"] = msg.content

            result.append(entry)
        return result

    @property
    @abstractmethod
    def name(self) -> str:
        """Название провайдера."""
        ...
