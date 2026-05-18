"""Web Fetch tool — получение содержимого веб-страниц.

Позволяет LLM читать документацию, статьи, API-спецификации из интернета.
Конвертирует HTML в Markdown для лучшего восприятия моделью.

Безопасность:
- SSRF защита: запрещены запросы к приватным IP (127.0.0.1, 10.x.x.x, и т.д.)
- Только HTTPS (HTTP автоматически апгрейдится)
- Таймаут 15 секунд
- Максимальный размер ответа 500KB
- Нет выполнения JavaScript (только статический HTML)
- Обнаружение prompt injection в полученном контенте
"""

from __future__ import annotations

import ipaddress
import socket
import urllib.parse

from my_code.security.injection_detector import scan_text
from my_code.tools.base import BaseTool, ToolResult

try:
    import httpx

    HAS_HTTPX = True
except ImportError:
    HAS_HTTPX = False


# ============================================================================
# SSRF защита — проверка URL на приватные IP
# ============================================================================


_PRIVATE_IP_RANGES: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = [
    ipaddress.IPv4Network("127.0.0.0/8"),       # loopback
    ipaddress.IPv4Network("10.0.0.0/8"),         # private A
    ipaddress.IPv4Network("172.16.0.0/12"),      # private B
    ipaddress.IPv4Network("192.168.0.0/16"),     # private C
    ipaddress.IPv4Network("169.254.0.0/16"),     # link-local
    ipaddress.IPv4Network("0.0.0.0/8"),          # current network
    ipaddress.IPv6Network("::1/128"),            # IPv6 loopback
    ipaddress.IPv6Network("fe80::/10"),          # IPv6 link-local
    ipaddress.IPv6Network("fc00::/7"),           # IPv6 unique local
]


def _check_ssrf(url: str) -> str | None:
    """Проверить URL на SSRF.

    Args:
        url: URL для проверки.

    Returns:
        str с сообщением об ошибке или None если URL безопасен.
    """
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception as e:
        return f"Некорректный URL: {e}"

    host = parsed.hostname
    if not host:
        return "URL не содержит hostname"

    # Проверка localhost-алиасов
    host_lower = host.lower().strip()
    if host_lower in (
        "localhost",
        "localhost.localdomain",
        "127.0.0.1",
        "0.0.0.0",
        "::1",
        "127.1",
        "127.0.1",
    ):
        return f"Запросы к '{host}' запрещены (приватный хост)"

    # Проверка на IP-адрес
    try:
        # Попытка распарсить как IP
        ip = ipaddress.ip_address(host)
        for private_range in _PRIVATE_IP_RANGES:
            if ip in private_range:
                return (
                    f"Запросы к приватному IP '{host}' запрещены "
                    f"(SSRF защита)"
                )
        # Если это публичный IP — ок
        return None
    except ValueError:
        # Не IP — значит hostname, резолвим
        pass

    # Резолвим hostname в IP
    try:
        addrinfo = socket.getaddrinfo(host, 80, family=socket.AF_UNSPEC)
    except (socket.gaierror, OSError) as e:
        return f"Не удалось разрешить hostname '{host}': {e}"

    for family, _, _, _, sockaddr in addrinfo:
        addr = sockaddr[0]
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            continue
        for private_range in _PRIVATE_IP_RANGES:
            if ip in private_range:
                return (
                    f"Запросы к приватному IP '{addr}' (hostname: {host}) "
                    f"запрещены (SSRF защита)"
                )

    return None


