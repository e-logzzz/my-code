"""Tests for project context auto-loading from MY_CODE.md."""
from __future__ import annotations

from pathlib import Path

import pytest

from my_code.project_context import (
    CONTEXT_FILENAMES,
    MAX_CONTEXT_SIZE,
    ProjectContext,
    find_project_context,
    parse_sections,
)


# ============================================================================
# Тесты parse_sections
# ============================================================================


class TestParseSections:
    """Разбиение содержимого MY_CODE.md на секции."""

    def test_empty_content(self):
        """Пустой контент должен вернуть словарь с единственной пустой секцией."""
        result = parse_sections("")
        assert result == {"__header__": ""}

    def test_no_headers(self):
        """Контент без ## заголовков попадает в __header__."""
        content = "Просто строка\n\nЕщё одна строка"
        result = parse_sections(content)
        assert result == {"__header__": "Просто строка\n\nЕщё одна строка"}

    def test_single_header(self):
        """Один ## заголовок."""
        content = "## Стек\n- Python\n- FastAPI"
        result = parse_sections(content)
        assert result == {"Стек": "- Python\n- FastAPI"}

    def test_multiple_headers(self):
        """Несколько ## заголовков."""
        content = (
            "## Стек\n- Python\n\n"
            "## Правила\n- Документируем\n\n"
            "## Тестирование\n- pytest\n"
        )
        result = parse_sections(content)
        assert result == {
            "Стек": "- Python",
            "Правила": "- Документируем",
            "Тестирование": "- pytest",
        }

    def test_header_and_preamble(self):
        """Текст до первого ## заголовка попадает в __header__."""
        content = "Общий комментарий\n\n## Стек\n- Python"
        result = parse_sections(content)
        assert result == {
            "__header__": "Общий комментарий",
            "Стек": "- Python",
        }

    def test_header_without_trailing_newline(self):
        """Обработка контента без завершающего переноса строки."""
        content = "## Стек\n- Python\n## Правила\n- Документируем"
        result = parse_sections(content)
        assert result == {
            "Стек": "- Python",
            "Правила": "- Документируем",
        }

    def test_only_header_no_body(self):
        """Заголовок без содержимого не добавляется (current_lines пуст)."""
        content = "## Пусто\n## Следующий"
        result = parse_sections(content)
        assert result == {}

    def test_triple_backticks_not_confused_with_headers(self):
        """Блоки кода с # не должны ложно распознаваться как заголовки."""
        content = "## Python\n```python\n# это комментарий, не заголовок\n```\n## Конец\nextra"
        result = parse_sections(content)
        assert "Python" in result
        assert "Конец" in result
        assert "# это комментарий, не заголовок" in result["Python"]
        assert "extra" in result["Конец"]


# ============================================================================
# Тесты find_project_context
# ============================================================================


