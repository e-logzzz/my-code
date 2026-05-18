"""Agent Loop — основной цикл взаимодействия LLM с инструментами.

Алгоритм:
1. Отправить сообщение пользователя + историю + инструменты в LLM
2. Если LLM вернула текст — показать пользователю, завершить
3. Если LLM вернула tool_calls — выполнить их, добавить результаты в историю
4. Повторить шаг 1 (максимум 20 раундов)

Поддержка:
- Авто-запуск тестов после изменений (auto_test)
- Потоковый вывод (streaming)
"""

from __future__ import annotations

import ast
import json
import os
import shlex
import subprocess
from pathlib import Path
from typing import Any, Callable, Generator, Optional
from enum import Enum, auto
from dataclasses import dataclass, field

from my_code.agent.compaction import ContextCompactor
from my_code.llm.base import BaseLLMProvider, LLMMessage, LLMResponse
from my_code.tools import ToolCall, ToolRegistry, ToolResult

# Максимальное количество раундов tool calling
MAX_TOOL_ROUNDS = 20

# Максимальное количество инструментов за один раунд
MAX_TOOLS_PER_ROUND = 5

# Максимальное количество повторяющихся строк в ответе
MAX_REPEATED_LINES = 5

# Максимальное количество ретраев при пустых ответах модели
MAX_EMPTY_RETRIES = 5


def _detect_and_truncate_repetition(text: str) -> str:
    """Обнаружить и обрезать повторяющийся текст.

    Если в ответе больше MAX_REPEATED_LINES одинаковых или почти
    одинаковых строк подряд — обрезать и добавить предупреждение.

    Args:
        text: Исходный текст ответа

    Returns:
        Обрезанный текст или оригинал, если повторов нет.
    """
    lines = text.split("\n")
    if len(lines) < 10:
        return text

    # Нормализуем строки: убираем пробелы, приводим к нижнему регистру
    normalized = []
    for line in lines:
        clean = line.strip().lower()
        # Убираем пунктуацию и лишние пробелы
        clean = " ".join(clean.split())
        if clean:
            normalized.append(clean)

    # Ищем повторяющиеся последовательности
    # Считаем вхождения каждой уникальной строки
    from collections import Counter

    line_counts = Counter(normalized)

    # Если какая-то строка встречается > MAX_REPEATED_LINES раз
    for line_text, count in line_counts.most_common(3):
        if count > MAX_REPEATED_LINES and len(line_text) > 10:
            # Нашли повтор — обрезаем до первого вхождения
            first_idx = normalized.index(line_text)

            # Ищем последнее вхождение подряд
            run_end = first_idx
            for i in range(first_idx, len(normalized)):
                if normalized[i] == line_text:
                    run_end = i
                else:
                    break

            if run_end - first_idx >= MAX_REPEATED_LINES:
                # Обрезаем: берём первую часть + предупреждение
                original_lines_before = []
                count_in_original = 0
                for line in lines:
                    clean = " ".join(line.strip().lower().split())
                    if clean == line_text:
                        count_in_original += 1
                        if count_in_original <= MAX_REPEATED_LINES:
                            original_lines_before.append(line)
                    else:
                        original_lines_before.append(line)

                truncated = "\n".join(original_lines_before)
                truncated += (
                    f"\n\n_[Обнаружены повторяющиеся предложения — "
                    f"показано {MAX_REPEATED_LINES} из {count}]_"
                )
                return truncated

    return text


