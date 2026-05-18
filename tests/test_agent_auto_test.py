"""Tests for agent auto-test feature.

Проверка:
- AgentLoop._get_changed_py_files — извлечение изменённых .py файлов из истории
- AgentLoop._auto_run_tests — запуск тестов
- AgentLoop.auto_test — интеграция в run()
"""
from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from my_code.agent.loop import AgentLoop
from my_code.llm.base import LLMMessage, LLMResponse
from my_code.tools import ToolRegistry
from my_code.tools import ToolCall, ToolCallFunction


@pytest.fixture
def agent_loop() -> AgentLoop:
    """Fixture: AgentLoop с отключённым авто-тестом для базовых тестов."""
    provider = MagicMock()
    provider.model = "test-model"
    provider.name = "test"
    registry = ToolRegistry()
    return AgentLoop(
        provider=provider,
        tool_registry=registry,
        auto_test=True,
        auto_test_command="echo test {path}",
    )


class TestGetChangedPyFiles:
    """Тесты _get_changed_py_files."""

    def test_no_tool_messages(self, agent_loop: AgentLoop):
        """Пустая история → пустой результат."""
        result = agent_loop._get_changed_py_files([])
        assert result == []

    def test_no_write_edit_messages(self, agent_loop: AgentLoop):
        """Сообщения без write/edit → пустой результат."""
        messages = [
            LLMMessage(role="tool", name="bash", content="✅ Команда выполнена"),
            LLMMessage(role="tool", name="think", content="✅ Подумал"),
        ]
        result = agent_loop._get_changed_py_files(messages)
        assert result == []

    def test_with_write_message_py(self, agent_loop: AgentLoop):
        """write с .py файлом → находит файл."""
        messages = [
            LLMMessage(
                role="tool",
                name="write",
                content="✅ Файл /path/to/test_script.py записан успешно",
                tool_call_id="1",
            ),
        ]
        with patch("os.path.isfile", return_value=True):
            result = agent_loop._get_changed_py_files(messages)

        assert len(result) > 0
        assert "test_script.py" in result[0]

    def test_ignores_non_py(self, agent_loop: AgentLoop):
        """write/edit не-.py файла → не попадает в результат."""
        messages = [
            LLMMessage(
                role="tool",
                name="write",
                content="✅ Файл readme.md записан успешно",
                tool_call_id="1",
            ),
        ]
        result = agent_loop._get_changed_py_files(messages)
        assert result == []


class TestAutoRunTests:
    """Тесты _auto_run_tests."""

    def test_no_file_paths_returns_none(self, agent_loop: AgentLoop):
        """Пустой список → None."""
        assert agent_loop._auto_run_tests([]) is None

    def test_runs_command_for_file(self, agent_loop: AgentLoop, tmp_path: Path):
        """Запускает команду с подстановкой пути."""
        # Создаём tests/ директорию (так ищет метод)
        tests_dir = tmp_path / "tests"
        tests_dir.mkdir()
        example_file = str(tests_dir / "example.py")
        expected_test_file = str(tests_dir / "test_example.py")

        with patch("subprocess.run") as mock_run:
            mock_run.return_value = subprocess.CompletedProcess(
                args=["echo"], returncode=0, stdout="ok", stderr="",
            )
            # Патчим Path.exists/is_dir чтобы тест-файл "существовал"
            original_exists = Path.exists

            def mock_exists(self):
                if str(self) == expected_test_file:
                    return True
                return original_exists(self)

            with patch("pathlib.Path.exists", mock_exists):
                with patch("pathlib.Path.is_dir", return_value=True):
                    result = agent_loop._auto_run_tests([example_file])

        assert result is not None
        mock_run.assert_called_once()

    def test_timeout_handled(self, agent_loop: AgentLoop, tmp_path: Path):
        """TimeoutExpired не падает."""
        tests_dir = tmp_path / "tests"
        tests_dir.mkdir()
        example_file = str(tests_dir / "example.py")

        with patch("subprocess.run") as mock_run:
            mock_run.side_effect = subprocess.TimeoutExpired(
                cmd=["pytest"], timeout=30,
            )
            with patch("pathlib.Path.is_dir", return_value=True):
                result = agent_loop._auto_run_tests([example_file])

        assert result is not None
        assert "Таймаут" in result

    def test_general_exception_handled(self, agent_loop: AgentLoop, tmp_path: Path):
        """Любое исключение не падает."""
        tests_dir = tmp_path / "tests"
        tests_dir.mkdir()
        example_file = str(tests_dir / "example.py")

        with patch("subprocess.run") as mock_run:
            mock_run.side_effect = RuntimeError("что-то пошло не так")
            with patch("pathlib.Path.is_dir", return_value=True):
                result = agent_loop._auto_run_tests([example_file])

        assert result is not None
        assert "Ошибка" in result