class TestFindProjectContext:
    """Поиск MY_CODE.md в директориях."""

    def test_file_in_current_dir(self, tmp_path: Path):
        """Файл MY_CODE.md найден в текущей директории."""
        ctx_file = tmp_path / "MY_CODE.md"
        ctx_file.write_text("## Стек\n- Python\n## Правила\n- Тесты\n")
        stub = tmp_path / "stub.py"
        stub.write_text("# dummy")

        result = find_project_context(start_path=tmp_path)

        assert result is not None
        assert result.source_path == ctx_file
        assert result.content == "## Стек\n- Python\n## Правила\n- Тесты\n"
        assert result.sections == {
            "Стек": "- Python",
            "Правила": "- Тесты",
        }

    def test_file_in_parent_dir(self, tmp_path: Path):
        """Файл MY_CODE.md найден в родительской директории."""
        sub = tmp_path / "sub" / "inner"
        sub.mkdir(parents=True)
        ctx_file = tmp_path / "MY_CODE.md"
        ctx_file.write_text("## Rules\nBe good\n")

        result = find_project_context(start_path=sub)

        assert result is not None
        assert result.source_path == ctx_file
        assert "Rules" in result.sections

    def test_file_not_found(self, tmp_path: Path):
        """Файл не найден — должен вернуть None."""
        deep = tmp_path / "a" / "b"
        deep.mkdir(parents=True)
        (tmp_path / "some_other_file.txt").write_text("not context")

        result = find_project_context(start_path=deep)

        assert result is None

    def test_file_too_large(self, tmp_path: Path):
        """Файл превышает max_size — пропускается."""
        ctx_file = tmp_path / "MY_CODE.md"
        ctx_file.write_text("x" * 100)
        small_size = 50

        result = find_project_context(start_path=tmp_path, max_size=small_size)

        assert result is None

    def test_file_too_large_falls_back_to_next_filename(self, tmp_path: Path):
        """Если MY_CODE.md слишком большой, ищется CLAUDE.md и т.д."""
        (tmp_path / "MY_CODE.md").write_text("x" * 100)
        fallback = tmp_path / "CLAUDE.md"
        fallback.write_text("## Fallback\ncontent")
        small_size = 80

        result = find_project_context(start_path=tmp_path, max_size=small_size)

        assert result is not None
        assert result.source_path == fallback
        assert "Fallback" in result.sections

    def test_multiple_filenames_priority(self, tmp_path: Path):
        """MY_CODE.md имеет приоритет перед CLAUDE.md."""
        my_code = tmp_path / "MY_CODE.md"
        my_code.write_text("## Primary\ncontent")
        claude = tmp_path / "CLAUDE.md"
        claude.write_text("## Secondary\ncontent")

        result = find_project_context(start_path=tmp_path)

        assert result is not None
        assert result.source_path == my_code
        assert "Primary" in result.sections

    def test_custom_start_path(self, tmp_path: Path):
        """Поиск от указанного start_path, не от cwd."""
        far = tmp_path / "far" / "away"
        far.mkdir(parents=True)
        ctx_file = tmp_path / "MY_CODE.md"
        ctx_file.write_text("## Found\nvia custom path\n")

        result = find_project_context(start_path=far)

        assert result is not None
        assert result.source_path == ctx_file

    def test_start_path_is_file_uses_parent(self, tmp_path: Path):
        """start_path=файл не падает — поиск идёт от родительской директории."""
        ctx_file = tmp_path / "MY_CODE.md"
        ctx_file.write_text("## FileAsPath\nworks\n")
        regular_file = tmp_path / "notes.txt"
        regular_file.write_text("hello")

        result = find_project_context(start_path=regular_file)

        assert result is not None
        assert result.source_path == ctx_file
        assert "FileAsPath" in result.sections

    def test_empty_directory_no_crash(self, tmp_path: Path):
        """Пустая директория без контекстных файлов — None без ошибок."""
        empty = tmp_path / "empty"
        empty.mkdir()

        result = find_project_context(start_path=empty)

        assert result is None

    def test_all_filenames_checked(self, tmp_path: Path):
        """Все имена из CONTEXT_FILENAMES проверяются."""
        for name in CONTEXT_FILENAMES:
            if name == CONTEXT_FILENAMES[0]:
                continue
            ctx_file = tmp_path / name
            ctx_file.write_text(f"## From {name}\ncontent")

        result = find_project_context(start_path=tmp_path)

        assert result is not None
        second_name = CONTEXT_FILENAMES[1]
        assert result.source_path.name == second_name

    def test_unicode_content(self, tmp_path: Path):
        """Содержимое файла в UTF-8 корректно обрабатывается."""
        ctx_file = tmp_path / "MY_CODE.md"
        content = "## Правила\n- Используем кириллицу\n- 🐍 Python\n"
        ctx_file.write_text(content, encoding="utf-8")

        result = find_project_context(start_path=tmp_path)

        assert result is not None
        assert "Правила" in result.sections
        assert "кириллицу" in result.sections["Правила"]
        assert "🐍" in result.sections["Правила"]

    def test_file_with_unicode_decode_error(self, tmp_path: Path):
        """Файл с невалидным UTF-8 пропускается, ищется следующий."""
        my_code = tmp_path / "MY_CODE.md"
        my_code.write_bytes(b"\xff\xfe\x00\xff")
        claude = tmp_path / "CLAUDE.md"
        claude.write_text("## Valid\nutf-8 content\n")

        result = find_project_context(start_path=tmp_path)

        assert result is not None
        assert result.source_path == claude

    def test_oserror_on_read_skips_file(self, tmp_path: Path):
        """Файл, который нельзя прочитать (OSError), пропускается."""
        my_code = tmp_path / "MY_CODE.md"
        my_code.write_text("## Good\ncontent\n")
        my_code.chmod(0o000)
        try:
            result = find_project_context(start_path=tmp_path)
            assert result is None
        finally:
            my_code.chmod(0o644)

    def test_none_start_path_uses_cwd(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        """start_path=None использует Path.cwd()."""
        monkeypatch.chdir(tmp_path)
        ctx_file = tmp_path / "MY_CODE.md"
        ctx_file.write_text("## CWD\nbased\n")

        result = find_project_context(start_path=None)

        assert result is not None
        assert result.source_path == ctx_file


# ============================================================================
# Тесты ProjectContext.to_system_prompt_block
# ============================================================================


class TestProjectContextToSystemPromptBlock:
    """Форматирование ProjectContext в блок system prompt."""

    def test_with_content(self, tmp_path: Path):
        """С непустым содержимым возвращается отформатированный блок."""
        ctx = ProjectContext(
            content="## Стек\n- Python\n",
            source_path=tmp_path / "MY_CODE.md",
            sections={"Стек": "- Python"},
        )

        result = ctx.to_system_prompt_block()

        assert result.startswith("\n[Project Context]\n")
        assert "## Стек\n- Python" in result
        assert "[/Project Context]" in result
        assert "Ниже — контекст текущего проекта" in result

    def test_with_content_trailing_whitespace_stripped(self, tmp_path: Path):
        """Лишние пробелы/переносы по краям контента обрезаются."""
        ctx = ProjectContext(
            content="  \n## Test\ncontent\n  \n",
            source_path=tmp_path / "MY_CODE.md",
            sections={"Test": "content"},
        )

        result = ctx.to_system_prompt_block()

        assert "## Test\ncontent" in result
        assert result.count("\n## Test") == 1

    def test_empty_content(self, tmp_path: Path):
        """С пустым содержимым возвращается пустая строка."""
        ctx = ProjectContext(
            content="",
            source_path=tmp_path / "MY_CODE.md",
            sections={},
        )

        result = ctx.to_system_prompt_block()

        assert result == ""

    def test_content_only_whitespace(self, tmp_path: Path):
        """Контент из одних пробелов не считается пустым (строка непустая)."""
        ctx = ProjectContext(
            content="   \n  \n  ",
            source_path=tmp_path / "MY_CODE.md",
            sections={"__header__": ""},
        )

        result = ctx.to_system_prompt_block()

        assert result.startswith("\n[Project Context]\n")
        assert "[/Project Context]" in result

    def test_no_sections(self, tmp_path: Path):
        """Без секций (пустой словарь) — форматирование от контента не зависит."""
        ctx = ProjectContext(
            content="## Hello\nworld\n",
            source_path=tmp_path / "MY_CODE.md",
            sections={},
        )

        result = ctx.to_system_prompt_block()

        assert "## Hello\nworld" in result

    def test_format_structure(self, tmp_path: Path):
        """Проверка точной структуры выходного блока."""
        ctx = ProjectContext(
            content="## Test\ncontent\n",
            source_path=tmp_path / "MY_CODE.md",
            sections={"Test": "content"},
        )

        result = ctx.to_system_prompt_block()

        expected = (
            "\n[Project Context]\n"
            "Ниже — контекст текущего проекта. Следуй этим правилам "
            "при работе с кодом:\n"
            "## Test\ncontent\n"
            "[/Project Context]"
        )
        assert result == expected


# ============================================================================
# Edge cases
# ============================================================================


class TestEdgeCases:
    """Граничные случаи."""

    def test_unicode_dirname(self, tmp_path: Path):
        """Путь с символами Unicode (кириллица) корректно обрабатывается."""
        unicode_dir = tmp_path / "проект" / "данные"
        unicode_dir.mkdir(parents=True)
        ctx_file = tmp_path / "MY_CODE.md"
        ctx_file.write_text("## Тест\nсодержимое\n")

        result = find_project_context(start_path=unicode_dir)

        assert result is not None
        assert result.source_path == ctx_file

    def test_unicode_filename(self, tmp_path: Path):
        """Имя файла с Unicode внутри контекстного файла корректно."""
        unicode_dir = tmp_path / "数据分析"
        unicode_dir.mkdir()
        ctx_file = unicode_dir / "MY_CODE.md"
        ctx_file.write_text("## 堆栈\n- Python\n- 数据分析\n")

        result = find_project_context(start_path=unicode_dir)

        assert result is not None
        assert result.source_path == ctx_file
        assert "堆栈" in result.sections
        assert "数据分析" in result.sections["堆栈"]

    def test_traversal_stops_at_root(self, tmp_path: Path):
        """Поиск останавливается на корневой директории и не падает."""
        deep = tmp_path / "x" / "y" / "z" / "w"
        deep.mkdir(parents=True)
        assert not any(
            (deep / name).exists()
            for name in CONTEXT_FILENAMES
        )

        result = find_project_context(start_path=deep)

        assert result is None

    def test_deep_directory_no_infinite_loop(self, tmp_path: Path):
        """Глубоко вложенная директория без контекстных файлов — не вечный цикл."""
        very_deep = tmp_path
        for _ in range(50):
            very_deep = very_deep / "nested"
        very_deep.mkdir(parents=True)

        result = find_project_context(start_path=very_deep)

        assert result is None

    def test_max_size_boundary(self, tmp_path: Path):
        """Файл ровно MAX_CONTEXT_SIZE байт — читается, превышает — нет."""
        ctx_file = tmp_path / "MY_CODE.md"
        content = "## Boundary\ntest\n"
        ctx_file.write_text(content)
        exactly_max = len(content)

        result_ok = find_project_context(start_path=tmp_path, max_size=exactly_max)
        assert result_ok is not None
        assert result_ok.source_path == ctx_file

        result_skip = find_project_context(start_path=tmp_path, max_size=exactly_max - 1)
        assert result_skip is None

    def test_symlink_to_context_file(self, tmp_path: Path):
        """Симлинк на MY_CODE.md должен находиться (is_file() True для симлинка)."""
        real_dir = tmp_path / "real"
        real_dir.mkdir()
        ctx_file = real_dir / "MY_CODE.md"
        ctx_file.write_text("## Symlink\nworks\n")

        link_dir = tmp_path / "linkdir"
        link_dir.mkdir()
        link = link_dir / "MY_CODE.md"
        link.symlink_to(ctx_file)

        result = find_project_context(start_path=link_dir)

        assert result is not None
        assert result.source_path == link
        assert "Symlink" in result.sections
