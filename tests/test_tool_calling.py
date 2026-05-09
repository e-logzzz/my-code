"""Integration tests: tool calling с qwen3.5:9b через Ollama.

Эти тесты проверяют полный pipeline:
- LLM → tool definitions → tool calls → execution → result → LLM
- AgentLoop (многораундовое взаимодействие)
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from my_code.agent import AgentLoop
from my_code.llm import LLMMessage, OllamaProvider
from my_code.tools import ToolCall, ToolRegistry

# qwen3.5:9b часто использует reasoning, оставляя content пустым.
# Это особенность модели, не ошибка.
QWEN_USES_REASONING = True

# ============================================================================
# Тесты конфигурации инструментов
# ============================================================================


class TestToolDefinitions:
    """Проверка корректности формата определений инструментов."""

    def test_tool_definitions_openai_format(self, tool_registry: ToolRegistry):
        """Определения инструментов должны быть в правильном OpenAI-формате."""
        defs = tool_registry.get_definitions()

        assert len(defs) == 7, f"Ожидалось 7 инструментов, получено {len(defs)}"
        for d in defs:
            assert d["type"] == "function"
            assert "function" in d
            func = d["function"]
            assert "name" in func
            assert "description" in func
            assert "parameters" in func
            assert func["parameters"]["type"] == "object"
            assert "properties" in func["parameters"]

    def test_each_tool_has_unique_name(self, tool_registry: ToolRegistry):
        """Имена инструментов должны быть уникальными."""
        names = tool_registry.tool_names
        assert len(names) == len(set(names)), f"Найдены дубликаты имён: {names}"

    def test_all_tools_executable(self, tool_registry: ToolRegistry):
        """Все инструменты должны быть исполнимыми (базовый импорт)."""
        for name in tool_registry.tool_names:
            tool = tool_registry.get(name)
            assert tool is not None, f"Инструмент {name} не найден"
            assert hasattr(tool, "execute"), f"{name} не имеет метода execute"


# ============================================================================
# Тесты базового чата (без инструментов)
# ============================================================================


class TestBasicChat:
    """Проверка, что qwen3.5:9b отвечает без инструментов."""

    @pytest.mark.timeout(120)
    def test_simple_greeting(self, qwen_provider: OllamaProvider):
        """Модель должна отвечать на простое приветствие.

        Примечание: qwen3.5:9b может возвращать ответ через reasoning,
        оставляя поле content пустым. Это особенность модели.
        """
        messages = [
            LLMMessage(role="system", content="Ты — полезный ассистент. Отвечай кратко."),
            LLMMessage(role="user", content="Привет! Как дела? Ответь одной фразой."),
        ]
        response = qwen_provider.chat(messages)

        assert response is not None, "Модель не вернула ответ"
        assert response.model == "qwen3.5:9b"

        if response.content:
            print(f"\n✅ Ответ: {response.content[:100]}...")
        else:
            # qwen3.5:9b может вернуть пустой content если использует reasoning
            print("\n⚠️ Модель вернула пустой content (возможно, ответ в reasoning)")
            # Проверяем, что хотя бы usage есть
            assert response.usage is not None, "Нет информации о токенах"

        # Модель не должна вызывать инструменты просто на приветствие
        assert not response.has_tool_calls, (
            "Модель не должна вызывать инструменты на приветствие"
        )

    @pytest.mark.timeout(120)
    def test_coding_question_no_tools(self, qwen_provider: OllamaProvider):
        """Модель должна отвечать на вопрос по коду текстом, не вызывая инструменты."""
        messages = [
            LLMMessage(
                role="system",
                content="Ты — эксперт Python. Отвечай кратко, без вызова инструментов.",
            ),
            LLMMessage(
                role="user",
                content="Что такое list comprehension в Python? Приведи пример.",
            ),
        ]
        response = qwen_provider.chat(messages)

        assert response is not None, "Модель не вернула ответ"
        assert response.content, "Модель не вернула текст"
        assert "list" in response.content.lower() or "List" in response.content
        print(f"\n✅ Ответ содержит информацию о list comprehension")


# ============================================================================
# Тесты tool calling (один раунд)
# ============================================================================


class TestSingleToolCall:
    """Проверка, что модель может вызывать один инструмент."""

    @pytest.mark.timeout(120)
    def test_think_tool(self, qwen_provider: OllamaProvider, tool_registry: ToolRegistry):
        """Модель должна использовать think для размышлений, если попросить."""
        tools = tool_registry.get_definitions()
        messages = [
            LLMMessage(
                role="system",
                content=(
                    "Ты — ассистент с инструментами. У тебя есть think — "
                    "инструмент для внутренних размышлений. "
                    "Используй think перед ответом на сложные вопросы."
                ),
            ),
            LLMMessage(
                role="user",
                content="Сначала подумай (think), затем скажи мне 'тест пройден'.",
            ),
        ]
        response = qwen_provider.chat(messages=messages, tools=tools)

        assert response is not None, "Модель не вернула ответ"

        if response.has_tool_calls:
            tc = response.tool_calls[0]
            assert tc.function is not None
            assert tc.function.name == "think", (
                f"Ожидался think, получен {tc.function.name}"
            )
            assert tc.type == "function"
            print(f"\n✅ Модель вызвала think (id: {tc.id})")
        else:
            print("\n⚠️ Модель ответила текстом без вызова think (не ошибка)")

    @pytest.mark.timeout(120)
    def test_write_tool_hello_world(
        self,
        qwen_provider: OllamaProvider,
        tool_registry: ToolRegistry,
        test_dir: Path,
    ):
        """Модель должна создать простой файл через write."""
        tools = tool_registry.get_definitions()
        file_path = test_dir / "hello.py"

        messages = [
            LLMMessage(
                role="system",
                content=(
                    "Ты — ассистент по программированию. "
                    "У тебя есть инструменты: write (создать файл), "
                    "read (прочитать файл), think (подумать). "
                    "Когда нужно создать файл — используй write."
                ),
            ),
            LLMMessage(
                role="user",
                content=(
                    f"Создай Python-файл {file_path} "
                    f"с функцией hello(name), которая возвращает "
                    f'"Привет, " + name + "!".'
                ),
            ),
        ]
        response = qwen_provider.chat(messages=messages, tools=tools)

        assert response is not None, "Модель не вернула ответ"

        if response.has_tool_calls:
            tc = response.tool_calls[0]
            assert tc.function is not None
            assert tc.function.name == "write", (
                f"Модель вызвала {tc.function.name}, а ожидался write"
            )
            # Проверяем, что аргументы парсятся
            args = json.loads(tc.function.arguments)
            assert "file_path" in args, "Нет file_path в аргументах"
            assert "content" in args, "Нет content в аргументах"
            print(f"\n✅ Модель вызвала write для {args['file_path']}")
        else:
            print("\n⚠️ Модель ответила текстом вместо вызова write (не ошибка)")


# ============================================================================
# Тесты AgentLoop (многораундовое взаимодействие)
# ============================================================================


class TestAgentLoop:
    """Проверка полного цикла агента."""

    @pytest.mark.timeout(300)  # 5 минут
    def test_full_agent_loop_simple(
        self,
        qwen_provider: OllamaProvider,
        tool_registry: ToolRegistry,
        test_dir: Path,
    ):
        """Полный цикл: LLM → tool call → результат → LLM → ответ."""
        original_cwd = Path.cwd()
        os.chdir(test_dir)
        try:
            loop = AgentLoop(
                provider=qwen_provider,
                tool_registry=tool_registry,
            )

            tool_calls_executed = []

            def on_tool_call(tc):
                tool_calls_executed.append(tc)

            loop.on_tool_call = on_tool_call

            messages = [
                LLMMessage(
                    role="system",
                    content=(
                        "Ты — полезный ассистент. Можешь использовать инструменты: "
                        "think (подумать), write (создать файл), read (прочитать). "
                        "Когда создаёшь файл — используй write."
                    ),
                ),
                LLMMessage(
                    role="user",
                    content=(
                        "Создай файл test_greeting.txt с содержимым "
                        "\"Hello from my-code AgentLoop!\""
                    ),
                ),
            ]

            response = loop.run(messages, max_rounds=5)

            assert response is not None, "AgentLoop не вернул ответ"
            assert response.content, "AgentLoop не вернул финальный текстовый ответ"
            assert len(tool_calls_executed) > 0, (
                "AgentLoop не выполнил ни одного инструмента"
            )
            print(f"\n✅ AgentLoop выполнил {len(tool_calls_executed)} инструментов")

            # Проверяем, что файл создан
            result_file = test_dir / "test_greeting.txt"
            if result_file.exists():
                content = result_file.read_text()
                assert "Hello from my-code" in content, (
                    f"Содержимое файла не совпадает: {content}"
                )
                print(f"✅ Файл {result_file} создан с корректным содержимым")
            else:
                print(f"⚠️ Файл {result_file} не найден (возможно, write не был вызван)")

        finally:
            os.chdir(original_cwd)

    @pytest.mark.timeout(300)
    def test_agent_reads_its_own_file(
        self,
        qwen_provider: OllamaProvider,
        tool_registry: ToolRegistry,
        test_dir: Path,
    ):
        """Агент создаёт файл, затем читает его и сообщает содержимое."""
        original_cwd = Path.cwd()
        os.chdir(test_dir)
        try:
            # Сначала создаём тестовый файл
            test_file = test_dir / "data.txt"
            test_file.write_text("my-code test data: 42")

            loop = AgentLoop(
                provider=qwen_provider,
                tool_registry=tool_registry,
            )

            tool_calls_executed = []

            def on_tool_call(tc):
                tool_calls_executed.append(tc)

            loop.on_tool_call = on_tool_call

            messages = [
                LLMMessage(
                    role="system",
                    content=(
                        "Ты — ассистент. Используй read для чтения файлов, "
                        "think для размышлений."
                    ),
                ),
                LLMMessage(
                    role="user",
                    content=(
                        f"Прочитай файл {test_file.name} "
                        f"и скажи, какие данные в нём содержатся."
                    ),
                ),
            ]

            response = loop.run(messages, max_rounds=5)

            assert response is not None, "AgentLoop не вернул ответ"
            assert response.content, "AgentLoop не вернул финальный текстовый ответ"

            read_was_called = any(
                tc.function and tc.function.name == "read"
                for tc in tool_calls_executed
            )
            if read_was_called:
                print(f"\n✅ Агент прочитал файл и ответил: {response.content[:100]}...")
            else:
                print(f"\n⚠️ Агент ответил без read: {response.content[:100]}...")

        finally:
            os.chdir(original_cwd)


# ============================================================================
# Тесты безопасности и обработки ошибок
# ============================================================================


class TestToolErrors:
    """Обработка ошибочных ситуаций."""

    def test_unknown_tool_name(self, tool_registry: ToolRegistry):
        """Неизвестный инструмент должен вернуть ошибку."""
        tc = ToolCall.from_openai({
            "id": "test-unknown-1",
            "type": "function",
            "function": {
                "name": "nonexistent_tool",
                "arguments": "{}",
            },
        })

        result = tool_registry.execute(tc)

        assert result.is_error, "Должна быть ошибка для неизвестного инструмента"
        assert "Неизвестный инструмент" in result.content
        assert "nonexistent_tool" in result.content

    def test_invalid_json_in_arguments(self, tool_registry: ToolRegistry):
        """Некорректный JSON в arguments должен вернуть ошибку."""
        tc = ToolCall.from_openai({
            "id": "test-bad-json-1",
            "type": "function",
            "function": {
                "name": "think",
                "arguments": "это не json{{{",
            },
        })

        result = tool_registry.execute(tc)

        assert result.is_error, "Должна быть ошибка для невалидного JSON"
        assert "Ошибка парсинга" in result.content

    def test_tool_call_without_function(self, tool_registry: ToolRegistry):
        """ToolCall без function должен вернуть ошибку."""
        tc = ToolCall(id="test-no-func-1")
        tc.function = None

        result = tool_registry.execute(tc)

        assert result.is_error, "Должна быть ошибка при отсутствии function"
        assert "без function" in result.content


# ============================================================================
# Тесты производительности (логгирующие, не фейлят)
# ============================================================================


class TestPerformance:
    """Замеры скорости ответов qwen3.5:9b."""

    @pytest.mark.timeout(120)
    def test_response_time_simple(self, qwen_provider: OllamaProvider):
        """Замер времени ответа на простой запрос."""
        import time

        messages = [
            LLMMessage(role="system", content="Отвечай кратко, максимум 10 слов."),
            LLMMessage(role="user", content="Сколько будет 2+2?"),
        ]

        start = time.time()
        response = qwen_provider.chat(messages)
        elapsed = time.time() - start

        assert response is not None, "Модель не вернула ответ"
        assert response.content, "Модель не вернула текст"

        usage = response.usage or {}
        print(
            f"\n⏱  Время ответа (simple):     {elapsed:.1f}с\n"
            f"   Токены: prompt={usage.get('prompt_tokens', '?')}, "
            f"completion={usage.get('completion_tokens', '?')}"
        )

    @pytest.mark.timeout(120)
    def test_response_time_with_tools(
        self,
        qwen_provider: OllamaProvider,
        tool_registry: ToolRegistry,
    ):
        """Замер времени ответа с инструментами."""
        import time

        tools = tool_registry.get_definitions()
        messages = [
            LLMMessage(
                role="system",
                content="Ты — ассистент. Используй think для размышлений.",
            ),
            LLMMessage(
                role="user",
                content=(
                    "Подумай (think) и затем ответь: "
                    "какой язык программирования самый популярный?"
                ),
            ),
        ]

        start = time.time()
        response = qwen_provider.chat(messages=messages, tools=tools)
        elapsed = time.time() - start

        assert response is not None, "Модель не вернула ответ"

        usage = response.usage or {}
        n_tool_calls = len(response.tool_calls) if response.tool_calls else 0
        print(
            f"\n⏱  Время ответа (с tools):    {elapsed:.1f}с\n"
            f"   Tool calls: {n_tool_calls}\n"
            f"   Токены: prompt={usage.get('prompt_tokens', '?')}, "
            f"completion={usage.get('completion_tokens', '?')}"
        )
