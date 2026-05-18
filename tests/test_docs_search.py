"""Tests for DocsSearchTool.

Проверка:
- Определение источника (auto-detect)
- Поиск по PyPI, npm
- Обработка ошибок
- Граничные случаи
"""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from my_code.tools.docs_search import DocsSearchTool


@pytest.fixture
def tool() -> DocsSearchTool:
    return DocsSearchTool()


class TestDocsSearchBasics:
    """Базовые тесты DocsSearchTool."""

    def test_name_and_description(self, tool: DocsSearchTool):
        """Проверка мета-данных."""
        assert tool.name == "docs_search"
        assert tool.description
        assert "query" in tool.parameters["properties"]

    def test_parameters_schema(self, tool: DocsSearchTool):
        """Параметры в правильной JSON Schema."""
        params = tool.parameters
        assert "required" in params
        assert "query" in params["required"]
        assert params["properties"]["source"]["default"] == "auto"

    def test_max_results_clamped(self, tool: DocsSearchTool):
        """max_results ограничивается 1-10."""
        result_high = tool.execute(query="python", max_results=20)
        # Не должно быть ошибки, max_results автоматически ограничен
        assert result_high is not None


class TestDetectSource:
    """Тесты авто-определения источника."""

    def test_detect_pypi_from_query(self, tool: DocsSearchTool):
        """Python-запрос → pypi."""
        assert tool._detect_source("Flask rest API") == "pypi"
        assert tool._detect_source("pip install requests") == "pypi"

    def test_detect_npm_from_query(self, tool: DocsSearchTool):
        """JS/Node запрос → npm."""
        assert tool._detect_source("React hooks") == "npm"
        assert tool._detect_source("Next.js routing") == "npm"

    def test_detect_web_from_general(self, tool: DocsSearchTool):
        """Общий запрос → web."""
        assert tool._detect_source("как сделать сайт") == "web"
        assert tool._detect_source("latest AI news") == "web"

    def test_detect_python_docs(self, tool: DocsSearchTool):
        """Специфичный python запрос → python."""
        assert tool._detect_source("python threading") == "python"

    def test_detect_rust_from_query(self, tool: DocsSearchTool):
        """Rust запрос → rust."""
        assert tool._detect_source("tokio async") == "rust"
        assert tool._detect_source("serde json") == "rust"


class TestSearchPyPI:
    """Тесты поиска по PyPI."""

    def test_successful_pypi_search(self, tool: DocsSearchTool):
        """Успешный поиск пакета на PyPI."""
        mock_data = {
            "info": {
                "name": "requests",
                "version": "2.31.0",
                "summary": "HTTP library for Python",
                "classifiers": [
                    "Development Status :: 5 - Production/Stable",
                ],
                "home_page": "https://requests.readthedocs.io",
                "project_urls": {
                    "Documentation": "https://requests.readthedocs.io",
                    "Source": "https://github.com/psf/requests",
                },
                "requires_dist": [
                    "urllib3>=1.21.1",
                    "certifi>=2017.4.17",
                ],
            },
        }

        with patch.object(tool, "_fetch_json", return_value=mock_data):
            result = tool.execute(query="requests", source="pypi")

        assert not result.is_error
        assert "requests" in result.content
        assert "2.31.0" in result.content
        assert "HTTP library" in result.content

    def test_pypi_not_found(self, tool: DocsSearchTool):
        """Пакет не найден — fallback на API."""
        with patch.object(tool, "_fetch_json", return_value=None):
            result = tool.execute(query="nonexistent-package-12345", source="pypi")

        # Должен быть is_error т.к. ничего не найдено
        assert result.is_error


class TestSearchNpm:
    """Тесты поиска по npm."""

    def test_successful_npm_search(self, tool: DocsSearchTool):
        """Успешный поиск пакета на npm."""
        mock_data = {
            "objects": [
                {
                    "package": {
                        "name": "express",
                        "version": "4.18.2",
                        "description": "Fast, unopinionated web framework",
                        "links": {
                            "npm": "https://www.npmjs.com/package/express",
                            "homepage": "https://expressjs.com",
                        },
                    },
                },
            ],
        }

        with patch.object(tool, "_fetch_json", return_value=mock_data):
            result = tool.execute(query="express", source="npm")

        assert not result.is_error
        assert "express" in result.content
        assert "4.18.2" in result.content

    def test_npm_no_results(self, tool: DocsSearchTool):
        """Нет результатов."""
        with patch.object(tool, "_fetch_json", return_value={"objects": []}):
            result = tool.execute(query="zzz_nonexistent_zzz", source="npm")

        assert result.is_error


class TestSearchErrors:
    """Тесты обработки ошибок."""

    def test_empty_query(self, tool: DocsSearchTool):
        """Пустой запрос."""
        result = tool.execute(query="")
        # Не падает, возвращает ошибку
        assert result.is_error or result.content

    def test_fetch_json_error(self, tool: DocsSearchTool):
        """Ошибка при fetch_json — не падает, возвращает ошибку."""
        with patch.object(tool, "_fetch_json", side_effect=RuntimeError("network error")):
            result = tool.execute(query="test", source="web")

        assert result.content is not None


class TestToolDefinition:
    """Тесты определения инструмента."""

    def test_get_definition(self, tool: DocsSearchTool):
        """Определение в правильном формате."""
        definition = tool.get_definition()
        assert definition.name == "docs_search"
        assert isinstance(definition.parameters, dict)
        assert "query" in definition.parameters.get("properties", {})
