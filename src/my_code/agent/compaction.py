"""Two-Layer Context Compaction System.

Управление контекстом для agent loop. Предотвращает превышение лимита
контекста модели путём двухуровневой компрессии:

Layer 1 (Snip):
    Обрезает старые tool-результаты до SNIP_LENGTH (2000) символов.
    - Первые PROTECTED_HEAD (3) сообщений всегда сохраняются как есть.
    - Последние PROTECTED_TAIL (10) сообщений всегда сохраняются как есть.
    - Промежуточные tool-сообщения обрезаются (начало+конец + маркер).

Layer 2 (LLM Summarization):
    Если после Layer 1 контекст всё ещё превышает 75% лимита модели,
    вызывает LLM для суммаризации старых раундов (до последних 10) и
    заменяет их на одно system-сообщение с суммаризацией.

Integration:
    maybe_compact() вызывается:
    - В начале run() и run_stream() в agent/loop.py
    - После каждого tool-раунда при проверке token count

Inspired by: Claude Code query.ts + clawspring/compaction.py
"""

from __future__ import annotations

import logging

from my_code.llm.base import LLMMessage
from my_code.llm.base import BaseLLMProvider

logger = logging.getLogger(__name__)

# ============================================================================
# Константы
# ============================================================================

SNIP_LENGTH = 2000
PROTECTED_HEAD = 3
PROTECTED_TAIL = 10
CONTEXT_THRESHOLD = 0.75
DEFAULT_CONTEXT_LIMIT = 128_000

# ============================================================================
# Известные лимиты контекста моделей
# ============================================================================

_MODEL_CONTEXT_LIMITS: list[tuple[str, int]] = [
    ("claude-3-5-sonnet", 200_000),
    ("claude-3-5-haiku", 200_000),
    ("claude-3-opus", 200_000),
    ("claude-3-sonnet", 200_000),
    ("claude-3-haiku", 200_000),
    ("claude-2.1", 200_000),
    ("claude-2", 100_000),
    ("claude-instant", 100_000),
    ("claude", 100_000),
    ("gpt-4-turbo", 128_000),
    ("gpt-4o-mini", 128_000),
    ("gpt-4o", 128_000),
    ("gpt-4", 8_192),
    ("o1-preview", 128_000),
    ("o1-mini", 128_000),
    ("o1", 128_000),
    ("gpt-3.5-turbo-16k", 16_384),
    ("gpt-3.5-turbo", 16_384),
    ("gemini-2.0-pro", 1_048_576),
    ("gemini-2.0-flash", 1_048_576),
    ("gemini-1.5-pro", 1_048_576),
    ("gemini-1.5-flash", 1_048_576),
    ("gemini-pro", 32_768),
    ("glm-4", 131_072),
    ("qwen3-coder", 131_072),
    ("qwen3", 131_072),
    ("qwen2.5-coder", 131_072),
    ("qwen2.5", 131_072),
    ("qwen2", 32_768),
    ("qwen", 32_768),
    ("llama-3.1-405b", 131_072),
    ("llama-3.1-70b", 131_072),
    ("llama-3.1-8b", 131_072),
    ("llama-3-70b", 8_192),
    ("llama-3-8b", 8_192),
    ("llama-3", 8_192),
    ("llama-2", 4_096),
    ("mistral-large", 131_072),
    ("mistral-nemo", 131_072),
    ("mistral-7b", 32_768),
    ("mixtral", 32_768),
    ("mistral", 32_768),
    ("codestral", 32_768),
    ("deepseek-coder", 131_072),
    ("deepseek-v2", 128_000),
    ("deepseek-v3", 128_000),
    ("deepseek-r1", 128_000),
    ("deepseek", 128_000),
    ("codegemma", 8_192),
    ("gemma-2", 8_192),
    ("gemma", 8_192),
    ("phi-4", 131_072),
    ("phi-3", 128_000),
    ("command-r-plus", 131_072),
    ("command-r", 131_072),
    ("grok", 131_072),
    ("nova-pro", 128_000),
    ("nova-lite", 128_000),
    ("nova-micro", 128_000),
    ("granite", 131_072),
]


# ============================================================================
# Token estimation
# ============================================================================