class TestAgentLoopIntegration:
    """Интеграционные тесты AgentLoop с авто-тестами."""

    def test_auto_test_adds_tool_message(self, tmp_path: Path):
        """Авто-тест добавляет tool-сообщение в историю."""
        provider = MagicMock()
        provider.model = "test"
        provider.name = "test"

        # Первый вызов возвращает tool_calls, второй — текстовый ответ
        tool_calls = [
            ToolCall(
                id="call_1",
                function=ToolCallFunction(
                    name="bash", arguments='{"command": "echo hello"}',
                ),
            ),
        ]
        provider.chat.side_effect = [
            LLMResponse(content="", tool_calls=tool_calls),
            LLMResponse(content="Готово", model="test", provider="test"),
        ]

        registry = MagicMock()
        execute_result = MagicMock()
        execute_result.content = "✅ Команда выполнена"
        execute_result.is_error = False
        execute_result.tool_call_id = "call_1"
        registry.execute.return_value = execute_result
        registry.get_definitions.return_value = []

        loop = AgentLoop(
            provider=provider,
            tool_registry=registry,
            auto_test=True,
            auto_test_command="echo {path}",
        )

        messages = [
            LLMMessage(role="system", content="You are a test bot"),
            LLMMessage(role="user", content="hello"),
        ]

        # Патчим _get_changed_py_files чтобы вернуть тестовый файл
        with patch.object(loop, "_get_changed_py_files", return_value=["test.py"]):
            with patch.object(loop, "_auto_run_tests", return_value="✅ All tests passed"):
                response = loop.run(messages)

        assert response is not None
        assert response.content == "Готово"

        # Проверяем, что сообщение от авто-теста добавлено
        tool_msgs = [m for m in messages if m.role == "tool" and m.name == "auto_test"]
        assert len(tool_msgs) > 0
        assert "All tests passed" in tool_msgs[0].content


class TestRunStream:
    """Тесты run_stream метода AgentLoop."""

    def test_run_stream_yields_events(self):
        """run_stream генерирует корректные события."""
        provider = MagicMock()
        provider.model = "test"
        provider.name = "test"
        provider.chat_stream.return_value = [
            ("content", "Hello"),
            ("done", LLMResponse(content="Hello", model="test", provider="test")),
        ]

        registry = MagicMock()
        registry.get_definitions.return_value = []

        loop = AgentLoop(
            provider=provider,
            tool_registry=registry,
        )

        messages = [
            LLMMessage(role="system", content="You are a test bot"),
            LLMMessage(role="user", content="hello"),
        ]

        events = list(loop.run_stream(messages))

        assert len(events) >= 2
        event_types = [e[0] for e in events]
        assert "token" in event_types
        assert "done" in event_types

    def test_run_stream_with_tool_calls(self):
        """run_stream корректно обрабатывает tool calling раунды."""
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
        # Первый вызов — tool calls, второй — текст
        provider.chat_stream.side_effect = [
            [
                ("tool_calls", tool_calls),
                ("done", LLMResponse(
                    content="", model="test", provider="test",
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
        execute_result.content = "✅ Подумал"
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

        # Проверяем, что финальное сообщение с ответом добавлено
        assistant_msgs = [m for m in messages if m.role == "assistant"]
        assert len(assistant_msgs) >= 1