class LoopGuard:
    """Защита от циклических паттернов в agent loop.

    Два детектора:
    1. Same tool call повторяется N раз подряд с одинаковыми аргументами
    2. N последовательных ошибок (даже разных инструментов)
    """

    def __init__(self, max_repeat: int = 3, max_consecutive_errors: int = 5):
        self._last_call_sig: Optional[tuple] = None
        self._repeat_count = 0
        self._consecutive_errors = 0
        self._max_repeat = max_repeat
        self._max_consecutive_errors = max_consecutive_errors

    def record_call(self, tool_name: str, arguments: dict) -> Optional[str]:
        """Record a tool call. Returns warning message if loop detected, else None."""
        # Создаём сигнатуру: (tool_name, sorted items)
        sig = (tool_name, tuple(sorted(arguments.items())))

        if sig == self._last_call_sig:
            self._repeat_count += 1
            if self._repeat_count >= self._max_repeat:
                return (
                    f"⚠️ **LoopGuard**: инструмент `{tool_name}` вызван "
                    f"{self._repeat_count + 1} раз подряд с одинаковыми аргументами. "
                    f"Возможно, модель зациклилась. Попробуй иной подход."
                )
        else:
            self._repeat_count = 0
            self._last_call_sig = sig

        return None

    def record_result(self, result: ToolResult) -> Optional[str]:
        """Record a tool result. Returns warning if too many consecutive errors."""
        if result.is_error:
            self._consecutive_errors += 1
            if self._consecutive_errors >= self._max_consecutive_errors:
                return (
                    f"⚠️ **LoopGuard**: {self._consecutive_errors} последовательных ошибок. "
                    f"Модель зациклилась на неработающих инструментах. "
                    f"Попробуй перепроверить аргументы или сменить стратегию."
                )
        else:
            self._consecutive_errors = 0

        return None


class NudgeStrategy:
    """Авто-подталкивание модели, когда она даёт неоптимальные ответы."""

    @staticmethod
    def should_nudge(response_text: str, context: dict) -> Optional[str]:
        """Вернуть nudge-сообщение если нужно.

        Ситуации для nudging:
        1. Пустой ответ (нет текста и нет tool_calls)
        2. Ответ "как я могу помочь" когда пользователь дал конкретный путь/файл
        3. Модель не использует read после write/edit (не проверяет результат)
        """
        # 1. Пустой ответ
        if not response_text or not response_text.strip():
            return (
                "⚠️ Модель вернула пустой ответ. "
                "Пожалуйста, либо напиши текстовый ответ, "
                "либо используй инструменты для решения задачи."
            )

        lower_text = response_text.lower().strip()

        # 2. Общее предложение помощи при конкретном пути/файле
        vague_phrases = [
            "как я могу помочь",
            "how can i help",
            "чем я могу помочь",
            "как я могу вам помочь",
            "how can i assist",
            "what can i do for you",
            "чем могу помочь",
            "чем я могу быть полезен",
        ]

        user_message = context.get("user_message", "")
        has_specific_path = any(
            marker in user_message
            for marker in ["/", ".py", ".ts", ".js", ".tsx", ".jsx", "file:", "файл:"]
        )

        if has_specific_path and any(phrase in lower_text for phrase in vague_phrases):
            return (
                "⚠️ Пользователь указал конкретный путь/файл, "
                "но ответ модели — общее предложение помощи. "
                "Пожалуйста, сразу приступай к работе с указанным файлом "
                "или ресурсом."
            )

        # 3. Модель не использует read после write/edit
        last_tool_names = context.get("last_tool_names", [])

        # last_tool_names[0] — самый свежий вызов инструмента
        if last_tool_names:
            most_recent = last_tool_names[0]
            if most_recent in ("write", "edit"):
                return (
                    f"⚠️ После изменения файла инструментом `{most_recent}` "
                    f"рекомендуется проверить результат с помощью `read`."
                )

        return None


class Transition(Enum):
    """Состояния перехода в agent loop."""

    START = auto()
    TOOL_CALL = auto()  # Продолжить после выполнения инструментов
    TEXT_RESPONSE = auto()  # Финальный текстовый ответ
    COMPACT_RETRY = auto()  # Контекст сжат, повторить запрос
    FALLBACK_RETRY = auto()  # Переключено на fallback модель
    MAX_TURNS = auto()  # Достигнут лимит раундов
    NUDGE_RETRY = auto()  # Отправлен nudge, повторить
    ERROR = auto()  # Фатальная ошибка