def estimate_tokens(messages: list[LLMMessage]) -> int:
    """Приблизительный подсчёт количества токенов в списке сообщений.

    Использует простую эвристику:
    - ~2 символа на токен для контента
    - Фиксированный overhead на каждое сообщение (~4 токена)

    Args:
        messages: Список сообщений для оценки.

    Returns:
        Приблизительное количество токенов.
    """
    total = 0
    for msg in messages:
        total += 4  # overhead структуры сообщения
        if msg.content:
            total += max(1, len(msg.content) // 2)
        if msg.tool_calls:
            total += len(msg.tool_calls) * 8
            for tc in msg.tool_calls:
                if tc and tc.function:
                    total += max(1, len(tc.function.name) // 2)
                    total += max(1, len(tc.function.arguments) // 2)
        if msg.name:
            total += max(1, len(msg.name) // 2)
        if msg.tool_call_id:
            total += 2
    return total


# ============================================================================
# Context limit resolution
# ============================================================================


def get_context_limit(model_name: str) -> int:
    """Определить лимит контекстного окна для модели.

    Для неизвестных моделей возвращает 128k.

    Args:
        model_name: Полное имя модели.

    Returns:
        Максимальный размер контекстного окна в токенах.
    """
    name_lower = model_name.lower()
    for pattern, limit in _MODEL_CONTEXT_LIMITS:
        if pattern in name_lower:
            return limit
    return DEFAULT_CONTEXT_LIMIT


# ============================================================================
# Layer 1: Snip — обрезка tool-результатов
# ============================================================================


def _snip_content(content: str, max_length: int = SNIP_LENGTH) -> str:
    """Обрезать контент до max_length, сохраняя начало и конец."""
    if len(content) <= max_length:
        return content
    marker = f"\n\n[--- truncated: {len(content)} chars -> {max_length} chars ---]\n\n"
    available = max_length - len(marker)
    if available < 40:
        return content[:max(20, max_length)] + "\n\n[...]"
    half = available // 2
    return content[:half] + marker + content[-half:]


def _layer1_snip(messages: list[LLMMessage]) -> list[LLMMessage]:
    """Layer 1: обрезать старые tool-результаты до SNIP_LENGTH."""
    n = len(messages)
    if n <= PROTECTED_HEAD + PROTECTED_TAIL:
        return list(messages)

    result: list[LLMMessage] = []
    for i, msg in enumerate(messages):
        if i < PROTECTED_HEAD or i >= n - PROTECTED_TAIL:
            result.append(msg)
            continue
        if msg.role == "tool":
            result.append(LLMMessage(
                role="tool",
                content=_snip_content(msg.content),
                tool_call_id=msg.tool_call_id,
                name=msg.name,
            ))
        else:
            result.append(msg)
    return result


# ============================================================================
# Layer 2: LLM Summarization
# ============================================================================


def _build_summary_prompt(old_messages: list[LLMMessage]) -> str:
    """Сформировать промпт для LLM на суммаризацию."""
    parts: list[str] = []
    for msg in old_messages:
        if msg.role == "system":
            parts.append(f"[SYSTEM]\n{msg.content[:1500]}")
        elif msg.role == "user":
            parts.append(f"[USER]\n{msg.content[:2000]}")
        elif msg.role == "assistant" and msg.tool_calls:
            tool_names = [tc.function.name for tc in msg.tool_calls if tc and tc.function]
            calls = ", ".join(tool_names)
            parts.append(f"[ASSISTANT called: {calls}]\n{msg.content[:1000]}")
        elif msg.role == "assistant":
            parts.append(f"[ASSISTANT]\n{msg.content[:2000]}")
        elif msg.role == "tool":
            name_info = f" ({msg.name})" if msg.name else ""
            parts.append(f"[TOOL RESULT{name_info}]\n{msg.content[:500]}")

    history = "\n\n".join(parts)
    return (
        "You are an expert conversation summarizer. "
        "Summarize the following conversation between a user and an AI coding assistant.\n\n"
        "Focus on:\n"
        "- What the user asked for and what was accomplished\n"
        "- What files were created, modified, read, or searched\n"
        "- What commands were executed and their key results\n"
        "- Important decisions, findings, or conclusions\n"
        "- Any ongoing or unfinished work\n\n"
        "Write a concise, information-dense summary. "
        "Preserve technical details (file paths, function names, error messages, commands). "
        "Keep the summary under 2000 characters.\n\n"
        "CONVERSATION HISTORY:\n\n"
        f"{history}\n\n"
        "SUMMARY:"
    )


def _layer2_summarize(
    messages: list[LLMMessage],
    provider: BaseLLMProvider,
) -> list[LLMMessage]:
    """Layer 2: суммаризация старых раундов через LLM."""
    n = len(messages)
    if n <= PROTECTED_HEAD + PROTECTED_TAIL:
        return list(messages)

    split_point = n - PROTECTED_TAIL
    old_messages = messages[:split_point]
    tail_messages = messages[split_point:]

    old_tokens = estimate_tokens(old_messages)
    if old_tokens < 1000:
        return list(messages)

    summary_prompt = _build_summary_prompt(old_messages)
    try:
        summary_response = provider.chat(
            messages=[LLMMessage(role="user", content=summary_prompt)],
            tools=None,
            max_tokens=2048,
            temperature=0.3,
        )
        summary = summary_response.content.strip() if summary_response and summary_response.content else ""
        if not summary:
            return list(messages)

        new_messages = list(old_messages[:PROTECTED_HEAD])
        new_messages.append(LLMMessage(
            role="system",
            content=f"[Previous conversation summarized]\n\n{summary}\n\nThe conversation continues below.",
        ))
        new_messages.extend(tail_messages)
        return new_messages
    except Exception as exc:
        logger.warning("Layer 2 summarization failed: %s", exc)
        return list(messages)


# ============================================================================
# Main entry point
# ============================================================================


def maybe_compact(
    messages: list[LLMMessage],
    model_name: str,
    context_limit: int | None = None,
    provider: BaseLLMProvider | None = None,
) -> bool:
    """Двухуровневая компрессия контекста.

    Проверяет, не превышает ли текущий список сообщений порог
    контекста модели, и применяет компрессию при необходимости.

    Args:
        messages: История сообщений (изменяется in-place при компрессии).
        model_name: Имя модели (для определения лимита контекста).
        context_limit: Явный размер контекстного окна. Если None —
                      определяется по model_name.
        provider: LLM провайдер для Layer 2. Если None — Layer 2
                 пропускается.

    Returns:
        True если компрессия была выполнена, False если не требовалась.
    """
    if not messages:
        return False

    if context_limit is None:
        context_limit = get_context_limit(model_name)

    threshold = int(context_limit * CONTEXT_THRESHOLD)
    current_tokens = estimate_tokens(messages)

    if current_tokens <= threshold:
        return False

    logger.info(
        "Compaction triggered: %d/%d tokens (%.1f%%), %d messages",
        current_tokens, context_limit,
        (current_tokens / context_limit) * 100,
        len(messages),
    )

    # Layer 1: Snip
    messages[:] = _layer1_snip(messages)
    after_l1 = estimate_tokens(messages)
    logger.debug("Layer 1: %d -> %d tokens", current_tokens, after_l1)

    if after_l1 <= threshold:
        return True

    # Layer 2: Summarization (only with provider)
    if provider is None:
        return True

    logger.info("Layer 2 needed: %d tokens > %d threshold", after_l1, threshold)
    messages[:] = _layer2_summarize(messages, provider)
    return True


class ContextCompactor:
    """Convenience wrapper around maybe_compact for use in agent loop."""

    def __init__(
        self,
        model_name: str,
        context_limit: int | None = None,
        provider: BaseLLMProvider | None = None,
    ):
        self.model_name = model_name
        self.context_limit = context_limit
        self.provider = provider

    def __call__(self, messages: list[LLMMessage]) -> bool:
        return maybe_compact(
            messages=messages,
            model_name=self.model_name,
            context_limit=self.context_limit,
            provider=self.provider,
        )

    def compact(self, messages: list[LLMMessage]) -> bool:
        return self(messages)


__all__ = [
    "maybe_compact",
    "estimate_tokens",
    "get_context_limit",
    "ContextCompactor",
]
