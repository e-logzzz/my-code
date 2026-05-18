"""OpenAI-совместимый LLM провайдер.

Поддерживает:
- OpenAI (GPT-4, GPT-4o, etc.)
- OpenRouter (любые модели через единый API)
- Локальные OpenAI-совместимые сервера (vLLM, TGI, LocalAI, Ollama, etc.)
- Tool calling / function calling
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Generator

from my_code.llm.base import BaseLLMProvider, LLMMessage, LLMResponse

if TYPE_CHECKING:
    from openai import OpenAI


class OpenAICompatibleProvider(BaseLLMProvider):
    """Провайдер для OpenAI-совместимых API."""

    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        base_url: str | None = None,
        max_tokens: int = 4096,
        temperature: float = 0.7,
        num_ctx: int = 131072,
        **kwargs,
    ):
        super().__init__(model, **kwargs)
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.num_ctx = num_ctx
        self._api_key = api_key
        self._base_url = base_url
        self._client: OpenAI | None = None

    def _get_client(self) -> "OpenAI":
        """Ленивая инициализация клиента (OpenAI SDK грузится при первом вызове)."""
        if self._client is None:
            from openai import OpenAI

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
            api_kwargs["tool_choice"] = "auto"

        # Ollama: передаём параметры через extra_body
        extra_body: dict[str, Any] = {}
        options: dict[str, Any] = {}
        if self.num_ctx:
            options["num_ctx"] = self.num_ctx
        options["temperature"] = self.temperature
        options["num_predict"] = self.max_tokens
        # GPU параметры (из extra_kwargs, переданных из OllamaProvider)
        for opt_key in ("num_gpu", "num_thread", "main_gpu"):
            val = self.extra_kwargs.get(opt_key)
            if val is not None:
                options[opt_key] = val
        if options:
            extra_body["options"] = options
        # Сливаем extra_body из kwargs (keep_alive и т.п. из OllamaProvider)
        kwargs_extra = kwargs.get("extra_body") or {}
        extra_body.update(kwargs_extra)
        if extra_body:
            api_kwargs["extra_body"] = extra_body

        # Таймаут на HTTP запрос (таймаут по умолчанию 120 секунд)
        timeout_seconds = kwargs.get("timeout", 120)
        api_kwargs["timeout"] = timeout_seconds

        response = client.chat.completions.create(**api_kwargs)

        choice = response.choices[0]
        message = choice.message

        # Парсим tool_calls из ответа
        tool_calls = None
        if message.tool_calls:
            from my_code.tools import ToolCall

            tool_calls = [
                ToolCall.from_openai(tc.model_dump()) for tc in message.tool_calls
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

    def chat_stream(
        self,
        messages: list[LLMMessage],
        tools: list[dict] | None = None,
        **kwargs,
    ) -> Generator[tuple[str, Any], None, None]:
        """Потоковый ответ от OpenAI-совместимого API.

        Использует streaming API. Генерирует:
        - ("content", str) — каждый токен текста
        - ("done", LLMResponse) — финальный ответ после завершения потока
        """
        client = self._get_client()

        api_kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": self.prepare_messages(messages),
            "max_tokens": kwargs.get("max_tokens", self.max_tokens),
            "temperature": kwargs.get("temperature", self.temperature),
            "stream": True,
        }

        if tools:
            api_kwargs["tools"] = tools
            api_kwargs["tool_choice"] = "auto"

        # Ollama: передаём параметры через extra_body
        extra_body: dict[str, Any] = {}
        options: dict[str, Any] = {}
        if self.num_ctx:
            options["num_ctx"] = self.num_ctx
        options["temperature"] = self.temperature
        options["num_predict"] = self.max_tokens
        # GPU параметры (из extra_kwargs, переданных из OllamaProvider)
        for opt_key in ("num_gpu", "num_thread", "main_gpu"):
            val = self.extra_kwargs.get(opt_key)
            if val is not None:
                options[opt_key] = val
        if options:
            extra_body["options"] = options
        # Сливаем extra_body из kwargs (keep_alive и т.п. из OllamaProvider)
        kwargs_extra = kwargs.get("extra_body") or {}
        extra_body.update(kwargs_extra)
        if extra_body:
            api_kwargs["extra_body"] = extra_body

        stream = client.chat.completions.create(**api_kwargs)

        collected_content = ""
        collected_tool_calls: list[dict] | None = None
        usage = None

        for chunk in stream:
            if not chunk.choices:
                # Финальный chunk с usage
                if chunk.usage:
                    usage = {
                        "prompt_tokens": chunk.usage.prompt_tokens,
                        "completion_tokens": chunk.usage.completion_tokens,
                        "total_tokens": chunk.usage.total_tokens,
                    }
                continue

            delta = chunk.choices[0].delta
            if delta is None:
                continue

            # Текстовые токены
            if delta.content:
                collected_content += delta.content
                yield ("content", delta.content)

            # Tool calls в streaming режиме (приходят по частям)
            if delta.tool_calls:
                if collected_tool_calls is None:
                    collected_tool_calls = []
                for tc_delta in delta.tool_calls:
                    idx = tc_delta.index if tc_delta.index is not None else 0
                    # Расширяем список до нужного индекса
                    while len(collected_tool_calls) <= idx:
                        collected_tool_calls.append(
                            {
                                "id": "",
                                "type": "function",
                                "function": {"name": "", "arguments": ""},
                            }
                        )
                    if tc_delta.id:
                        collected_tool_calls[idx]["id"] = tc_delta.id
                    if tc_delta.function:
                        if tc_delta.function.name:
                            collected_tool_calls[idx]["function"]["name"] = (
                                tc_delta.function.name
                            )
                        if tc_delta.function.arguments:
                            collected_tool_calls[idx]["function"]["arguments"] += (
                                tc_delta.function.arguments
                            )

        # После завершения стрима
        tool_calls = None
        if collected_tool_calls:
            from my_code.tools import ToolCall

            tool_calls = [ToolCall.from_openai(tc) for tc in collected_tool_calls]
            yield ("tool_calls", tool_calls)

        response = LLMResponse(
            content=collected_content,
            model=self.model,
            provider=self.name,
            tool_calls=tool_calls if collected_tool_calls else None,
            usage=usage,
        )
        yield ("done", response)

    def count_tokens(self, text: str) -> int:
        """Приблизительный подсчёт токенов."""
        return len(text) // 2
