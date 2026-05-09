"""Tests for the formatting module — can_format, ruff_format.

Использует monkeypatch для subprocess.run, чтобы тесты работали
независимо от того, установлен ruff или нет.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from my_code.tools.formatting import FormatResult, can_format, ruff_format


class TestCanFormat:
    """Проверка can_format — определения, можно ли форматировать файл."""

    def test_py_file_returns_true(self):
        """.py файл должен возвращать True."""
        assert can_format("script.py") is True
        assert can_format(Path("script.py")) is True

    def test_txt_file_returns_false(self):
        """.txt файл должен возвращать False."""
        assert can_format("notes.txt") is False

    def test_markdown_file_returns_false(self):
        """.md файл должен возвращать False."""
        assert can_format("readme.md") is False

    def test_no_extension_returns_false(self):
        """Файл без расширения должен возвращать False."""
        assert can_format("Makefile") is False

    def test_capital_py_extension_returns_false(self):
        """.PY (верхний регистр) не совпадает, возвращает False."""
        assert can_format("script.PY") is False


class TestRuffFormatNonPython:
    """ruff_format с файлами не .py."""

    def test_non_py_returns_not_formatted(self):
        """Не-.py файл должен сразу вернуть formatted=False."""
        result = ruff_format(Path("notes.txt"))
        assert isinstance(result, FormatResult)
        assert result.formatted is False
        assert result.error is None


class TestRuffFormatNotInstalled:
    """Поведение когда ruff не установлен (FileNotFoundError)."""

    def test_ruff_not_found_returns_no_error(self, monkeypatch):
        """FileNotFoundError от subprocess (ruff отсутствует) не должен
        пробрасываться — возвращаем formatted=False, error=None."""

        def mock_run(*args, **kwargs):
            raise FileNotFoundError("ruff not found")

        monkeypatch.setattr(subprocess, "run", mock_run)
        result = ruff_format(Path("test.py"))

        assert result.formatted is False
        assert result.error is None


class TestRuffFormatAlreadyFormatted:
    """Файл уже отформатирован (ruff --check возвращает 0)."""

    def test_already_formatted_returns_false(self, monkeypatch):
        """Если ruff --check завершился с кодом 0, файл не трогаем."""

        def mock_run(args, **kwargs):
            return subprocess.CompletedProcess(args, returncode=0, stdout="", stderr="")

        monkeypatch.setattr(subprocess, "run", mock_run)
        result = ruff_format(Path("test.py"))

        assert result.formatted is False


class TestRuffFormatNeedsFormatting:
    """Файл требует форматирования — ruff исправляет."""

    def test_needs_formatting_returns_formatted(self, monkeypatch):
        """Первый вызов (--check) → 1, второй (format) → 0 → formatted=True."""
        call_count = 0

        def mock_run(args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return subprocess.CompletedProcess(args, returncode=1, stdout="", stderr="")
            return subprocess.CompletedProcess(args, returncode=0, stdout="", stderr="")

        monkeypatch.setattr(subprocess, "run", mock_run)
        result = ruff_format(Path("test.py"))

        assert result.formatted is True
        assert "отформатирован" in result.diff

    def test_extra_args_forwarded_to_check(self, monkeypatch):
        """Дополнительные аргументы передаются в оба вызова ruff."""
        calls: list[list[str]] = []

        def mock_run(args, **kwargs):
            calls.append(list(args))
            if "--check" in args:
                return subprocess.CompletedProcess(args, returncode=1, stdout="", stderr="")
            return subprocess.CompletedProcess(args, returncode=0, stdout="", stderr="")

        monkeypatch.setattr(subprocess, "run", mock_run)
        ruff_format(Path("test.py"), extra_args="--line-length 100")

        assert len(calls) == 2
        assert "--line-length" in calls[0] and "100" in calls[0]
        assert "--line-length" in calls[1] and "100" in calls[1]


class TestRuffFormatFailures:
    """Ошибки при форматировании."""

    def test_format_command_fails(self, monkeypatch):
        """Если format завершился с ненулевым кодом, возвращаем
        formatted=False и текст ошибки из stderr."""
        call_count = 0

        def mock_run(args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return subprocess.CompletedProcess(args, returncode=1, stdout="", stderr="")
            return subprocess.CompletedProcess(
                args, returncode=2, stdout="", stderr="SyntaxError: invalid syntax",
            )

        monkeypatch.setattr(subprocess, "run", mock_run)
        result = ruff_format(Path("test.py"))

        assert result.formatted is False
        assert "SyntaxError" in result.error

    def test_timeout_expired(self, monkeypatch):
        """TimeoutExpired при форматировании."""
        def mock_run(*args, **kwargs):
            raise subprocess.TimeoutExpired(cmd=args[0], timeout=30)

        monkeypatch.setattr(subprocess, "run", mock_run)
        result = ruff_format(Path("test.py"))

        assert result.formatted is False
        assert "Timeout" in result.error

    def test_generic_exception_caught(self, monkeypatch):
        """Любое другое исключение оборачивается в FormatResult с ошибкой."""
        def mock_run(*args, **kwargs):
            raise RuntimeError("непредвиденная ошибка")

        monkeypatch.setattr(subprocess, "run", mock_run)
        result = ruff_format(Path("test.py"))

        assert result.formatted is False
        assert "непредвиденная ошибка" in result.error


class TestEdgeCases:
    """Граничные случаи."""

    def test_file_not_found_error_handled(self, monkeypatch):
        """FileNotFoundError (не ruff, а сам файл) — обрабатывается
        в общем except и возвращает formatted=False с ошибкой stderr."""
        call_count = 0

        def mock_run(args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return subprocess.CompletedProcess(args, returncode=1, stdout="", stderr="")
            return subprocess.CompletedProcess(
                args, returncode=1, stdout="",
                stderr="file not found: /no/such/file.py",
            )

        monkeypatch.setattr(subprocess, "run", mock_run)
        result = ruff_format(Path("/no/such/file.py"))

        assert result.formatted is False
        assert "file not found" in (result.error or "").lower()

    def test_empty_extra_args(self, monkeypatch):
        """Пустая строка extra_args не ломает вызов."""
        call_count = 0

        def mock_run(args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return subprocess.CompletedProcess(args, returncode=1, stdout="", stderr="")
            return subprocess.CompletedProcess(args, returncode=0, stdout="", stderr="")

        monkeypatch.setattr(subprocess, "run", mock_run)
        result = ruff_format(Path("test.py"), extra_args="")

        assert result.formatted is True

    def test_format_result_dataclass(self):
        """Проверка создания FormatResult."""
        r1 = FormatResult(formatted=True)
        assert r1.formatted is True
        assert r1.diff == ""
        assert r1.error is None

        r2 = FormatResult(formatted=False, diff="no changes", error="some error")
        assert r2.formatted is False
        assert r2.diff == "no changes"
        assert r2.error == "some error"

    def test_can_format_with_path_object(self, tmp_path: Path):
        """can_format принимает Path объект."""
        py_file = tmp_path / "script.py"
        txt_file = tmp_path / "notes.txt"

        py_file.write_text("x=1\n")
        txt_file.write_text("hello\n")

        assert can_format(py_file) is True
        assert can_format(txt_file) is False
