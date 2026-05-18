"""Skill system for my-code.

Позволяет определять, загружать и выполнять скиллы — инструкции для LLM,
которые можно вызвать по имени из чата или через tool calling.
"""

from my_code_python.skill.builtin import get_builtin_skills
from my_code_python.skill.executor import SkillExecutor
from my_code_python.skill.loader import (
    SkillDef,
    find_skill,
    load_skills,
    substitute_arguments,
)
from my_code_python.skill.tools import SkillListTool, SkillTool

__all__ = [
    "SkillDef",
    "SkillExecutor",
    "SkillListTool",
    "SkillTool",
    "find_skill",
    "get_builtin_skills",
    "load_skills",
    "substitute_arguments",
]
