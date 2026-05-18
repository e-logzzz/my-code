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

from typing import Any, Generator

from my_code.llm.base import LLMMessage, LLMResponse
from my_code.llm.openai_compat import OpenAICompatibleProvider


class OllamaProvider(OpenAICompatibleProvider):
    """Провайдер для Ollama.

    Переопределяет конструктор, чтобы установить base_url по умолчанию,
    и предоставляет дополнительные методы для работы с Ollama.

    OLLAMA_KEEP_ALIVE=-1 установлен глобально через systemd (ollama user service).
    Это значит, что ВСЕ эндпоинты (включая /v1/chat/completions) используют
    бесконечный keep_alive. Модель НИКОГДА не выгружается после загрузки.

    chat() использует /v1/chat/completions (OpenAI-совместимый),
    chat_stream() использует /v1/chat/completions (streaming).
    С OLLAMA_KEEP_ALIVE=-1 keep_alive поддерживается для всех эндпоинтов.

    _refresh_keepalive() удалён — больше не нужен.
    """

    def __init__(
        self,
        model: str = "qwen3.5:9b",
        base_url: str = "http://localhost:11434/v1",
        num_ctx: int = 32768,
        num_gpu: int | None = None,
        num_thread: int | None = None,
        main_gpu: int | None = None,
        **kwargs,
    ):
        # Для Ollama не нужен API ключ
        if "api_key" not in kwargs or kwargs.get("api_key") is None:
            kwargs["api_key"] = "ollama"

        kwargs["num_ctx"] = num_ctx
        if num_gpu is not None:
            kwargs["num_gpu"] = num_gpu
        if num_thread is not None:
            kwargs["num_thread"] = num_thread
        if main_gpu is not None:
            kwargs["main_gpu"] = main_gpu
        super().__init__(
            model=model,
            base_url=base_url,
            **kwargs,
        )

    @property
    def _ollama_base(self) -> str:
        """Базовый URL для Ollama API (без /v1)."""
        base = self._base_url or "http://localhost:11434"
        return base.replace("/v1", "").replace("/v1/", "").rstrip("/")

    @property
    def name(self) -> str:
        return "ollama"

    def list_models(self) -> list[str]:
        """Получить список доступных моделей в Ollama."""
        try:
            import httpx

            with httpx.Client(timeout=10.0) as client:
                response = client.get(f"{self._ollama_base}/api/tags")
                response.raise_for_status()
                data = response.json()
                return [m["name"] for m in data.get("models", [])]
        except Exception:
            return []

    def _build_options(self) -> dict:
        """Построить словарь опций для запроса к Ollama.

        Всегда включает ВСЕ параметры, которые могут быть переданы в chat().
        Это критически важно, потому что Ollama использует reflect.DeepEqual
        для сравнения опций раннера. Если preload() и chat() передадут
        разные наборы опций — модель перезагрузится при первом запросе.

        Включает sampling-параметры (temperature, num_predict), чтобы
        preload() и _native_chat() слали строго одинаковый options dict.
        """
        options: dict = {}
        if self.num_ctx:
            options["num_ctx"] = self.num_ctx
        for opt_key in ("num_gpu", "num_thread", "main_gpu"):
            val = self.extra_kwargs.get(opt_key)
            if val is not None:
                options[opt_key] = val
        # Sampling params — должны совпадать с chat() чтобы preload работал
        options["temperature"] = self.temperature
        options["num_predict"] = self.max_tokens
        return options

    def preload(self) -> None:
        """Загрузить модель в память без генерации токенов.

        Использует POST /api/generate с пустым prompt — Ollama загружает
        модель в GPU/CPU, НО не запускает инференс (done_reason: "load").

        Передаёт keep_alive=-1m (работает ТОЛЬКО в нативном API Ollama,
        в OpenAI-совместимом эндпоинте keep_alive игнорируется — баг
        ollama#3645). Поскольку планировщик Ollama един для всех
        эндпоинтов, модель остаётся горячей и для /v1/chat/completions.

        Опции (num_ctx, num_gpu, num_thread, main_gpu) строятся через
        _build_options() — строго те же, что передаёт chat(), чтобы
        Ollama не перезагружала модель при первом запросе.

        Raises:
            RuntimeError: Если preload не удался (HTTP ошибка, сетевой сбой).
        """
        import httpx

        try:
            # Timeout: 10s на соединение, 300s на чтение (модели нужно время)
            timeout = httpx.Timeout(300.0, connect=10.0)
            with httpx.Client(timeout=timeout) as client:
                response = client.post(
                    f"{self._ollama_base}/api/generate",
                    json={
                        "model": self.model,
                        "prompt": "",
                        "stream": False,
                        "keep_alive": -1,
                        "options": self._build_options(),
                    },
                )
                response.raise_for_status()
        except httpx.ConnectTimeout as e:
            raise RuntimeError(
                f"Ollama недоступен ({self._ollama_base}). Запусти: ollama serve"
            ) from e
        except httpx.ReadTimeout as e:
            raise RuntimeError(
                f"Модель {self.model!r} грузится дольше 5 мин. "
                f"Проверь: ollama ps, возможно модель зависла"
            ) from e
        except httpx.RequestError as e:
            raise RuntimeError(
                f"Ошибка соединения с Ollama ({self._ollama_base}): {e}"
            ) from e
        except httpx.HTTPStatusError as e:
            status = e.response.status_code
            body = ""
            try:
                body = e.response.text[:200]
            except Exception:
                pass
            raise RuntimeError(
                f"Ollama вернул HTTP {status} для модели {self.model!r}.\n"
                f"  Ответ: {body}\n"
                f"  Проверь: ollama pull {self.model}"
            ) from e

    def unload(self) -> bool:
        """Выгрузить модель из GPU.

        Returns:
            True если выгрузка успешна, False в противном случае.
        """
        import httpx

        try:
            with httpx.Client(timeout=5.0) as client:
                r = client.post(
                    f"{self._ollama_base}/api/generate",
                    json={"model": self.model, "keep_alive": "0s"},
                )
                r.raise_for_status()
                return True
        except Exception:
            return False

    def _native_chat(
        self,
        messages: list[LLMMessage],
        tools: list[dict] | None = None,
        **kwargs,
    ) -> LLMResponse:
        """Отправить запрос через нативный Ollama /api/chat с keep_alive=-1.

        В отличие от /v1/chat/completions, нативный эндпоинт поддерживает
        keep_alive в теле запроса. Каждый вызов явно говорит Ollama
        держать модель вечно.
        """
        import json
        import httpx

        body: dict[str, Any] = {
            "model": self.model,
            "messages": self.prepare_messages(messages),
            "stream": False,
            "keep_alive": -1,
            "options": self._build_options(),
        }

        # Temperature через options (native API)
        body["options"]["temperature"] = kwargs.get("temperature", self.temperature)
        body["options"]["num_predict"] = kwargs.get("max_tokens", self.max_tokens)

        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"

        timeout_seconds = kwargs.get("timeout", 120)

        try:
            with httpx.Client(timeout=timeout_seconds) as client:
                response = client.post(
                    f"{self._ollama_base}/api/chat",
                    json=body,
                )
                response.raise_for_status()
                try:
                    data = response.json()
                except json.JSONDecodeError as e:
                    raise RuntimeError(
                        f"Ollama вернул некорректный JSON: {e}\n"
                        f"  Тело: {response.text[:300]}"
                    ) from e
        except httpx.HTTPStatusError as e:
            from openai import APIError

            status = e.response.status_code
            body_text = ""
            try:
                body_text = e.response.text[:200]
            except Exception:
                pass
            raise APIError(
                message=body_text or f"HTTP {status}",
                status_code=status,
                body=e.response.text,
            ) from e
        except httpx.RequestError as e:
            raise RuntimeError(f"Ошибка соединения с Ollama: {e}") from e

        message = data.get("message", {})
        content = message.get("content", "")

        # Parse tool calls
        tool_calls = None
        if message.get("tool_calls"):
            import uuid
            from my_code.tools import ToolCall

            tool_calls = []
            for tc in message["tool_calls"]:
                tc_data = tc
                # Ollama native format may lack id/type
                if "id" not in tc_data or not tc_data["id"]:
                    tc_data["id"] = f"call_{uuid.uuid4().hex[:12]}"
                if "type" not in tc_data:
                    tc_data["type"] = "function"
                # arguments might be dict → from_openai handles this
                tool_calls.append(ToolCall.from_openai(tc_data))

        # Parse usage (Ollama uses different field names)
        usage = None
        prompt_tokens = data.get("prompt_eval_count")
        completion_tokens = data.get("eval_count")
        if prompt_tokens is not None or completion_tokens is not None:
            usage = {
                "prompt_tokens": prompt_tokens or 0,
                "completion_tokens": completion_tokens or 0,
                "total_tokens": (prompt_tokens or 0) + (completion_tokens or 0),
            }

        return LLMResponse(
            content=content,
            model=self.model,
            provider=self.name,
            tool_calls=tool_calls,
            usage=usage,
        )

    def _supports_tools(self) -> bool:
        """Проверить, поддерживает ли текущая модель tool calling.

        Результат кэшируется для избежания повторных таймаутов.
        """
        if not hasattr(self, "_tools_support_cache"):
            self._tools_support_cache: bool | None = None

        if self._tools_support_cache is not None:
            return self._tools_support_cache

        # Модели, которые точно НЕ поддерживают tool calling
        no_tools_models = [
            "glm-4",
            "glm4",
            "gemma",
            "codegemma",
            "phi-2",
            "phi-1",
            "llama-2",
            "mistral-7b",
            "nous-hermes",
        ]
        model_lower = self.model.lower()
        for pattern in no_tools_models:
            if pattern in model_lower:
                self._tools_support_cache = False
                return False

        # Быстрая проверка: отправляем тестовый запрос с одним инструментом
        try:
            test_tools = [
                {
                    "type": "function",
                    "function": {
                        "name": "test",
                        "description": "Test tool",
                        "parameters": {
                            "type": "object",
                            "properties": {"x": {"type": "string"}},
                            "required": ["x"],
                        },
                    },
                }
            ]
            test_msg = [LLMMessage(role="user", content="test")]
            super().chat(
                messages=test_msg,
                tools=test_tools,
                max_tokens=self.max_tokens,
                temperature=self.temperature,
                timeout=min(300, self.max_tokens),
            )
            self._tools_support_cache = True
            return True
        except Exception:
            self._tools_support_cache = False
            return False

    def chat(
        self,
        messages: list[LLMMessage],
        tools: list[dict] | None = None,
        **kwargs,
    ) -> LLMResponse:
        """Отправить чат-запрос к Ollama через /v1/chat/completions.

        Использует OpenAI-совместимый эндпоинт (/v1/chat/completions)
        через OpenAI SDK. С OLLAMA_KEEP_ALIVE=-1 глобально keep_alive
        поддерживается для всех эндпоинтов, включая этот.

        Нативный /api/chat эндпоинт НЕ используется для чата из-за
        нестабильной работы с моделями MoE (glm-4.7-flash) на Ollama 0.23.2.
        """
        # Локальный импорт — не загружаем openai при старте (-300ms)
        from openai import APIError

        if not tools:
            return super().chat(messages=messages, tools=None, **kwargs)

        # Проверяем поддержку tool calling моделью
        if not self._supports_tools():
            return super().chat(messages=messages, tools=None, **kwargs)

        import time

        max_retries = 2
        for attempt in range(max_retries):
            try:
                chat_timeout = kwargs.pop("timeout", 120)
                return super().chat(
                    messages=messages, tools=tools, timeout=chat_timeout, **kwargs
                )
            except APIError as e:
                # Retry on transient errors
                if e.status_code in (429, 502, 503) and attempt < max_retries - 1:
                    wait = 2**attempt
                    time.sleep(wait)
                    continue
                # Tools not supported → fallback without tools
                if e.status_code in (400, 422) or attempt == max_retries - 1:
                    self._tools_support_cache = False
                    return super().chat(messages=messages, tools=None, **kwargs)
                raise

    def chat_stream(
        self,
        messages: list[LLMMessage],
        tools: list[dict] | None = None,
        **kwargs,
    ) -> Generator[tuple[str, Any], None, None]:
        """Потоковый чат через OpenAI-совместимый эндпоинт.

        С OLLAMA_KEEP_ALIVE=-1 глобально keep_alive поддерживается
        для всех эндпоинтов, включая /v1/chat/completions.
        """
        if not tools:
            yield from super().chat_stream(messages=messages, tools=None, **kwargs)
            return

        if not self._supports_tools():
            yield from super().chat_stream(messages=messages, tools=None, **kwargs)
            return

        yield from super().chat_stream(messages=messages, tools=tools, **kwargs)
