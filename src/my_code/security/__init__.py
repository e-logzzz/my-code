"""Security module — защита от prompt injection и SSRF.

Пакет содержит инструменты для:
- Обнаружения prompt injection во внешнем контенте (injection_detector)
- SSRF защиты (используется в web_fetch)
"""

from my_code.security.injection_detector import scan_text

__all__ = ["scan_text"]
