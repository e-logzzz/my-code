"""Tests for WebFetchTool.

Проверка:
- Базовый fetch URL
- Обработка ошибок (timeout, HTTP status)
- HTML → Markdown конвертация
- Отсутствие httpx
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from my_code.tools.web_fetch import WebFetchTool


@pytest.fixture
def tool() -> WebFetchTool:
    return WebFetchTool()


class TestWebFetchBasics:
    """Базовые тесты WebFetchTool."""

    def test_name_and_description(self, tool: WebFetchTool):
        """Проверка мета-данных инструмента."""
        assert tool.name == "web_fetch"
        assert tool.description
        assert "url" in tool.parameters["properties"]

    def test_no_httpx_returns_error(self, tool: WebFetchTool):
        """Если httpx не установлен — возвращаем ошибку."""
        with patch("my_code.tools.web_fetch.HAS_HTTPX", False):
            result = tool.execute(url="https://example.com")
            assert result.is_error
            assert "httpx" in result.content.lower()

    def test_missing_url_prefix_adds_https(self, tool: WebFetchTool):
        """URL без http/https префикса — автоматически добавляем https://."""
        with patch("my_code.tools.web_fetch.HAS_HTTPX", True):
            with patch("httpx.Client") as mock_client:
                instance = MagicMock()
                instance.get.return_value = MagicMock(
                    text="<html><body>Hello</body></html>",
                    headers={"content-type": "text/html"},
                    raise_for_status=lambda: None,
                )
                mock_client.return_value.__enter__.return_value = instance

                result = tool.execute(url="example.com")
                assert not result.is_error

                # Проверяем, что URL был преобразован в https://
                call_url = instance.get.call_args[0][0]
                assert call_url.startswith("https://")


class TestWebFetchErrors:
    """Тесты обработки ошибок."""

    def test_timeout_error(self, tool: WebFetchTool):
        """Таймаут при запросе."""
        with patch("my_code.tools.web_fetch.HAS_HTTPX", True):
            with patch("httpx.Client") as mock_client:
                import httpx

                instance = MagicMock()
                instance.get.side_effect = httpx.TimeoutException(
                    "timeout", request=MagicMock(),
                )
                mock_client.return_value.__enter__.return_value = instance

                result = tool.execute(url="https://example.com")
                assert result.is_error
                assert "Таймаут" in result.content

    def test_http_status_error(self, tool: WebFetchTool):
        """HTTP ошибка (404 и т.д.)."""
        with patch("my_code.tools.web_fetch.HAS_HTTPX", True):
            with patch("httpx.Client") as mock_client:
                import httpx

                instance = MagicMock()
                response = MagicMock(status_code=404)
                instance.get.side_effect = httpx.HTTPStatusError(
                    "404", request=MagicMock(), response=response,
                )
                mock_client.return_value.__enter__.return_value = instance

                result = tool.execute(url="https://example.com/404")
                assert result.is_error
                assert "404" in result.content

    def test_generic_error(self, tool: WebFetchTool):
        """Любая другая ошибка."""
        with patch("my_code.tools.web_fetch.HAS_HTTPX", True):
            with patch("httpx.Client") as mock_client:
                instance = MagicMock()
                instance.get.side_effect = RuntimeError("что-то пошло не так")
                mock_client.return_value.__enter__.return_value = instance

                result = tool.execute(url="https://example.com")
                assert result.is_error
                assert "что-то пошло не так" in result.content


class TestHtmlToMarkdown:
    """Тест конвертации HTML → Markdown."""

    def test_simple_conversion(self, tool: WebFetchTool):
        """Простой HTML корректно конвертируется."""
        html = "<html><body><h1>Title</h1><p>Hello world</p></body></html>"
        result = tool._html_to_markdown(html)
        assert "Title" in result
        assert "Hello" in result

    def test_scripts_stripped(self, tool: WebFetchTool):
        """Скрипты удаляются из результата."""
        html = "<html><body><script>alert('xss')</script><p>Content</p></body></html>"
        result = tool._html_to_markdown(html)
        assert "alert" not in result
        assert "Content" in result

    def test_styles_stripped(self, tool: WebFetchTool):
        """Стили удаляются."""
        html = "<html><head><style>body { color: red; }</style></head><body><p>Text</p></body></html>"
        result = tool._html_to_markdown(html)
        assert "color: red" not in result
        assert "Text" in result

    def test_empty_html(self, tool: WebFetchTool):
        """Пустой HTML."""
        result = tool._html_to_markdown("")
        assert result == ""

    def test_with_markdownify_library(self, tool: WebFetchTool):
        """Если markdownify установлен — используем его."""
        mock_md = MagicMock(return_value="# Title\n\nHello")
        with patch.dict("sys.modules", {"markdownify": MagicMock(markdownify=mock_md)}):
            result = tool._html_to_markdown("<h1>Title</h1><p>Hello</p>")
            assert "# Title" in result
            assert "Hello" in result


class TestToolDefinition:
    """Тесты определения инструмента."""

    def test_get_definition(self, tool: WebFetchTool):
        """Определение инструмента в правильном формате."""
        definition = tool.get_definition()
        assert definition.name == "web_fetch"
        assert definition.description
        assert isinstance(definition.parameters, dict)

    def test_parameters_schema(self, tool: WebFetchTool):
        """Параметры содержат обязательные поля."""
        params = tool.parameters
        assert "properties" in params
        assert "url" in params["properties"]
        assert params["properties"]["url"]["type"] == "string"
        assert "required" in params
        assert "url" in params["required"]
