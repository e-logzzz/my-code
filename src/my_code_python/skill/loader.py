"""Skill loader — парсинг .md файлов скиллов.

Поддерживает два уровня переопределения:
1. builtin — встроенные скиллы (в коде)
2. user — ~/.my-code/skills/*.md (пользовательские)
3. project — .my-code/skills/*.md (проектные, наивысший приоритет)
"""

from __future__ import annotations

import json
import logging
import shlex
from dataclasses import dataclass
from pathlib import Path

import yaml

logger = logging.getLogger(__name__)

# =============================================================================
# Data Model
# =============================================================================


@dataclass
class SkillDef:
    """Определение скилла."""

    name: str
    description: str
    prompt: str = ""
    triggers: list[str] | None = None
    tools: list[str] | None = None
    when_to_use: str = ""
    argument_hint: str = ""
    arguments: list[str] | None = None
    model: str = ""
    user_invocable: bool = True
    context: str = "inline"  # "inline" | "fork"
    source: str = "builtin"  # "builtin" | "user" | "project"
    file_path: str = ""

    def __post_init__(self) -> None:
        if self.triggers is None:
            self.triggers = []
        if self.tools is None:
            self.tools = []
        if self.arguments is None:
            self.arguments = []

    def matches(self, name_or_trigger: str) -> bool:
        """Проверить, подходит ли имя или триггер."""
        query = name_or_trigger.strip().lower()
        if self.name.lower() == query:
            return True
        if self.triggers:
            for t in self.triggers:
                if t.lower() == query:
                    return True
        return False


# =============================================================================
# Path resolution
# =============================================================================


def _get_skill_paths() -> list[Path]:
    """Вернуть пути для поиска скиллов: user → project.

    Returns:
        [Path(~/.my-code/skills/), Path(.my-code/skills/)]
    """
    user_dir = Path.home() / ".my-code" / "skills"
    project_dir = Path.cwd() / ".my-code" / "skills"
    return [user_dir, project_dir]


# =============================================================================
# Frontmatter parsing
# =============================================================================


def _parse_frontmatter(text: str) -> tuple[dict, str]:
    """Parse --- YAML frontmatter --- from markdown text.

    Args:
        text: Полный текст .md файла.

    Returns:
        (parsed_dict, body_text) — frontmatter как dict и тело документа.
    """
    text = text.strip()
    if not text.startswith("---"):
        return {}, text

    # Ищем закрывающий ---
    end_idx = text.find("---", 3)
    if end_idx == -1:
        return {}, text

    yaml_block = text[3:end_idx].strip()
    body = text[end_idx + 3 :].strip()

    if not yaml_block:
        return {}, body

    try:
        parsed = yaml.safe_load(yaml_block)
        if not isinstance(parsed, dict):
            logger.warning("Frontmatter is not a dict, ignoring: %s", parsed)
            return {}, body
        return parsed, body
    except yaml.YAMLError as exc:
        logger.warning("Failed to parse frontmatter YAML: %s", exc)
        return _parse_frontmatter_fallback(yaml_block), body


def _parse_frontmatter_fallback(text: str) -> dict:
    """Fallback-парсер frontmatter без yaml.

    Понимает базовые форматы:
    - key: value
    - key: [a, b, c]
    - key: "string"
    """
    result: dict = {}
    for line in text.split("\n"):
        line_stripped = line.strip()
        if not line_stripped or line_stripped.startswith("#"):
            continue
        if ":" not in line_stripped:
            continue
        key, _, value = line_stripped.partition(":")
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        # Парсим значение
        result[key] = _parse_frontmatter_value(value)
    return result


def _parse_frontmatter_value(value: str):
    """Распарсить значение из frontmatter (строка, число, список)."""
    if not value:
        return ""
    if value == "true":
        return True
    if value == "false":
        return False
    if value == "null" or value == "~":
        return None
    # Список: [a, b, c]
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        items = []
        for item in inner.split(","):
            item = item.strip().strip('"').strip("'")
            if item:
                items.append(item)
        return items
    # Строка в кавычках
    if (value.startswith('"') and value.endswith('"')) or (
        value.startswith("'") and value.endswith("'")
    ):
        return value[1:-1]
    # Число
    try:
        if "." in value:
            return float(value)
        return int(value)
    except ValueError:
        return value


def _parse_list_field(value: str) -> list[str]:
    """Parse [a, b, c] or 'a, b, c' into list.

    Args:
        value: Строковое представление списка.

    Returns:
        Список строк.
    """
    if not value or not value.strip():
        return []

    value = value.strip()

    # JSON-подобный список: [a, b, c]
    if value.startswith("[") and value.endswith("]"):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                return [str(item) for item in parsed]
        except (json.JSONDecodeError, TypeError):
            pass
        # Fallback: парсим вручную
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [item.strip().strip('"').strip("'") for item in inner.split(",")]

    # Разделение по запятой: a, b, c
    return [item.strip() for item in value.split(",") if item.strip()]


# =============================================================================
# File parsing
# =============================================================================


