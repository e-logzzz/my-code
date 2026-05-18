"""Docs Search tool — поиск по документации библиотек и пакетов.

Позволяет LLM искать документацию по Python, npm, Rust и другим пакетам.
Использует публичные API (PyPI, npm registry, docs.rs) для поиска.

Поддерживаемые источники:
- Python: docs.python.org, PyPI (pypi.org)
- JavaScript/Node: npmjs.com
- Rust: docs.rs
- Общий: DuckDuckGo / web search
"""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request

from my_code.security.injection_detector import scan_text
from my_code.tools.base import BaseTool, ToolResult


class DocsSearchTool(BaseTool):
    """Инструмент для поиска по документации."""

    @property
    def name(self) -> str:
        return "docs_search"

    @property
    def description(self) -> str:
        return (
            "Искать документацию по библиотекам, фреймворкам и пакетам. "
            "Поддерживает: Python (pypi.org, docs.python.org), "
            "JavaScript/Node (npmjs.com), Rust (docs.rs), "
            "и общий веб-поиск. "
            "Возвращает ссылки и краткое описание результатов. "
            "Используй для: поиска API, примеров, руководств, "
            "проверки сигнатур функций."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Поисковый запрос (например, 'python requests post json')",
                },
                "source": {
                    "type": "string",
                    "description": (
                        "Источник поиска: "
                        "'pypi' — Python Package Index, "
                        "'npm' — npm registry, "
                        "'python' — docs.python.org, "
                        "'rust' — docs.rs, "
                        "'web' — общий веб-поиск. "
                        "По умолчанию: определяется автоматически"
                    ),
                    "default": "auto",
                    "enum": ["auto", "pypi", "npm", "python", "rust", "web"],
                },
                "max_results": {
                    "type": "integer",
                    "description": "Максимум результатов (1-10)",
                    "default": 5,
                },
            },
            "required": ["query"],
        }

    @property
    def read_only(self) -> bool:
        return True

    @property
    def concurrent_safe(self) -> bool:
        return True

    @property
    def cacheable(self) -> bool:
        return True

    def execute(
        self,
        query: str,
        source: str = "auto",
        max_results: int = 5,
    ) -> ToolResult:
        """Выполнить поиск по документации."""
        if max_results < 1:
            max_results = 1
        elif max_results > 10:
            max_results = 10

        # Авто-определение источника
        detected_source = source
        if source == "auto":
            detected_source = self._detect_source(query)

        try:
            if detected_source == "pypi":
                result = self._search_pypi(query, max_results)
            elif detected_source == "npm":
                result = self._search_npm(query, max_results)
            elif detected_source == "python":
                result = self._search_python_docs(query, max_results)
            elif detected_source == "rust":
                result = self._search_rust_docs(query, max_results)
            else:  # web
                result = self._search_web(query, max_results)

            if not result:
                return ToolResult(
                    tool_call_id="docs_search",
                    content=f"❌ Ничего не найдено по запросу: {query} "
                    f"(источник: {detected_source})",
                    is_error=True,
                )

            # Indirect prompt injection scan в результатах поиска
            injection_warning = scan_text(
                result,
                f"docs_search:{detected_source}:{query[:50]}",
            )
            if injection_warning:
                result = f"{injection_warning}\n\n{result}"

            return ToolResult(
                tool_call_id="docs_search",
                content=result,
            )

        except Exception as e:
            return ToolResult(
                tool_call_id="docs_search",
                content=f"❌ Ошибка поиска: {e}",
                is_error=True,
            )

    @staticmethod
    def _detect_source(query: str) -> str:
        """Авто-определение источника поиска по запросу."""
        q = query.lower()

        # Python-пакеты
        if q.startswith("python ") or " python " in q:
            return "python"
        if q.startswith("pip ") or " pypi " in q:
            return "pypi"
        if any(
            q.startswith(p)
            for p in [
                "flask",
                "django",
                "fastapi",
                "numpy",
                "pandas",
                "requests",
                "pydantic",
            ]
        ):
            return "pypi"
        if re.search(r"\b(pip install|import |from \w+ import)", q):
            return "pypi"

        # JS/npm
        if q.startswith("npm ") or " npm " in q:
            return "npm"
        if any(
            q.startswith(p)
            for p in [
                "react",
                "next",
                "express",
                "lodash",
                "axios",
                "typescript",
                "vue",
            ]
        ):
            return "npm"

        # Rust
        if any(
            q.startswith(p)
            for p in ["rust ", "cargo ", "serde", "tokio", "actix", "axum", "reqwest"]
        ):
            return "rust"

        return "web"

    def _fetch_json(self, url: str, timeout: int = 10) -> dict | list | None:
        """Получить JSON с URL."""
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "my-code/0.1",
                    "Accept": "application/json",
                },
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception:
            return None

    def _search_pypi(self, query: str, max_results: int) -> str:
        """Поиск пакетов на PyPI."""
        url = (
            f"https://pypi.org/simple/?format=application/json&q="
            f"{urllib.parse.quote(query)}"
        )

        # PyPI JSON API для деталей пакета: https://pypi.org/pypi/{name}/json
        name = query.strip().split()[0]
        detail_url = f"https://pypi.org/pypi/{urllib.parse.quote(name)}/json"
        detail_data = self._fetch_json(detail_url)

        if detail_data and isinstance(detail_data, dict):
            info = detail_data.get("info", {})
            lines = [
                f"📦 **{info.get('name', name)}** v{info.get('version', '?')}",
                f"   {info.get('summary', 'Нет описания')}",
                f"   🏷️ {', '.join(info.get('classifiers', [])[:3])}",
                f"   🔗 https://pypi.org/project/{info.get('name', name)}/",
            ]
            if info.get("home_page"):
                lines.append(f"   🌐 {info['home_page']}")
            if info.get("project_urls"):
                for label, url_val in info["project_urls"].items():
                    if "documentation" in label.lower() or "docs" in label.lower():
                        lines.append(f"   📖 {label}: {url_val}")
                        break
            if info.get("requires_dist"):
                deps = info["requires_dist"][:5]
                lines.append(f"   📦 Зависимости: {', '.join(deps)}")
            return "\n".join(lines)

        # Fallback: поиск через простой запрос
        data = self._fetch_json(url)
        if not data:
            return ""

        if isinstance(data, dict):
            packages = data.get("packages", [])[:max_results]
            if not packages:
                return ""
            lines = [f"📦 Результаты поиска PyPI: {query}\n"]
            for pkg in packages:
                lines.append(
                    f"- **{pkg.get('name', '?')}** — {pkg.get('summary', '')[:100]}"
                )
            return "\n".join(lines)

        return ""

    def _search_npm(self, query: str, max_results: int) -> str:
        """Поиск пакетов на npm."""
        url = (
            f"https://registry.npmjs.org/-/v1/search?"
            f"text={urllib.parse.quote(query)}&size={max_results}"
        )
        data = self._fetch_json(url)

        if not data or not isinstance(data, dict):
            return ""

        objects = data.get("objects", [])
        if not objects:
            return ""

        lines = [f"📦 Результаты поиска npm: {query}\n"]
        for obj in objects[:max_results]:
            pkg = obj.get("package", {})
            lines.append(
                f"- **{pkg.get('name', '?')}** v{pkg.get('version', '?')}\n"
                f"  {pkg.get('description', '')[:100]}"
            )
            if pkg.get("links", {}).get("npm"):
                lines[-1] += f"\n  🔗 {pkg['links']['npm']}"
            if pkg.get("links", {}).get("homepage"):
                lines[-1] += f"\n  🌐 {pkg['links']['homepage']}"

        return "\n".join(lines)

    def _search_python_docs(self, query: str, max_results: int) -> str:
        """Поиск по документации Python."""
        url = f"https://docs.python.org/3/search.html?q={urllib.parse.quote(query)}"
        # docs.python.org не имеет JSON API, даём ссылку и информацию
        return (
            f"🔍 Поиск по документации Python: {query}\n\n"
            f"📖 Результаты на docs.python.org:\n"
            f"   {url}\n\n"
            f"💡 Попробуй также:\n"
            f"   - `web_fetch` с URL docs.python.org/3/library/ для чтения документации\n"
            f"   - Уточнить запрос: '{query} python' для поиска по всем источникам"
        )

    def _search_rust_docs(self, query: str, max_results: int) -> str:
        """Поиск по документации Rust."""
        url = f"https://docs.rs/releases/search?query={urllib.parse.quote(query)}"
        data = self._fetch_json(
            f"https://crates.io/api/v1/crates?"
            f"q={urllib.parse.quote(query)}&per_page={max_results}"
        )

        if not data or not isinstance(data, dict):
            return f"🔍 Поиск по Rust: {query}\n\n📖 docs.rs: {url}"

        crates = data.get("crates", [])
        if not crates:
            return f"🔍 Поиск по Rust: {query}\n\nНичего не найдено на crates.io"

        lines = [f"🦀 Результаты поиска Rust: {query}\n"]
        for crate in crates[:max_results]:
            lines.append(
                f"- **{crate.get('name', '?')}** v{crate.get('max_version', '?')}\n"
                f"  {crate.get('description', '')[:150]}"
            )
            name = crate.get("name", "")
            lines[-1] += f"\n  📖 https://docs.rs/{name}/latest/{name}/"

        return "\n".join(lines)

    def _search_web(self, query: str, max_results: int) -> str:
        """Общий веб-поиск через DuckDuckGo.

        Использует DuckDuckGo Instant Answer API (бесплатно, без ключа).
        """
        url = (
            f"https://api.duckduckgo.com/?q={urllib.parse.quote(query)}"
            f"&format=json&no_html=1&skip_disambig=1"
        )
        data = self._fetch_json(url)

        if not data or not isinstance(data, dict):
            return (
                f"🔍 Результаты поиска: {query}\n\n"
                f"💡 Попробуй использовать `web_fetch` для прямого чтения документации.\n"
                f"   Например: /web_fetch url='https://www.google.com/search?q={urllib.parse.quote(query)}'"
            )

        lines = [f"🔍 Результаты поиска: {query}\n"]

        abstract = data.get("AbstractText", "")
        if abstract:
            lines.append(f"📝 {abstract}")
            if data.get("AbstractSource"):
                lines[-1] += f" — _{data['AbstractSource']}_"
            lines.append("")

        results = data.get("Results", [])
        for i, result in enumerate(results[:max_results], 1):
            text = result.get("Text", "")
            url_val = result.get("FirstURL", "")
            if text:
                lines.append(f"{i}. {text}")
                if url_val:
                    lines.append(f"   🔗 {url_val}")

        # Related topics
        related = data.get("RelatedTopics", [])
        if related and not lines[1:]:
            for i, topic in enumerate(related[:max_results], 1):
                if isinstance(topic, dict):
                    text = topic.get("Text", "")
                    url_val = topic.get("FirstURL", "")
                    if text:
                        lines.append(f"{i}. {text}")
                        if url_val:
                            lines.append(f"   🔗 {url_val}")

        if len(lines) <= 1:
            return ""

        return "\n".join(lines)