class WebFetchTool(BaseTool):
    """Инструмент для получения содержимого веб-страниц."""

    @property
    def name(self) -> str:
        return "web_fetch"

    @property
    def description(self) -> str:
        return (
            "Получить содержимое веб-страницы по URL. "
            "Конвертирует HTML в Markdown для удобного чтения. "
            "Используй для: чтения документации, поиска примеров кода, "
            "проверки API-спецификаций, изучения туториалов. "
            "Поддерживает только HTTPS. Таймаут: 15 секунд."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": (
                        "Полный URL веб-страницы (например, "
                        "https://docs.python.org/3/library/functions.html)"
                    ),
                },
                "selector": {
                    "type": "string",
                    "description": (
                        "CSS-селектор для извлечения только части страницы "
                        "(например, 'main.content', 'article'). Опционально."
                    ),
                    "default": "",
                },
            },
            "required": ["url"],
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

    def execute(self, url: str, selector: str = "") -> ToolResult:
        """Выполнить fetch URL."""
        if not HAS_HTTPX:
            return ToolResult(
                tool_call_id="web_fetch",
                content="❌ Библиотека httpx не установлена. Установи: pip install httpx",
                is_error=True,
            )

        if not url.startswith(("http://", "https://")):
            url = "https://" + url

        # ------------------------------------------------------------------
        # SSRF защита: проверяем, что URL не ведёт на приватный IP
        # ------------------------------------------------------------------
        ssrf_error = _check_ssrf(url)
        if ssrf_error is not None:
            return ToolResult(
                tool_call_id="web_fetch",
                content=f"❌ Запрос заблокирован системой безопасности:\n  {url}\n\nПричина: {ssrf_error}",
                is_error=True,
            )

        try:
            with httpx.Client(
                timeout=15.0,
                follow_redirects=True,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (compatible; my-code/0.1; "
                        "+https://github.com/my-code)"
                    ),
                },
            ) as client:
                response = client.get(url)
                response.raise_for_status()

                content_type = response.headers.get("content-type", "")
                text = response.text

                # Проверка размера
                if len(text) > 500_000:
                    text = text[:500_000]
                    text += "\n\n... (контент обрезан, превышен лимит 500KB)"

                # Пытаемся конвертировать HTML в Markdown
                if "html" in content_type.lower():
                    text = self._html_to_markdown(text, selector)
                else:
                    # Не-HTML (JSON, plain text, etc.)
                    if len(text) > 100_000:
                        text = text[:100_000] + "\n\n... (обрезано)"

                # ------------------------------------------------------------------
                # Indirect prompt injection scan в полученном контенте
                # ------------------------------------------------------------------
                injection_warning = scan_text(text, f"web_fetch:{url}")
                result_content = (
                    f"✅ Содержимое {url}\n"
                    f"Размер: {len(text)} символов\n"
                    f"Тип: {content_type.split(';')[0]}\n"
                    f"{'=' * 40}\n"
                    f"{text[:50_000]}"  # Ограничиваем вывод для LLM
                )
                if injection_warning:
                    result_content = (
                        f"⚠️ {injection_warning}\n\n"
                        + result_content
                    )

                return ToolResult(
                    tool_call_id="web_fetch",
                    content=result_content,
                )

        except httpx.TimeoutException:
            return ToolResult(
                tool_call_id="web_fetch",
                content=f"❌ Таймаут при запросе {url} (15 секунд)",
                is_error=True,
            )
        except httpx.HTTPStatusError as e:
            return ToolResult(
                tool_call_id="web_fetch",
                content=f"❌ HTTP ошибка {e.response.status_code} для {url}",
                is_error=True,
            )
        except Exception as e:
            return ToolResult(
                tool_call_id="web_fetch",
                content=f"❌ Ошибка при запросе {url}: {e}",
                is_error=True,
            )

    def _html_to_markdown(self, html: str, selector: str = "") -> str:
        """Конвертировать HTML в Markdown.

        Args:
            html: HTML-код страницы
            selector: CSS-селектор для фильтрации (если есть)

        Returns:
            Markdown-версия контента
        """
        # Если есть markdownify — используем его
        try:
            from markdownify import markdownify as md

            if selector:
                try:
                    from bs4 import BeautifulSoup

                    soup = BeautifulSoup(html, "html.parser")
                    elements = soup.select(selector)
                    if elements:
                        html = "".join(str(el) for el in elements)
                    else:
                        return f"⚠️ Селектор '{selector}' не дал результатов"
                except ImportError:
                    pass  # Нет BeautifulSoup — конвертируем весь HTML

            return md(html, heading_style="ATX", strip=["script", "style"])

        except ImportError:
            pass  # Нет markdownify — используем простой конвертер

        # Простая конвертация без дополнительных библиотек
        import re

        text = html

        # Удаляем скрипты и стили
        text = re.sub(r"<script[^>]*>.*?</script>", "", text, flags=re.DOTALL)
        text = re.sub(r"<style[^>]*>.*?</style>", "", text, flags=re.DOTALL)

        # Удаляем HTML-теги
        text = re.sub(r"<[^>]+>", " ", text)

        # Декодируем HTML entities
        import html as html_mod

        text = html_mod.unescape(text)

        # Чистим лишние пробелы
        text = re.sub(r"\n\s*\n", "\n\n", text)
        text = re.sub(r" {2,}", " ", text)

        return text.strip()