def _parse_skill_file(path: Path, source: str = "user") -> SkillDef | None:
    """Parse a .md file into SkillDef.

    Args:
        path: Путь к .md файлу.
        source: Источник ("builtin", "user", "project").

    Returns:
        SkillDef или None при ошибке.
    """
    if not path.exists() or not path.is_file():
        logger.debug("Skill file not found: %s", path)
        return None

    try:
        text = path.read_text(encoding="utf-8")
    except Exception as exc:
        logger.warning("Cannot read skill file %s: %s", path, exc)
        return None

    frontmatter, body = _parse_frontmatter(text)

    if not frontmatter:
        logger.warning("No frontmatter in skill file: %s", path)
        return None

    name = frontmatter.get("name", "")
    if not name:
        logger.warning("Skill file %s has no name in frontmatter", path)
        return None

    # Извлекаем поля с правильными типами
    description = str(frontmatter.get("description", ""))

    triggers_raw = frontmatter.get("triggers", "")
    triggers = (
        _parse_list_field(triggers_raw)
        if isinstance(triggers_raw, str)
        else list(triggers_raw or [])
    )

    tools_raw = frontmatter.get("tools", "")
    tools = (
        _parse_list_field(tools_raw)
        if isinstance(tools_raw, str)
        else list(tools_raw or [])
    )

    arguments_raw = frontmatter.get("arguments", "")
    arguments = (
        _parse_list_field(arguments_raw)
        if isinstance(arguments_raw, str)
        else list(arguments_raw or [])
    )

    return SkillDef(
        name=name,
        description=description,
        prompt=body,
        triggers=triggers,
        tools=tools,
        when_to_use=str(frontmatter.get("when_to_use", "")),
        argument_hint=str(frontmatter.get("argument_hint", "")),
        arguments=arguments,
        model=str(frontmatter.get("model", "")),
        user_invocable=bool(frontmatter.get("user_invocable", True)),
        context=str(frontmatter.get("context", "inline")),
        source=source,
        file_path=str(path),
    )


# =============================================================================
# Loading
# =============================================================================


def load_skills() -> list[SkillDef]:
    """Load skills: builtin → user → project (last wins).

    Returns:
        Список всех загруженных скиллов. При конфликте имён
        приоритет: project > user > builtin.
    """
    from my_code_python.skill.builtin import get_builtin_skills

    # 1. Builtin skills
    skills_map: dict[str, SkillDef] = {}
    for skill in get_builtin_skills():
        skills_map[skill.name] = skill

    # 2. User skills (~/.my-code/skills/*.md)
    user_dir, project_dir = _get_skill_paths()
    _load_from_directory(skills_map, user_dir, "user")

    # 3. Project skills (.my-code/skills/*.md) — наивысший приоритет
    _load_from_directory(skills_map, project_dir, "project")

    return list(skills_map.values())


def _load_from_directory(
    skills_map: dict[str, SkillDef],
    directory: Path,
    source: str,
) -> None:
    """Загрузить скиллы из директории и обновить skills_map.

    Args:
        skills_map: Существующая карта имя→SkillDef.
        directory: Путь к директории со скиллами.
        source: Источник ("user" или "project").
    """
    if not directory.exists() or not directory.is_dir():
        logger.debug("Skills directory not found: %s", directory)
        return

    for md_file in sorted(directory.glob("*.md")):
        skill = _parse_skill_file(md_file, source=source)
        if skill is not None:
            # Перезаписываем существующий (последний имеет приоритет)
            existing = skills_map.get(skill.name)
            if existing:
                logger.debug(
                    "Overriding skill '%s': %s → %s",
                    skill.name,
                    existing.source,
                    skill.source,
                )
            skills_map[skill.name] = skill


# =============================================================================
# Lookup
# =============================================================================


def find_skill(name_or_trigger: str) -> SkillDef | None:
    """Find skill by name or trigger match.

    Args:
        name_or_trigger: Имя скилла или триггерная фраза.

    Returns:
        SkillDef или None, если не найден.
    """
    for skill in load_skills():
        if skill.matches(name_or_trigger):
            return skill
    return None


# =============================================================================
# Argument substitution
# =============================================================================


def substitute_arguments(
    prompt: str,
    args_str: str,
    arg_names: list[str],
) -> str:
    """Replace $ARGUMENTS and named placeholders in prompt.

    Заменяет:
    - $ARGUMENTS → args_str (всё что ввёл пользователь)
    - $1, $2, ... → отдельные аргументы (если args_str разделён пробелами)
    - $name → значение аргумента по имени (если указаны arg_names)

    Args:
        prompt: Исходный промпт с плейсхолдерами.
        args_str: Строка аргументов от пользователя.
        arg_names: Имена аргументов для замены.

    Returns:
        Prompt с подставленными значениями.
    """
    result = prompt

    # $ARGUMENTS → вся строка аргументов
    result = result.replace("$ARGUMENTS", args_str)

    # Разбиваем аргументы на отдельные значения
    parts = shlex_split(args_str) if args_str else []

    # $1, $2, ... → отдельные аргументы
    for i, part in enumerate(parts, start=1):
        result = result.replace(f"${i}", part)

    # $name → по именам (если переданы)
    if arg_names:
        for i, name in enumerate(arg_names):
            value = parts[i] if i < len(parts) else ""
            result = result.replace(f"${name}", value)

    return result


def shlex_split(text: str) -> list[str]:
    """Разделить строку на аргументы как shell (shlex.split).

    Использует shlex.split для корректной работы с кавычками.
    Если парсинг не удался — возвращает split().
    """
    try:
        return shlex.split(text)
    except ValueError:
        return text.split()
