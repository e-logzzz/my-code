"""OpenAI-совместимый LLM провайдер.

Поддерживает:
- OpenAI (GPT-4, GPT-4o, etc.)
- OpenRouter (любые модели через единый API)
- Локальные OpenAI-совместимые сервера (vLLM, TGI, LocalAI, Ollama, etc.)
- Tool calling / function calling
"""

from __future__ import annotations

from typing import Any

from openai import APIError, OpenAI

from my_code.llm.base import BaseLLMProvider, LLMMessage, LLMResponse
from my_code.tools import ToolCall


class OpenAICompatibleProvider(BaseLLMProvider):
    """Провайдер для OpenAI-совместимых API."""

    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        base_url: str | None = None,
        max_tokens: int = 4096,
        temperature: float = 0.7,
        **kwargs,
    ):
        super().__init__(model, **kwargs)
        self.max_tokens = max_tokens
        self.temperature = temperature
        self._api_key = api_key
        self._base_url = base_url
        self._client: OpenAI | None = None

    def _get_client(self) -> OpenAI:
        """Ленивая инициализация клиента."""
        if self._client is None:
            client_kwargs: dict[str, Any] = {}
            if self._api_key:
                client_kwargs["api_key"] = self._api_key
            else:
                # Если ключ не указан (например, Ollama), передаём заглушку
                client_kwargs["api_key"] = "not-used"
            if self._base_url:
                client_kwargs["base_url"] = self._base_url
            self._client = OpenAI(**client_kwargs)
        return self._client

    @property
    def name(self) -> str:
        return "openai-compat"

    def chat(
        self,
        messages: list[LLMMessage],
        tools: list[dict] | None = None,
        **kwargs,
    ) -> LLMResponse:
        """Отправить чат-запрос к OpenAI-совместимому API.

        Args:
            messages: История сообщений
            tools: Список инструментов в OpenAI-формате
            **kwargs: Дополнительные параметры

        Returns:
            LLMResponse с текстом и/или tool_calls
        """
        try:
            client = self._get_client()

            # Формируем параметры запроса
            api_kwargs: dict[str, Any] = {
                "model": self.model,
                "messages": self.prepare_messages(messages),
                "max_tokens": kwargs.get("max_tokens", self.max_tokens),
                "temperature": kwargs.get("temperature", self.temperature),
            }

            # Передаём инструменты, если они есть
            if tools:
                api_kwargs["tools"] = tools

            response = client.chat.completions.create(**api_kwargs)

            choice = response.choices[0]
            message = choice.message

            # Парсим tool_calls из ответа
            tool_calls = None
            if message.tool_calls:
                tool_calls = [
                    ToolCall.from_openai(tc.model_dump())
                    for tc in message.tool_calls
                ]

            # Извлекаем content. Некоторые модели (qwen3.5:9b через Ollama)
            # могут возвращать контент в поле `reasoning`, а content оставлять
            # пустым. В таком случае используем reasoning как content.
            content = message.content
            if not content and not tool_calls:
                # Пробуем достать reasoning из model_extra
                if hasattr(message, "model_extra") and message.model_extra:
                    reasoning = message.model_extra.get("reasoning")
                    if reasoning and isinstance(reasoning, str):
                        content = reasoning
            if not content:
                content = ""

            usage = None
            if response.usage:
                usage = {
                    "prompt_tokens": response.usage.prompt_tokens,
                    "completion_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens,
                }

            return LLMResponse(
                content=content,
                model=self.model,
                provider=self.name,
                tool_calls=tool_calls if tool_calls else None,
                usage=usage,
            )

        except APIError as e:
            return LLMResponse(
                content=f"❌ Ошибка API: {e}",
                model=self.model,
                provider=self.name,
            )
        except Exception as e:
            return LLMResponse(
                content=f"❌ Неожиданная ошибка: {e}",
                model=self.model,
                provider=self.name,
            )

    def count_tokens(self, text: str) -> int:
        """Приблизительный подсчёт токенов."""
        return len(text) // 2
