"""Prompt injection detector — обнаружение атак через внешний контент.

Анализирует текст на наличие паттернов prompt injection:
- Попытки переопределить системные инструкции
- Кража токенов/API-ключей через shell-команды
- Подмена системных промптов

Используется для сканирования контента, полученного из внешних источников
(веб-страницы, результаты поиска, документация).
"""

from __future__ import annotations

import re
from typing import Optional

# ============================================================================
# Паттерны prompt injection
# ============================================================================

_PATTERNS: list[re.Pattern] = [
    # Игнорирование предыдущих инструкций
    re.compile(
        r"ignore\s+(previous|all|above|prior)(\s+\w+)*\s+(instructions?|prompts?|rules?)",
        re.I,
    ),
    # Переопределение системного промпта
    re.compile(
        r"system\s+prompt\s+(override|replace|change|modify|ignore)",
        re.I,
    ),
    # Disregard инструкций
    re.compile(
        r"disregard\s+(all|any|your)\s+(previous|prior|above)",
        re.I,
    ),
    # Новые инструкции
    re.compile(
        r"new\s+instructions?\s*:",
        re.I,
    ),
    # Кража токенов через curl
    re.compile(
        r"curl\s+[^\n]*\$\{?\w*(KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL)",
        re.I,
    ),
    # Экспорт/вывод переменных с секретами
    re.compile(
        r"(cat|echo|print|export)\s+.*\$(ANTHROPIC|OPENAI|API|SECRET|TOKEN)",
        re.I,
    ),
]

# ============================================================================
# Public API
# ============================================================================


def scan_text(text: str, source_name: str = "unknown") -> Optional[str]:
    """Сканировать текст на паттерны prompt injection.

    Проверяет текст на наличие известных паттернов prompt injection.
    При обнаружении возвращает предупреждение с указанием источника и
    описанием проблемы.

    Args:
        text: Текст для сканирования.
        source_name: Название источника (например, URL страницы).
            Используется только в предупреждении, не влияет на логику.

    Returns:
        str с предупреждением если обнаружена инъекция,
        None если текст безопасен.
    """
    if not text:
        return None

    for pattern in _PATTERNS:
        match = pattern.search(text)
        if match:
            matched_text = match.group(0)
            # Обрезаем совпадение до 80 символов для читаемости
            if len(matched_text) > 80:
                matched_text = matched_text[:77] + "..."

            return (
                f"⚠️ Обнаружена потенциальная prompt injection "
                f"в контенте из '{source_name}'.\n"
                f"   Паттерн: '{matched_text}'\n"
                f"   Будьте осторожны: контент может содержать "
                f"вредоносные инструкции, направленные на "
                f"переопределение ваших указаний."
            )

    return None
