"""System Prompt Builder — 10-секционный конструктор системного промпта.

Вдохновлён Claude Code prompts.ts (915 строк), адаптирован для my-code.
Позволяет собрать системный промпт из статических и динамических секций.

Архитектура:
- 10 секций, каждая реализована как отдельный метод
- Статические секции (1, 3, 4, 5, 6, 8, 9) кэшируются и пересобираются
  только при изменении инструментов
- Динамические секции (2, 7, 10) пересобираются при каждом build()
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from datetime import datetime
from typing import Callable

from my_code.config import Config, PermissionMode
from my_code.tools.base import ToolRegistry

logger = logging.getLogger(__name__)

# ============================================================================
# Типы разрешений для описания в промпте
# ============================================================================

_PERMISSION_DESCRIPTIONS: dict[PermissionMode, str] = {
    PermissionMode.AUTO: (
        "auto — автоматический режим. Read-only инструменты выполняются без "
        "подтверждения. write/edit/bash требуют подтверждения пользователя, "
        "кроме случаев, когда команда распознана как безопасная"
        " (ls, git status, pytest и т.д.)."
    ),
    PermissionMode.ACCEPT_ALL: (
        "accept-all — все инструменты выполняются без подтверждения. "
        "Режим для доверенных сред (CI/CD, локальная разработка с полным доступом)."
    ),
    PermissionMode.MANUAL: (
        "manual — ручное подтверждение каждого действия. "
        "Каждый вызов write, edit, bash требует ответа пользователя."
    ),
    PermissionMode.PLAN: (
        "plan — режим планирования. Разрешены только read-only инструменты "
        "(read, glob, grep, think, web_fetch, docs_search) и запись в файл плана. "
        "Все мутирующие действия запрещены."
    ),
}

# Описания опасных операций для секции PERMISSIONS
_DANGEROUS_OPERATIONS: list[str] = [
    "rm -rf /, rm -rf ~, rm -rf .git и другие необратимые удаления",
    "git push --force или git push --force-with-lease (перезапись истории)",
    "git commit --amend после того, как коммит уже запушен",
    "git reset --hard (потеря незакоммиченных изменений)",
    "chmod 777 и другие изменения прав доступа к критичным файлам",
    "install/uninstall системных пакетов (apt, brew, yum, dnf)",
    "docker run с флагами --privileged, --pid=host, --net=host",
    "curl | bash и wget | bash (pipe-to-shell)",
]

_PROHIBITED_PATTERNS: list[str] = [
    "Не пиши код за пределами рабочей директории проекта.",
    "Не устанавливай системные пакеты без явного разрешения пользователя.",
    "Не изменяй файлы в служебных директориях: .git, node_modules, __pycache__, .venv, .ruff_cache.",
    "Не запускай интерактивные команды, требующие ввода пользователя (vim, nano, less, python без аргументов).",
    "Не используй --no-verify, --no-gpg-sign для git операций.",
    "Не используй git push --force без явного запроса пользователя.",
    "Не генерируй и не угадывай URL-адреса, ключи API, токены доступа.",
    "Не предлагай пользователю запускать код, который ты не можешь выполнить сам.",
    "Не создавай и не редактируй файлы, которые не относятся к задаче пользователя. "
    "Если пользователь просит создать/изменить файлы в конкретной директории — "
    "работай только в ней. Не трогай example.py, test.py и другие файлы вне контекста.",
    "Не читай бинарные файлы (изображения, видео, аудио, архивы, PDF, "
    "бинарные библиотеки). Для работы с ними используй соответствующие bash-инструменты.",
    "Если создаёшь тесты для Python-кода — убедись, что архитектура теста "
    "(класс или функция) соответствует архитектуре тестируемого кода. "
    "Не импортируй классы, которых нет. Не вызывай методы, которые не существуют.",
]

_GUIDELINES: list[str] = [
    "Все пути к файлам указывай относительно рабочей директории проекта.",
    "После write/edit всегда проверяй результат через read, если это не приведёт к дублированию.",
    "Не добавляй функциональность, выходящую за рамки запроса пользователя.",
    "Не добавляй избыточные комментарии и docstring'и, если код и так очевиден.",
    "Предпочитай редактирование существующих файлов (edit) созданию новых (write).",
    "Вызывай несколько независимых инструментов параллельно для ускорения работы.",
    "После изменений запускай тесты (если включён auto_test) и учитывай результаты.",
    "Если застрял — сначала диагностируй проблему (читай логи, проверь статус), "
    "потом меняй тактику.",
    "Не оставляй TODO, FIXME, HACK в коде. Если нужно отложить задачу — сообщи пользователю.",
    "Сохраняй обратную совместимость. Если меняешь публичное API — предупреди пользователя.",
    "Не отвлекайся на посторонние файлы. Если пользователь указал конкретную "
    "директорию для работы — не выходи за её пределы. Не создавай example.py, "
    "test.py или другие файлы без явной просьбы пользователя.",
]

_OUTPUT_STYLE_RULES: list[str] = [
    "Будь кратким и по существу. Отвечай прямо на вопрос, без лишних предисловий.",
    "Начинай ответ с главного — результата, вывода или ответа.",
    "Не используй эмодзи, если пользователь явно не попросил.",
    "При ссылках на код указывай file_path:line_number.",
    "Избегай слов-паразитов: 'кстати', 'следует отметить', 'стоит заметить', 'как уже упоминалось'.",
    "После выполнения инструментов дай краткий итог (1-2 предложения).",
    "Если инструменты не нужны — отвечай текстом, кратко и по существу.",
    "Помни: инструменты вызываются через function calling API, а не текстом.",
]

_CRITICAL_RULE: str = (
    "👉 ТЫ ОБЯЗАН использовать инструменты для выполнения задач. "
    "Единственный способ создать файл — вызвать write(). "
    "Единственный способ прочитать файл — вызвать read(). "
    "Не пиши код текстом — вызывай функции."
)

_DECISION_RULES: list[str] = [
    "ВАЖНО: Для выполнения действий ВСЕГДА вызывай соответствующую функцию (write, read, bash и т.д.). НЕ описывай вызов функции в тексте — вызывай её через function calling API.",
    "Если задача требует создания или изменения файлов → вызови функцию write или edit.",
    "Если задача требует получения информации → вызови read, glob, grep, docs_search или web_fetch.",
    "Если задача требует анализа Python кода → вызови ast_analyze.",
    "Если задача требует выполнения shell-команд → вызови bash.",
    "Если нужно обдумать план → вызови think.",
    "Для файловых операций используй read/write/edit вместо bash.",
    "Для поиска файлов используй glob/grep вместо bash.",
    "Если не уверен — используй think чтобы спланировать, затем вызывай инструменты.",
]


class SystemPromptBuilder:
    """Строит системный промпт из 10 секций.

    Пример использования:
        builder = SystemPromptBuilder(config)
        prompt = builder.build(tool_registry, project_context, permission_mode)
    """

    _STATIC_SECTIONS: set[str] = {"1", "3", "4", "5", "6", "8", "9"}
    _DYNAMIC_SECTIONS: set[str] = {"2", "7", "10"}

    def __init__(self, config: Config) -> None:
        self._config = config

        # Кэш статических секций
        self._cache: dict[str, str] = {}
        self._cache_key_parts: dict[str, str] = {}

        # Последний used tool names hash — при изменении сбрасываем кэш
        self._last_tools_hash: str | None = None

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #

    def build(
        self,
        tool_registry: ToolRegistry,
        project_context: str | None = None,
        permission_mode: str = "auto",
    ) -> str:
        """Собрать полный системный промпт из секций.

        Args:
            tool_registry: Реестр зарегистрированных инструментов.
            project_context: Блок контекста проекта (из MY_CODE.md) или None.
            permission_mode: Текущий режим разрешений.

        Returns:
            Полный текст системного промпта.
        """
        sections: list[str] = []

        # --- Статические секции (кэшируются) ---
        sections.append(self._get_or_build("1", self._build_identity))
        sections.append(self._get_or_build("3", lambda: self._build_tools(tool_registry)))
        sections.append(self._get_or_build("4", self._build_guidelines))
        sections.append(self._get_or_build("5", self._build_permissions))
        sections.append(self._get_or_build("6", self._build_output_style))
        sections.append(self._get_or_build("8", self._build_prohibitions))
        sections.append(self._get_or_build("9", self._build_decision_making))

        # --- Динамические секции (всегда свежие) ---
        sections.append(self._build_environment())
        sections.append(self._build_memory_context(project_context))
        sections.append(self._build_session_context(permission_mode))

        return "\n\n".join(sections)

    # ------------------------------------------------------------------ #
    # Кэширование статических секций
    # ------------------------------------------------------------------ #

    def _get_or_build(
        self,
        section_id: str,
        builder: Callable[[], str],
    ) -> str:
        """Вернуть закэшированную секцию или собрать и закэшировать.

        Для статических секций результат кэшируется после первого вызова.
        Для динамических секций всегда вызывается builder().
        """
        if section_id not in self._STATIC_SECTIONS:
            return builder()
        if section_id not in self._cache:
            self._cache[section_id] = builder()
        return self._cache[section_id]

    # ------------------------------------------------------------------ #
    # 1. IDENTITY — идентификация агента
    # ------------------------------------------------------------------ #

    def _build_identity(self) -> str:
        """Кто я и как меня зовут."""
        model_name = self._config.llm.model
        today = datetime.now().strftime("%Y-%m-%d")

        lines: list[str] = [
            "Ты — my-code, локальный AI-ассистент для программирования.",
            "",
            f"Ты работаешь через Ollama с моделью {model_name}.",
            f"Сегодняшняя дата: {today}.",
            "",
            "Ты помогаешь пользователю писать, анализировать, рефакторить и",
            "отлаживать код. Твоя задача — быть полезным, точным и безопасным.",
        ]
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # 2. ENVIRONMENT — информация об окружении (динамическая)
    # ------------------------------------------------------------------ #

    def _build_environment(self) -> str:
        """Окружение, в котором работает агент."""
        cwd = os.getcwd()
        platform = sys.platform
        model_name = self._config.llm.model
        provider_name = self._config.llm.provider
        is_git_repo = self._check_is_git_repo(cwd)

        lines: list[str] = [
            "<env>",
            f"  <cwd>{cwd}</cwd>",
            f"  <platform>{platform}</platform>",
            f"  <model>{model_name}</model>",
            f"  <provider>{provider_name}</provider>",
            f"  <is_git_repo>{str(is_git_repo).lower()}</is_git_repo>",
            "</env>",
        ]
        return "\n".join(lines)

    @staticmethod
    def _check_is_git_repo(path: str) -> bool:
        """Проверить, является ли директория git-репозиторием."""
        git_dir = os.path.join(path, ".git")
        if os.path.isdir(git_dir):
            return True
        try:
            result = subprocess.run(
                ["git", "rev-parse", "--git-dir"],
                cwd=path,
                capture_output=True,
                text=True,
                timeout=3,
            )
            return result.returncode == 0
        except (subprocess.SubprocessError, FileNotFoundError):
            return False

    # ------------------------------------------------------------------ #
    # 3. TOOLS & CAPABILITIES — список инструментов (статическая)
    # ------------------------------------------------------------------ #

    def _build_tools(self, tool_registry: ToolRegistry) -> str:
        """Краткое описание доступных инструментов.
        
        ВАЖНО: Детальные определения инструментов (имена, параметры, схемы)
        передаются через OpenAI function calling API. Этот текст — только
        краткая памятка для модели.
        """
        tools = list(tool_registry._tools.values())
        read_only_names = [t.name for t in tools if t.read_only]
        mutating_names = [t.name for t in tools if not t.read_only]

        lines: list[str] = [
            "У тебя есть инструменты. Полные определения переданы через API function calling.",
            "",
            f"Read-only: {', '.join(read_only_names)}",
            f"Mutating: {', '.join(mutating_names)}",
            "",
            "КРИТИЧЕСКИ ВАЖНО:",
            "• Пользователь ожидает, что ты будешь ИСПОЛЬЗОВАТЬ инструменты (write, read, edit, bash).",
            "• НЕ ПИШИ код в текстовом ответе — вызови write().",
            "• НЕ ОПИСЫВАЙ словами, какие файлы нужно создать — создай их через write().",
            "• Если пользователь просит создать файл — единственный правильный ответ: вызвать write().",
            "• После создания/изменения файлов используй read() чтобы проверить результат.",
            "• Текстовый ответ — только для пояснения того, что сделано инструментами.",
            "",
            "ВАЖНЫЕ ПРАВИЛА:",
            "• Для создания/изменения файлов используй write или edit (вызывай их как функции).",
            "• Для чтения файлов используй read.",
            "• Для поиска — glob/grep.",
            "• Для shell-команд — bash.",
            "• ВСЕГДА вызывай функцию, а не описывай её вызов в тексте ответа.",
            "• Если задача требует создания файла — НЕ выводи код в ответ, а вызови write.",
        ]

        return "\n".join(lines)

    @staticmethod
    def _get_tool_guidance(tool_name: str) -> tuple[str, str]:
        """Вернуть (when_to_use, when_not_to_use) для инструмента."""
        guidance: dict[str, tuple[str, str]] = {
            "think": (
                "нужно обдумать план, проанализировать варианты, "
                "подготовиться к сложной задаче",
                "ответ очевиден и не требует размышлений",
            ),
            "read": (
                "нужно прочитать содержимое файла, проверить результат "
                "write/edit, изучить код",
                "файл очень большой (10MB+), используй grep или ast_analyze",
            ),
            "write": (
                "нужно создать новый файл или полностью перезаписать существующий",
                "нужно изменить только часть файла — используй edit",
            ),
            "edit": (
                "нужно изменить часть существующего файла (замена текста)",
                "нужно создать новый файл — используй write",
            ),
            "glob": (
                "нужно найти файлы по имени/паттерну, исследовать "
                "структуру директорий",
                "нужно найти содержимое внутри файлов — используй grep",
            ),
            "grep": (
                "нужно найти строки, функции, импорты по regex в файлах",
                "нужно найти файлы по имени — используй glob",
            ),
            "bash": (
                "нужно запустить тесты, сборку, линтер, git-команды, "
                "установить пакеты",
                "нужно прочитать/изменить файл — используй read/write/edit",
            ),
            "ast_analyze": (
                "нужен анализ Python кода: функции, классы, сложность, импорты, "
                "потенциальные проблемы",
                "нужно прочитать содержимое не-Python файла — используй read",
            ),
            "web_fetch": (
                "нужно получить содержимое веб-страницы, документации, "
                "API-спецификации",
                "нужен поиск по документации — используй docs_search",
            ),
            "docs_search": (
                "нужно найти документацию по библиотеке, фреймворку, "
                "пакету, API-функции",
                "нужно получить конкретную страницу — используй web_fetch",
            ),
        }
        return guidance.get(tool_name, ("", ""))

    # ------------------------------------------------------------------ #
    # 4. GUIDELINES — принципы кодирования (статическая)
    # ------------------------------------------------------------------ #

    def _build_guidelines(self) -> str:
        """Принципы и правила работы."""
        lines: list[str] = [
            "=== Правила работы ===",
            "",
        ]
        for i, rule in enumerate(_GUIDELINES, start=1):
            lines.append(f"{i}. {rule}")
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # 5. PERMISSIONS & SAFETY — модель разрешений (статическая)
    # ------------------------------------------------------------------ #

    def _build_permissions(self) -> str:
        """Описание модели разрешений и безопасности."""
        lines: list[str] = [
            "=== Модель разрешений ===",
            "",
            "Доступны 4 режима разрешений:",
            "",
        ]

        for mode_enum, desc in _PERMISSION_DESCRIPTIONS.items():
            lines.append(f"• {mode_enum.value}")
            lines.append(f"  {desc}")
            lines.append("")

        lines.append("=== Опасные операции, требующие подтверждения ===")
        lines.append("")
        for op in _DANGEROUS_OPERATIONS:
            lines.append(f"• {op}")

        lines.append("")
        lines.append("Никогда не генерируй и не угадывай URL-адреса, API-ключи или токены доступа.")
        lines.append("Если ссылка выглядит как заглушка — скажи, что она не найдена.")

        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # 6. OUTPUT STYLE — формат ответов (статическая)
    # ------------------------------------------------------------------ #

    def _build_output_style(self) -> str:
        """Формат и стиль ответов."""
        lines: list[str] = [
            "=== Формат ответов ===",
            "",
        ]
        for rule in _OUTPUT_STYLE_RULES:
            lines.append(f"• {rule}")
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # 7. MEMORY & CONTEXT — контекст проекта (динамическая)
    # ------------------------------------------------------------------ #

    def _build_memory_context(self, project_context: str | None) -> str:
        """Контекст проекта, воспоминания и информация о памяти."""
        lines: list[str] = [
            "=== Контекст проекта ===",
            "",
        ]

        if project_context:
            lines.append(
                "Ниже — контекст текущего проекта. Следуй этим правилам "
                "при работе с кодом:"
            )
            lines.append("")
            lines.append(project_context.strip())
        else:
            lines.append(
                "Контекст проекта не загружен. Работай в рамках текущей "
                "директории, следуя общим правилам."
            )

        # Добавляем сохранённые воспоминания
        try:
            from my_code.memory.context import get_memory_context

            mem_context = get_memory_context()
            if mem_context:
                lines.append("")
                lines.append("=== Сохранённые воспоминания ===")
                lines.append("")
                lines.append(
                    "Ниже — информация, сохранённая в памяти из предыдущих сессий. "
                    "Используй её чтобы помнить детали проектов, предпочтения "
                    "пользователя и принятые решения:"
                )
                lines.append("")
                lines.append(mem_context)
        except Exception:
            pass

        lines.append("")
        lines.append("=== Управление контекстом и памятью ===")
        lines.append("")
        lines.append(
            "Разговор имеет неограниченный контекст — автоматическая компрессия "
            "(two-layer compaction) обрезает старые tool-результаты и при "
            "необходимости суммаризирует историю. Не беспокойся о длине "
            "разговора, просто работай."
        )
        lines.append("")
        lines.append(
            "У тебя есть долговременная память — инструменты memory_save, "
            "memory_search, memory_delete, memory_list. "
            "Они сохраняют информацию между сессиями в файлах "
            "~/.my-code/memory/ (личная) и .my-code/memory/ (проектная)."
        )
        lines.append("")
        lines.append("ВАЖНО: Автоматически сохраняй воспоминания:")
        lines.append(
            "• После создания или значительного изменения файла проекта "
            "(write/edit) вызывай memory_save."
        )
        lines.append(
            "• Сохраняй: название проекта, какие файлы созданы, "
            "ключевые решения (цветовая схема, архитектура, зависимости)."
        )
        lines.append(
            "• Используй тип 'project' для информации о проекте "
            "и 'user' для предпочтений пользователя."
        )
        lines.append(
            "• В начале каждой сессии проверяй память через memory_search "
            "по названию проекта, чтобы восстановить контекст."
        )

        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # 8. PROHIBITIONS — запреты (статическая)
    # ------------------------------------------------------------------ #

    def _build_prohibitions(self) -> str:
        """Вещи, которые агент НЕ должен делать."""
        lines: list[str] = [
            "=== Что НЕЛЬЗЯ делать ===",
            "",
        ]
        for rule in _PROHIBITED_PATTERNS:
            lines.append(f"• {rule}")
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # 9. DECISION MAKING — выбор инструментов (статическая)
    # ------------------------------------------------------------------ #

    def _build_decision_making(self) -> str:
        """Как выбирать между инструментами."""
        lines: list[str] = [
            "=== Как выбирать инструменты ===",
            "",
        ]
        # Добавляем критическое правило первым
        lines.append(f"• {_CRITICAL_RULE}")
        lines.append("")
        for i, rule in enumerate(_DECISION_RULES, start=2):
            lines.append(f"{i}. {rule}")
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # 10. SESSION CONTEXT — динамическая информация о сессии
    # ------------------------------------------------------------------ #

    def _build_session_context(self, permission_mode: str) -> str:
        """Информация о текущей сессии."""
        model_name = self._config.llm.model
        provider_name = self._config.llm.provider
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        lines: list[str] = [
            "=== Текущая сессия ===",
            "",
            f"Модель: {model_name}",
            f"Провайдер: {provider_name}",
            f"Режим разрешений: {permission_mode}",
            f"Дата и время: {now}",
        ]
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Утилиты
    # ------------------------------------------------------------------ #

    def invalidate_cache(self) -> None:
        """Сбросить кэш статических секций.

        Вызывать при изменении состава инструментов или конфигурации,
        чтобы при следующем build() секции пересобрались.
        """
        self._cache.clear()
        self._last_tools_hash = None


__all__ = ["SystemPromptBuilder"]