@dataclass
class LoopState:
    """Состояние цикла агента."""

    messages: list = field(default_factory=list)
    turn_count: int = 0
    last_transition: Transition | None = None
    has_compacted_this_turn: bool = False
    has_fallback_model: bool = False
    consecutive_errors: int = 0


class AgentLoop:
    """Цикл агента: LLM → инструменты → LLM → ... → ответ."""

    def __init__(
        self,
        provider: BaseLLMProvider,
        tool_registry: ToolRegistry,
        on_tool_call: Callable[[ToolCall], None] | None = None,
        on_tool_result: Callable[[ToolResult], None] | None = None,
        auto_test: bool = False,
        auto_test_command: str = "",
        auto_build: bool = False,
        auto_build_command: str = "",
        auto_build_timeout: int = 120,
        fallback_provider: BaseLLMProvider | None = None,
        context_limit: int | None = None,
        enable_compaction: bool = True,
    ):
        """
        Args:
            provider: LLM провайдер
            tool_registry: Реестр инструментов
            on_tool_call: Коллбэк при вызове инструмента (для UI)
            on_tool_result: Коллбэк при получении результата (для UI)
            auto_test: Авто-запуск тестов после изменений кода
            auto_test_command: Команда для авто-тестов. {path} заменяется на изменённый файл
            auto_build: Авто-запуск build-команды после write/edit
            auto_build_command: Команда сборки
            auto_build_timeout: Таймаут сборки
            fallback_provider: Провайдер для fallback при ошибках
            context_limit: Максимальный размер контекста в токенах
            enable_compaction: Включить компактизацию контекста
        """
        self.provider = provider
        self.tool_registry = tool_registry
        self.on_tool_call = on_tool_call
        self.on_tool_result = on_tool_result
        self.auto_test = auto_test
        self.auto_test_command = (
            auto_test_command or "pytest {path} -x --timeout=30 2>&1 || true"
        )
        self.auto_build = auto_build
        self.auto_build_command = auto_build_command
        self.auto_build_timeout = auto_build_timeout
        self.fallback_provider = fallback_provider
        self.context_limit = context_limit
        self.enable_compaction = enable_compaction
        self._compactor: ContextCompactor | None = None
        self._tools_cache: list[dict] | None = None  # кэш определений инструментов

    def _get_compactor(self) -> ContextCompactor | None:
        """Ленивое создание ContextCompactor."""
        if not self.enable_compaction:
            return None
        if self._compactor is None:
            try:
                self._compactor = ContextCompactor(
                    model_name=self.provider.model,
                    context_limit=self.context_limit,
                )
            except Exception:
                self.enable_compaction = False
        return self._compactor

    def _get_tool_definitions(self) -> list[dict]:
        """Получить определения инструментов (с кэшированием)."""
        if self._tools_cache is None:
            self._tools_cache = self.tool_registry.get_definitions()
        return self._tools_cache

    def _prepare_context(self, state: LoopState) -> None:
        """Context Management Pipeline перед LLM запросом.

        1. Обрезка больших tool-результатов
        2. Компактизация контекста (если >75%)
        3. Определение повторяющихся вызовов
        """
        # 1. Tool result budget: обрезаем результаты >10K символов
        for msg in state.messages:
            if msg.role == "tool" and msg.content and len(msg.content) > 10000:
                msg.content = msg.content[:5000] + (
                    f"\n\n[... truncated from {len(msg.content)} chars ...]\n\n"
                    + msg.content[-2000:]
                )

        # 2. Контекстная компактизация
        compactor = self._get_compactor()
        if compactor and not state.has_compacted_this_turn:
            if compactor.compact(state.messages):
                state.has_compacted_this_turn = True

    def _should_fallback(self, state: LoopState) -> bool:
        """Проверить, нужно ли переключиться на fallback модель."""
        return (
            state.consecutive_errors >= 2
            and self.fallback_provider is not None
            and not state.has_fallback_model
        )

    def _try_fallback(self, state: LoopState) -> None:
        """Переключиться на fallback модель."""
        if self.fallback_provider:
            self.provider = self.fallback_provider
            state.has_fallback_model = True
            state.consecutive_errors = 0

    def _get_changed_py_files(self, messages: list[LLMMessage]) -> list[str]:
        """Извлечь пути Python-файлов, изменённых в текущем раунде.

        Смотрит последние tool-сообщения на предмет write/edit.
        """
        import re

        changed = []
        for msg in reversed(messages):
            if msg.role == "tool" and msg.name in ("write", "edit"):
                # Ищем .py пути в контенте сообщения
                # Форматы: "✅ Файл /path/file.py записан", "file_path: /path/file.py"
                for match in re.finditer(
                    r'[\'"]?([\w/\\\.\-]+\.py)[\'"]?', msg.content
                ):
                    path = match.group(1)
                    # Проверяем, что это похоже на путь к файлу (содержит / с двух сторон или в начале)
                    if path.count("/") > 0 and os.path.isfile(path):
                        changed.append(path)
                        break
            # Смотрим только последние tool результаты этого раунда
            if len(changed) >= 3:
                break
        return changed

    def _auto_run_tests(self, file_paths: list[str]) -> str | None:
        """Запустить тесты для изменённых файлов.

        Returns:
            Результат тестов (stdout+stderr) или None если нечего тестировать
        """
        if not file_paths:
            return None

        # Ищем ближайшую тестовую директорию или тест-файл
        test_targets = set()
        for fp in file_paths:
            path = Path(fp)
            # Пробуем найти соответствующий тест-файл
            stem = path.stem
            parent = path.parent

            # Варианты тестовых файлов
            candidates = [
                parent / "tests" / f"test_{stem}.py",
                parent.parent / "tests" / f"test_{stem}.py",
                Path("tests") / f"test_{stem}.py",
            ]
            for cand in candidates:
                if cand.exists():
                    test_targets.add(str(cand))
                    break
            else:
                # Если не нашли конкретный тест, запускаем tests/ целиком
                if Path("tests").is_dir():
                    test_targets.add("tests/")

        if not test_targets:
            return "⚠️ Не найдена директория tests/ для авто-запуска тестов"

        results = []
        # Валидация соответствия архитектуры теста исходному коду
        for fp in file_paths:
            arch_warnings = self._validate_test_architecture(fp)
            if arch_warnings:
                for w in arch_warnings:
                    results.append(w)
                continue

        for target in sorted(test_targets):
            cmd = self.auto_test_command.format(path=shlex.quote(str(target)))
            try:
                r = subprocess.run(
                    cmd,
                    shell=True,
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                output = r.stdout or ""
                if r.stderr:
                    output += "\nSTDERR:\n" + r.stderr[:2000]
                results.append(f"📋 Тесты: {target}\n{output[:3000]}")
            except subprocess.TimeoutExpired:
                results.append(f"⏰ Таймаут тестов: {target}")
            except Exception as e:
                results.append(f"❌ Ошибка запуска тестов {target}: {e}")

        return "\n\n".join(results) if results else None

    def _validate_test_architecture(self, source_path: str) -> list[str]:
        """Проверить, что тест соответствует архитектуре исходного кода.

        Проверяет: если в исходном коде есть только функции (нет классов),
        то и тест не должен импортировать несуществующие классы.

        Returns:
            Список предупреждений (пустой если всё ОК)
        """
        warnings = []
        source = Path(source_path)
        if not source.exists():
            return warnings

        # Определяем возможный тестовый файл
        stem = source.stem
        parent = source.parent
        test_candidates = [
            parent / "tests" / f"test_{stem}.py",
            parent.parent / "tests" / f"test_{stem}.py",
            Path("tests") / f"test_{stem}.py",
        ]

        test_file = None
        for tc in test_candidates:
            if tc.exists():
                test_file = tc
                break

        if not test_file:
            return warnings

        # Быстрая проверка: если в исходнике нет классов, тест не должен
        # импортировать классы из этого модуля
        try:
            source_code = source.read_text(encoding="utf-8")
            test_code = test_file.read_text(encoding="utf-8")

            # Используем AST для поиска классов, чтобы не находить "class" в строках/комментариях
            try:
                tree = ast.parse(source_code)
                has_classes = any(
                    isinstance(node, ast.ClassDef) for node in ast.walk(tree)
                )
            except SyntaxError:
                has_classes = False

            test_imports_classes = any(
                f"from {stem}" in line
                and "import" in line
                for line in test_code.split("\n")
            )

            # Если в исходнике только функции, а тест пытается создать класс из модуля
            if not has_classes and test_imports_classes:
                warnings.append(
                    f"⚠️ Внимание: тест {test_file.name} может не соответствовать "
                    f"архитектуре исходного кода. В {source.name} нет классов, "
                    f"но тест импортирует из него классы."
                )
        except Exception:
            pass

        return warnings

    def _has_written_files(self, messages: list[LLMMessage]) -> bool:
        """Проверить, были ли изменения файлов в последнем tool-вызове."""
        for msg in reversed(messages):
            if msg.role == "tool" and msg.name in ("write", "edit"):
                return True
            # Смотрим только последний раунд
            if msg.role == "assistant" and msg.tool_calls:
                break
        return False

    def _run_build_command(self) -> str | None:
        """Запустить build-команду."""
        if not self.auto_build_command:
            return None
        try:
            r = subprocess.run(
                self.auto_build_command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=self.auto_build_timeout,
            )
            output = r.stdout or ""
            if r.stderr:
                output += "\nSTDERR:\n" + r.stderr[:2000]
            status = "✅" if r.returncode == 0 else "❌"
            return f"{status} Build: {self.auto_build_command}\n{output[:3000]}"
        except subprocess.TimeoutExpired:
            return f"⏰ Build timeout ({self.auto_build_timeout}s): {self.auto_build_command}"
        except Exception as e:
            return f"❌ Build error: {e}"

    def run(
        self,
        messages: list[LLMMessage],
        max_rounds: int = MAX_TOOL_ROUNDS,
    ) -> LLMResponse:
        """Запустить цикл агента с формальной state machine.

        Args:
            messages: История сообщений (будет пополняться)
            max_rounds: Максимум раундов tool calling

        Returns:
            Финальный LLMResponse с текстовым ответом
        """
        loop_guard = LoopGuard()
        state = LoopState(messages=messages)

        while state.turn_count < max_rounds:
            # === Context Management Pipeline ===
            self._prepare_context(state)

            # Получаем определения инструментов
            tools = self._get_tool_definitions()

            # === LLM Call ===
            try:
                response = self.provider.chat(
                    messages=state.messages,
                    tools=tools if tools else None,
                )
                state.consecutive_errors = 0
            except Exception as e:
                state.consecutive_errors += 1
                if self._should_fallback(state):
                    self._try_fallback(state)
                    state.last_transition = Transition.FALLBACK_RETRY
                    continue
                return self._make_error_response(
                    f"❌ Ошибка модели: {e}",
                    state,
                )

            # Проверка: пустой ответ
            if not response:
                state.consecutive_errors += 1
                if self._should_fallback(state):
                    self._try_fallback(state)
                    state.last_transition = Transition.FALLBACK_RETRY
                    continue
                if state.consecutive_errors >= 3:
                    return self._make_error_response(
                        "❌ Модель не вернула ответ после 3 попыток.",
                        state,
                    )
                continue

            if not response.content and not response.has_tool_calls:
                # Пустой ответ без инструментов — увеличиваем счётчик и добавляем nudge
                state.consecutive_errors += 1

                # Проверка fallback перед retry-циклом
                if self._should_fallback(state):
                    self._try_fallback(state)
                    state.last_transition = Transition.FALLBACK_RETRY
                    continue

                if state.consecutive_errors >= MAX_EMPTY_RETRIES:
                    return self._make_error_response(
                        f"❌ Модель не вернула ответ после {MAX_EMPTY_RETRIES} попыток. "
                        "Попробуй переформулировать запрос.",
                        state,
                    )

                # Варьируемое сообщение в зависимости от числа попыток
                nudges = [
                    "⚠️ Модель вернула пустой ответ. Пожалуйста, используй доступные инструменты (think, read, write, bash и т.д.) для выполнения задачи. Не описывай план словами — сразу вызывай функции.",
                    "⚠️ Модель снова вернула пустой ответ. Попробуй начать с вызова think() для планирования, затем используй соответствующие инструменты. Убедись, что ты вызываешь функции через function calling API.",
                    "⚠️ Модель продолжает возвращать пустые ответы. Напомню: твоя задача — использовать инструменты для выполнения запроса пользователя. Вызови write если нужно создать файл, вызови read если нужно прочитать, вызови bash если нужно выполнить команду.",
                    "⚠️ Предпоследняя попытка. Если ответ снова будет пустым, выполнение будет прервано. Сфокусируйся на вызове инструментов через function calling.",
                ]

                nudge_idx = min(state.consecutive_errors - 1, len(nudges) - 1)
                state.messages.append(
                    LLMMessage(
                        role="system",
                        content=nudges[nudge_idx],
                    )
                )
                continue

            state.turn_count += 1

            if response.has_tool_calls:
                # === TOOL CALL PATH ===
                result = self._execute_tool_calls(response, state, loop_guard)
                if isinstance(result, LLMResponse):
                    return result  # Фатальная ошибка выполнения
                state.last_transition = Transition.TOOL_CALL
            else:
                # === TEXT RESPONSE PATH ===
                result = self._process_text_response(response, state)
                if result is not None:
                    return result  # Финальный ответ или nudge
                state.last_transition = Transition.NUDGE_RETRY

        # Превышен лимит раундов
        return self._make_error_response(
            "❌ Превышен лимит раундов tool calling. "
            "Попробуй упростить задачу или разбить её на шаги.",
            state,
        )

    def run_stream(
        self,
        messages: list[LLMMessage],
        max_rounds: int = MAX_TOOL_ROUNDS,
    ) -> Generator[tuple[str, Any], None, None]:
        """Запустить цикл агента с потоковым выводом.

        Использует chat_stream() провайдера с самого первого раунда.

        Генерирует события:
        - ("tool_call", ToolCall) — начат вызов инструмента
        - ("tool_result", ToolResult) — получен результат инструмента
        - ("token", str) — очередной токен текста от LLM
        - ("done", LLMResponse) — финальный ответ
        """
        tools = self.tool_registry.get_definitions()
        loop_guard = LoopGuard()

        for _round in range(max_rounds):
            # Используем chat_stream с первого раунда
            collected_content = ""
            collected_tool_calls: list[ToolCall] | None = None
            final_response: LLMResponse | None = None

            stream = self.provider.chat_stream(
                messages=messages,
                tools=tools if tools else None,
            )

            for event_type, data in stream:
                if event_type == "content":
                    # Токен текста — стримим в UI
                    collected_content += data
                    yield ("token", data)
                elif event_type == "tool_calls":
                    collected_tool_calls = data
                elif event_type == "done":
                    final_response = data
                    # Восстанавливаем контент (при стриминге он мог быть пустым в done)
                    if collected_content and not final_response.content:
                        final_response.content = collected_content
                    if collected_tool_calls and not final_response.tool_calls:
                        final_response.tool_calls = collected_tool_calls

            if not final_response:
                yield (
                    "done",
                    LLMResponse(
                        content="❌ Модель не вернула ответ.",
                        model=self.provider.model,
                        provider=self.provider.name,
                    ),
                )
                return

            if final_response.has_tool_calls:
                # Tool calling раунд
                messages.append(
                    LLMMessage(
                        role="assistant",
                        content=final_response.content,
                        tool_calls=final_response.tool_calls,
                    )
                )

                tool_calls_to_run = final_response.tool_calls[:MAX_TOOLS_PER_ROUND]
                total_tc = len(final_response.tool_calls)
                if total_tc > MAX_TOOLS_PER_ROUND:
                    skipped = total_tc - MAX_TOOLS_PER_ROUND
                    messages.append(
                        LLMMessage(
                            role="tool",
                            content=f"⚠️ Пропущено {skipped} инструментов из {total_tc}.",
                            tool_call_id="system",
                            name="system",
                        )
                    )

                for tc in tool_calls_to_run:
                    yield ("tool_call", tc)

                    # LoopGuard: проверка на повторяющиеся вызовы
                    tool_name = tc.function.name if tc.function else "unknown"
                    tool_args = json.loads(tc.function.arguments) if tc.function else {}
                    warning = loop_guard.record_call(tool_name, tool_args)
                    if warning:
                        messages.append(
                            LLMMessage(
                                role="tool",
                                content=warning,
                                tool_call_id="loop_guard",
                                name="system",
                            )
                        )
                        yield ("system", warning)

                    result = self.tool_registry.execute(tc)

                    # LoopGuard: проверка на последовательные ошибки
                    error_warning = loop_guard.record_result(result)
                    if error_warning:
                        messages.append(
                            LLMMessage(
                                role="tool",
                                content=error_warning,
                                tool_call_id="loop_guard",
                                name="system",
                            )
                        )
                        yield ("system", error_warning)

                    yield ("tool_result", result)

                    messages.append(
                        LLMMessage(
                            role="tool",
                            content=result.content,
                            tool_call_id=result.tool_call_id,
                            name=tc.function.name if tc.function else None,
                        )
                    )

                # Авто-тесты
                if self.auto_test:
                    py_files = self._get_changed_py_files(messages)
                    if py_files:
                        test_result = self._auto_run_tests(py_files)
                        if test_result:
                            messages.append(
                                LLMMessage(
                                    role="tool",
                                    content=test_result,
                                    tool_call_id="auto_test",
                                    name="auto_test",
                                )
                            )

                # Авто-build
                if self.auto_build and self._has_written_files(messages):
                    build_result = self._run_build_command()
                    if build_result:
                        messages.append(
                            LLMMessage(
                                role="tool",
                                content=build_result,
                                tool_call_id="auto_build",
                                name="auto_build",
                            )
                        )

                continue
            else:
                # Финальный текстовый ответ
                if final_response and final_response.content:
                    final_response.content = _detect_and_truncate_repetition(
                        final_response.content
                    )

                # NudgeStrategy: проверка, нужно ли подтолкнуть модель
                if final_response and final_response.content:
                    user_message = ""
                    for msg in messages:
                        if msg.role == "user":
                            user_message = msg.content
                            break

                    last_tool_names = []
                    for msg in reversed(messages):
                        if msg.role == "tool" and msg.name:
                            last_tool_names.append(msg.name)
                            if len(last_tool_names) >= 3:
                                break

                    nudge = NudgeStrategy.should_nudge(
                        final_response.content,
                        {
                            "user_message": user_message,
                            "last_tool_names": last_tool_names,
                        },
                    )
                    if nudge:
                        messages.append(
                            LLMMessage(
                                role="system",
                                content=nudge,
                            )
                        )
                        yield ("nudge", nudge)
                        continue

                yield ("done", final_response)
                return

        yield (
            "done",
            LLMResponse(
                content="❌ Превышен лимит раундов tool calling.",
                model=self.provider.model,
                provider=self.provider.name,
            ),
        )

    def _make_error_response(self, text: str, state: LoopState) -> LLMResponse:
        """Создать ответ с ошибкой."""
        return LLMResponse(
            content=text,
            model=self.provider.model,
            provider=self.provider.name,
        )

    def _make_empty_response(self, state: LoopState) -> LLMResponse:
        """Создать ответ для пустого ответа модели."""
        return LLMResponse(
            content="✅ Готово. Что ещё нужно сделать?",
            model=self.provider.model,
            provider=self.provider.name,
        )

    def _execute_tool_calls(
        self,
        response: LLMResponse,
        state: LoopState,
        loop_guard: LoopGuard,
    ) -> LLMResponse | None:
        """Выполнить инструменты. Возвращает LLMResponse если фатальная ошибка."""
        # Добавляем assistant сообщение с tool_calls
        state.messages.append(
            LLMMessage(
                role="assistant",
                content=response.content,
                tool_calls=response.tool_calls,
            )
        )

        tool_calls_to_run = response.tool_calls[:MAX_TOOLS_PER_ROUND]
        total_tc = len(response.tool_calls)
        if total_tc > MAX_TOOLS_PER_ROUND:
            skipped = total_tc - MAX_TOOLS_PER_ROUND
            state.messages.append(
                LLMMessage(
                    role="tool",
                    content=(
                        f"⚠️ Модель вернула {total_tc} инструментов, "
                        f"но выполняется только {MAX_TOOLS_PER_ROUND}. "
                        f"Пропущено: {skipped}."
                    ),
                    tool_call_id="system",
                    name="system",
                )
            )

        for tc in tool_calls_to_run:
            if self.on_tool_call:
                self.on_tool_call(tc)

            # LoopGuard
            tool_name = tc.function.name if tc.function else "unknown"
            tool_args = json.loads(tc.function.arguments) if tc.function else {}
            warning = loop_guard.record_call(tool_name, tool_args)
            if warning:
                self._add_system_message(state, warning, "loop_guard")

            result = self.tool_registry.execute(tc)

            error_warning = loop_guard.record_result(result)
            if error_warning:
                self._add_system_message(state, error_warning, "loop_guard")

            if self.on_tool_result:
                self.on_tool_result(result)

            state.messages.append(
                LLMMessage(
                    role="tool",
                    content=result.content,
                    tool_call_id=result.tool_call_id,
                    name=tc.function.name if tc.function else None,
                )
            )

        # Авто-тесты
        if self.auto_test:
            py_files = self._get_changed_py_files(state.messages)
            if py_files:
                test_result = self._auto_run_tests(py_files)
                if test_result:
                    self._add_system_message(
                        state, test_result, "auto_test", name="auto_test"
                    )

        # Авто-build
        if self.auto_build and self._has_written_files(state.messages):
            build_result = self._run_build_command()
            if build_result:
                self._add_system_message(
                    state, build_result, "auto_build", name="auto_build"
                )

        return None  # Продолжаем цикл

    def _add_system_message(
        self,
        state: LoopState,
        content: str,
        tool_call_id: str = "system",
        name: str = "system",
    ) -> None:
        """Добавить системное сообщение в историю."""
        state.messages.append(
            LLMMessage(
                role="tool",
                content=content,
                tool_call_id=tool_call_id,
                name=name,
            )
        )

    def _process_text_response(
        self, response: LLMResponse, state: LoopState
    ) -> LLMResponse | None:
        """Обработать текстовый ответ. Возвращает:
        - LLMResponse если это финальный ответ
        - None если нужно продолжить (nudge)
        """
        if response.content:
            response.content = _detect_and_truncate_repetition(response.content)

        # NudgeStrategy
        if response.content:
            user_message = ""
            for msg in reversed(state.messages):
                if msg.role == "user":
                    user_message = msg.content
                    break

            last_tool_names = []
            for msg in reversed(state.messages):
                if msg.role == "tool" and msg.name:
                    last_tool_names.append(msg.name)
                    if len(last_tool_names) >= 3:
                        break

            nudge = NudgeStrategy.should_nudge(
                response.content,
                {
                    "user_message": user_message,
                    "last_tool_names": last_tool_names,
                },
            )
            if nudge:
                state.messages.append(LLMMessage(role="system", content=nudge))
                return None  # Продолжаем цикл с nudge

        return response
