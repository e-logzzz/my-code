"""Tests for streaming support.

Проверка:
- BaseLLMProvider.chat_stream (базовая реализация)
- OpenAICompatibleProvider.chat_stream (с моком OpenAI SDK)
- AgentLoop.run_stream (интеграция)
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from my_code.agent.loop import AgentLoop
from my_code.llm.base import BaseLLMProvider, LLMMessage, LLMResponse
from my_code.llm.openai_compat import OpenAICompatibleProvider
from my_code.tools import ToolCall, ToolCallFunction, ToolRegistry


class ConcreteProvider(BaseLLMProvider):
    """Конкретная реализация BaseLLMProvider для тестов."""

    @property
    def name(self) -> str:
        return "test"

    def chat(
        self,
        messages: list[LLMMessage],
        tools: list[dict] | None = None,
        **kwargs,
    ) -> LLMResponse:
        return LLMResponse(
            content="Hello from test provider",
            model=self.model,
            provider=self.name,
        )

    def count_tokens(self, text: str) -> int:
        return len(text) // 2


class TestBaseProviderStreaming:
    """Тесты базовой реализации chat_stream."""

    def test_default_chat_stream_yields_content(self):
        """Базовая chat_stream выдёт контент."""
        provider = ConcreteProvider(model="test")
        events = list(provider.chat_stream(
            messages=[LLMMessage(role="user", content="hi")],
        ))

        event_types = [e[0] for e in events]
        assert "content" in event_types
        assert "done" in event_types

        # Проверяем, что контент правильный
        content_events = [e for e in events if e[0] == "content"]
        assert content_events[0][1] == "Hello from test provider"

    def test_default_chat_stream_done_has_response(self):
        """Последнее событие — done с LLMResponse."""
        provider = ConcreteProvider(model="test")
        events = list(provider.chat_stream(
            messages=[LLMMessage(role="user", content="hi")],
        ))

        done_events = [e for e in events if e[0] == "done"]
        assert len(done_events) == 1
        assert isinstance(done_events[0][1], LLMResponse)
        assert done_events[0][1].content == "Hello from test provider"


class TestOpenAIStreaming:
    """Тесты OpenAI-compatible streaming."""

    def test_stream_content_tokens(self):
        """Потоковый вывод текстовых токенов."""
        provider = OpenAICompatibleProvider(
            model="test-model",
            api_key="test-key",
            base_url="http://test.local/v1",
        )

        # Создаём мок-ответ OpenAI SDK streaming
        mock_chunks = self._make_text_chunks(["Hello", " ", "World", "!"])

        with patch.object(provider, "_get_client") as mock_get_client:
            mock_client = MagicMock()
            mock_client.chat.completions.create.return_value = mock_chunks
            mock_get_client.return_value = mock_client

            events = list(provider.chat_stream(
                messages=[LLMMessage(role="user", content="hi")],
            ))

        content_events = [e for e in events if e[0] == "content"]
        tokens = "".join(e[1] for e in content_events)
        assert tokens == "Hello World!"

        done_events = [e for e in events if e[0] == "done"]
        assert len(done_events) == 1
        assert done_events[0][1].content == "Hello World!"

    def test_stream_with_tool_calls(self):
        """Потоковый вывод с tool calls."""
        provider = OpenAICompatibleProvider(
            model="test-model",
            api_key="test-key",
            base_url="http://test.local/v1",
        )

        # Создаём мок streaming с tool calls
        mock_chunks = self._make_tool_call_chunks()

        with patch.object(provider, "_get_client") as mock_get_client:
            mock_client = MagicMock()
            mock_client.chat.completions.create.return_value = mock_chunks
            mock_get_client.return_value = mock_client

            events = list(provider.chat_stream(
                messages=[LLMMessage(role="user", content="hi")],
                tools=[{"type": "function", "function": {"name": "think", "parameters": {}}}],
            ))

        event_types = [e[0] for e in events]
        assert "tool_calls" in event_types

        tc_events = [e for e in events if e[0] == "tool_calls"]
        assert len(tc_events) >= 1
        tool_calls = tc_events[0][1]
        assert isinstance(tool_calls, list)
        assert len(tool_calls) > 0

        done_events = [e for e in events if e[0] == "done"]
        assert len(done_events) >= 1

    def test_stream_api_error(self):
        """Ошибка API при стриминге пробрасывается наверх."""
        provider = OpenAICompatibleProvider(
            model="test-model",
            api_key="test-key",
            base_url="http://test.local/v1",
        )

        with patch.object(provider, "_get_client") as mock_get_client:
            mock_client = MagicMock()
            from openai import APIError

            mock_client.chat.completions.create.side_effect = APIError(
                message="API Error",
                request=MagicMock(),
                body=None,
            )
            mock_get_client.return_value = mock_client

            with pytest.raises(APIError):
                list(provider.chat_stream(
                    messages=[LLMMessage(role="user", content="hi")],
                ))

    def _make_text_chunks(self, tokens: list[str]) -> list:
        """Создать мок-чанки OpenAI SDK для текста."""
        from openai.types.chat import ChatCompletionChunk
        from openai.types.chat.chat_completion_chunk import (
            Choice,
            ChoiceDelta,
        )

        chunks = []
        for i, token in enumerate(tokens):
            is_last = (i == len(tokens) - 1)
            choice = Choice(
                index=0,
                delta=ChoiceDelta(content=token, role="assistant"),
                finish_reason="stop" if is_last else None,
            )
            chunk = ChatCompletionChunk(
                id=f"chunk_{i}",
                choices=[choice],
                created=0,
                model="test",
                object="chat.completion.chunk",
            )
            chunks.append(chunk)
        return chunks

    def _make_tool_call_chunks(self) -> list:
        """Создать мок-чанки с tool calls."""
        from openai.types.chat import ChatCompletionChunk
        from openai.types.chat.chat_completion_chunk import (
            Choice,
            ChoiceDelta,
            ChoiceDeltaToolCall,
            ChoiceDeltaToolCallFunction,
        )

        # Первый кусок: начало tool call
        func1 = ChoiceDeltaToolCallFunction(
            name="think",
            arguments="",
        )
        tc1 = ChoiceDeltaToolCall(
            index=0,
            id="call_1",
            function=func1,
            type="function",
        )
        delta1 = ChoiceDelta(
            content=None,
            role="assistant",
            tool_calls=[tc1],
        )
        choice1 = Choice(index=0, delta=delta1, finish_reason=None)

        # Второй кусок: аргументы
        func2 = ChoiceDeltaToolCallFunction(
            name=None,
            arguments='{"thought": "test"}',
        )
        tc2 = ChoiceDeltaToolCall(
            index=0,
            id=None,
            function=func2,
            type=None,
        )
        delta2 = ChoiceDelta(
            content=None,
            role=None,
            tool_calls=[tc2],
        )
        choice2 = Choice(index=0, delta=delta2, finish_reason=None)

        # Третий кусок: завершение
        delta3 = ChoiceDelta(content=None, role=None)
        choice3 = Choice(index=0, delta=delta3, finish_reason="tool_calls")

        chunks = [
            ChatCompletionChunk(
                id="chunk_0", choices=[choice1], created=0,
                model="test", object="chat.completion.chunk",
            ),
            ChatCompletionChunk(
                id="chunk_1", choices=[choice2], created=0,
                model="test", object="chat.completion.chunk",
            ),
            ChatCompletionChunk(
                id="chunk_2", choices=[choice3], created=0,
                model="test", object="chat.completion.chunk",
            ),
        ]
        return chunks


class TestAgentLoopStreaming:
    """Тесты AgentLoop.run_stream."""

    def test_basic_stream(self):
        """Базовый потоковый вывод."""
        provider = MagicMock()
        provider.model = "test"
        provider.name = "test"
        provider.chat_stream.return_value = [
            ("content", "Hello "),
            ("content", "World!"),
            ("done", LLMResponse(
                content="Hello World!", model="test", provider="test",
            )),
        ]

        registry = MagicMock()
        registry.get_definitions.return_value = []

        loop = AgentLoop(provider=provider, tool_registry=registry)

        messages = [
            LLMMessage(role="system", content="Test"),
            LLMMessage(role="user", content="hi"),
        ]

        events = list(loop.run_stream(messages))
        tokens = [e[1] for e in events if e[0] == "token"]
        assert "".join(tokens) == "Hello World!"

    def test_stream_with_tool_roundtrip(self):
        """Стриминг с tool calling раундом."""
        tool_calls = [
            ToolCall(
                id="call_1",
                function=ToolCallFunction(
                    name="think", arguments='{"thought": "test"}',
                ),
            ),
        ]

        provider = MagicMock()
        provider.model = "test"
        provider.name = "test"
        provider.chat_stream.side_effect = [
            [
                ("tool_calls", tool_calls),
                ("done", LLMResponse(
                    content="",
                    model="test", provider="test",
                    tool_calls=tool_calls,
                )),
            ],
            [
                ("content", "Final answer"),
                ("done", LLMResponse(
                    content="Final answer", model="test", provider="test",
                )),
            ],
        ]

        registry = MagicMock()
        execute_result = MagicMock()
        execute_result.content = "✅ OK"
        execute_result.is_error = False
        execute_result.tool_call_id = "call_1"
        registry.execute.return_value = execute_result
        registry.get_definitions.return_value = []

        loop = AgentLoop(provider=provider, tool_registry=registry)

        messages = [
            LLMMessage(role="system", content="Test"),
            LLMMessage(role="user", content="test"),
        ]

        events = list(loop.run_stream(messages))
        event_types = [e[0] for e in events]

        assert "tool_call" in event_types
        assert "tool_result" in event_types
        assert "token" in event_types
        assert "done" in event_types
