"""Провайдер для локальных LLM через Ollama.

Ollama поддерживает OpenAI-совместимый API, поэтому мы используем
OpenAICompatibleProvider с предустановленным base_url для Ollama.

Поддерживаемые модели с tool calling:
- laguna-xs.2 (рекомендуемая, 23GB, MoE 33B-A3B) — лучшая для agentic coding
- granite4.1:8b (5.3GB) — лучший balance для слабого железа
- qwen3.5:9b (6.6GB) — универсальный выбор
- qwen3-coder-next (52GB) — топ для мощных машин
"""

from __future__ import annotations

from my_code.llm.base import LLMMessage, LLMResponse
from my_code.llm.openai_compat import OpenAICompatibleProvider


class OllamaProvider(OpenAICompatibleProvider):
    """Провайдер для Ollama.

    Переопределяет конструктор, чтобы установить base_url по умолчанию,
    и предоставляет дополнительные методы для работы с Ollama (list_models).
    """

    def __init__(
        self,
        model: str = "laguna-xs.2",
        base_url: str = "http://localhost:11434/v1",
        **kwargs,
    ):
        # Для Ollama не нужен API ключ
        if "api_key" not in kwargs or kwargs.get("api_key") is None:
            kwargs["api_key"] = "ollama"

        super().__init__(
            model=model,
            base_url=base_url,
            **kwargs,
        )

    @property
    def name(self) -> str:
        return "ollama"

    def list_models(self) -> list[str]:
        """Получить список доступных моделей в Ollama."""
        try:
            import httpx

            base = self._base_url or "http://localhost:11434"
            # Ollama API для списка моделей: /api/tags
            ollama_base = base.replace("/v1", "").replace("/v1/", "")
            with httpx.Client(timeout=10.0) as client:
                response = client.get(f"{ollama_base}/api/tags")
                response.raise_for_status()
                data = response.json()
                return [m["name"] for m in data.get("models", [])]
        except Exception:
            return []

    def chat(
        self,
        messages: list[LLMMessage],
        tools: list[dict] | None = None,
        **kwargs,
    ) -> LLMResponse:
        """Отправить чат-запрос к Ollama.

        Если модель не поддерживает tool calling, инструменты не передаются,
        и запрос отправляется как обычный чат.
        """
        # Некоторые старые модели Ollama не поддерживают tools.
        # Пробуем передать tools; если ошибка — retry без tools.
        if not tools:
            return super().chat(messages=messages, tools=None, **kwargs)

        try:
            return super().chat(messages=messages, tools=tools, **kwargs)
        except Exception as e:
            # Проверяем, что ошибка действительно связана с неподдержкой tools,
            # а не с сетью, аутентификацией или другими проблемами
            error_str = str(e).lower()
            tool_related = (
                "not supported" in error_str
                and ("tool" in error_str or "function" in error_str)
            ) or (
                "tools" in error_str
                and ("not" in error_str or "unsupported" in error_str or "invalid" in error_str)
            ) or (
                "does not support" in error_str
                and ("function" in error_str or "tool" in error_str)
            ) or (
                "bad request" in error_str
                and ("tool" in error_str or "function" in error_str)
            )

            if tool_related:
                return super().chat(messages=messages, tools=None, **kwargs)

            # Ошибка НЕ связана с tools — пробрасываем дальше
            raise
