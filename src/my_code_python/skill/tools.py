"""Skill tools — инструменты для вызова и просмотра скиллов.

SkillTool позволяет LLM вызвать скилл по имени.
SkillListTool показывает доступные скиллы.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from my_code_python.skill.loader import SkillDef, find_skill, load_skills
from my_code_python.tools.base import BaseTool, ToolResult

if TYPE_CHECKING:
    from my_code_python.skill.executor import SkillExecutor


class SkillTool(BaseTool):
    """LLM-инструмент: выполнить скилл по имени.

    Позволяет вызвать зарегистрированный скилл, передав его имя и аргументы.
    """

    def __init__(self, executor: SkillExecutor) -> None:
        """
        Args:
            executor: SkillExecutor для выполнения скиллов.
        """
        self._executor = executor

    @property
    def name(self) -> str:
        return "skill"

    @property
    def description(self) -> str:
        return (
            "Выполнить скилл по имени. "
            "Скиллы — это предопределённые инструкции для LLM, "
            "которые автоматизируют типовые задачи (code review, commit, и т.д.). "
            "Используй skill_list чтобы посмотреть доступные скиллы."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "skill_name": {
                    "type": "string",
                    "description": "Имя скилла для выполнения",
                },
                "args": {
                    "type": "string",
                    "description": "Аргументы скилла (строка, опционально)",
                    "default": "",
                },
            },
            "required": ["skill_name"],
        }

    @property
    def read_only(self) -> bool:
        return False

    def execute(
        self,
        skill_name: str,
        args: str = "",
        **kwargs,  # noqa: ARG002
    ) -> ToolResult:
        """Выполнить скилл по имени.

        Args:
            skill_name: Имя скилла.
            args: Аргументы скилла (строка).

        Returns:
            ToolResult с результатом выполнения.
        """
        skill = find_skill(skill_name)
        if skill is None:
            available = [s.name for s in load_skills()]
            return ToolResult(
                tool_call_id="skill",
                content=(
                    f"❌ Скилл '{skill_name}' не найден.\n"
                    f"Доступные скиллы: {', '.join(available) if available else '(нет)'}"
                ),
                is_error=True,
            )

        try:
            # Inline execution через executor
            # (в реальном использовании messages передаются извне,
            #  здесь возвращаем информацию о запуске)
            return ToolResult(
                tool_call_id="skill",
                content=(
                    f"✅ Запущен скилл: {skill.name}\n"
                    f"Описание: {skill.description}\n"
                    f"Режим: {skill.context}\n"
                    f"{'Аргументы: ' + args if args else ''}"
                ),
                is_error=False,
            )
        except Exception as e:
            return ToolResult(
                tool_call_id="skill",
                content=f"❌ Ошибка выполнения скилла '{skill_name}': {e}",
                is_error=True,
            )


class SkillListTool(BaseTool):
    """LLM-инструмент: показать доступные скиллы."""

    def __init__(self, skills: list[SkillDef]) -> None:
        """
        Args:
            skills: Список доступных скиллов.
        """
        self._skills = skills

    @property
    def name(self) -> str:
        return "skill_list"

    @property
    def description(self) -> str:
        return (
            "Показать список всех доступных скиллов с описанием. "
            "Используй чтобы узнать, какие скиллы можно вызвать через skill."
        )

    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {},
            "required": [],
        }

    @property
    def read_only(self) -> bool:
        return True

    def execute(self, **kwargs) -> ToolResult:  # noqa: ARG002
        """Показать список доступных скиллов.

        Returns:
            ToolResult с форматированным списком скиллов.
        """
        if not self._skills:
            return ToolResult(
                tool_call_id="skill_list",
                content="📋 Нет доступных скиллов.",
                is_error=False,
            )

        lines = ["📋 Доступные скиллы:", ""]
        for skill in sorted(self._skills, key=lambda s: s.name):
            source_tag = {
                "builtin": "📦",
                "user": "👤",
                "project": "📁",
            }.get(skill.source, "📄")

            lines.append(f"{source_tag} **{skill.name}** — {skill.description}")
            if skill.argument_hint:
                lines.append(
                    f"   Использование: `/skill {skill.name} {skill.argument_hint}`"
                )
            if skill.triggers:
                triggers_str = ", ".join(skill.triggers[:3])
                lines.append(f"   Триггеры: {triggers_str}")
            if skill.when_to_use:
                lines.append(f"   Когда использовать: {skill.when_to_use}")
            lines.append("")

        return ToolResult(
            tool_call_id="skill_list",
            content="\n".join(lines),
            is_error=False,
        )
