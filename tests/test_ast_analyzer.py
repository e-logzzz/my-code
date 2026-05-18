"""Tests for AST analyzer module: PythonASTAnalyzer."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from my_code.ast_analyzer import (
    ASTAnalysisResult,
    PythonASTAnalyzer,
)


class TestAnalyzeCode:
    """Tests for PythonASTAnalyzer.analyze_code()."""

    def test_detect_functions(self):
        source = textwrap.dedent("""\
            def foo():
                pass

            def bar(x, y):
                return x + y
        """)
        result = PythonASTAnalyzer().analyze_code(source)

        assert len(result.functions) == 2
        assert result.functions[0].name == "foo"
        assert result.functions[0].args == []
        assert result.functions[1].name == "bar"
        assert result.functions[1].args == ["x", "y"]

    def test_detect_classes(self):
        source = textwrap.dedent("""\
            class MyClass:
                def method(self):
                    pass

            class Another:
                pass
        """)
        result = PythonASTAnalyzer().analyze_code(source)

        assert len(result.classes) == 2
        assert result.classes[0].name == "MyClass"
        assert result.classes[0].methods[0].name == "method"
        assert result.classes[1].name == "Another"
        assert result.classes[1].methods == []

    def test_detect_imports(self):
        source = textwrap.dedent("""\
            import os
            import sys as system
            from pathlib import Path
            from collections.abc import Iterable, Mapping
        """)
        result = PythonASTAnalyzer().analyze_code(source)

        assert len(result.imports) == 4
        assert result.imports[0].module == "os"
        assert result.imports[0].is_from is False
        assert result.imports[1].module == "sys"
        assert result.imports[1].names == ["system"]
        assert result.imports[2].module == "pathlib"
        assert result.imports[2].names == ["Path"]
        assert result.imports[2].is_from is True
        assert result.imports[3].module == "collections.abc"
        assert result.imports[3].names == ["Iterable", "Mapping"]

    def test_detect_async_functions(self):
        source = textwrap.dedent("""\
            async def fetch_data():
                return await api_call()

            def sync_func():
                pass
        """)
        result = PythonASTAnalyzer().analyze_code(source)

        assert len(result.functions) == 2
        assert result.functions[0].is_async is True
        assert result.functions[0].name == "fetch_data"
        assert result.functions[1].is_async is False
        assert result.functions[1].name == "sync_func"

    def test_detect_decorators(self):
        source = textwrap.dedent("""\
            @staticmethod
            @some.decorator
            def decorated_func():
                pass

            @cache
            def cached_func():
                pass
        """)
        result = PythonASTAnalyzer().analyze_code(source)

        assert len(result.functions) == 2
        assert result.functions[0].decorators == ["staticmethod", "some.decorator"]
        assert result.functions[1].decorators == ["cache"]

    def test_syntax_error(self):
        source = "def foo(:\n    pass\n"
        result = PythonASTAnalyzer().analyze_code(source)

        assert result.error is not None
        assert len(result.issues) == 1
        assert result.issues[0].rule == "syntax-error"
        assert result.issues[0].severity == "error"

    def test_empty_source(self):
        result = PythonASTAnalyzer().analyze_code("")

        assert result.error is None
        assert result.functions == []
        assert result.classes == []
        assert result.imports == []
        assert result.issues == []
        assert result.total_lines == 0


class TestAnalyze:
    """Tests for PythonASTAnalyzer.analyze()."""

    def test_file_not_found(self):
        result = PythonASTAnalyzer().analyze("/nonexistent/path/file.py")

        assert result.error is not None
        assert "Файл не найден" in result.error
        assert result.total_lines == 0

    def test_non_py_file(self, tmp_path: Path):
        txt_file = tmp_path / "data.txt"
        txt_file.write_text("not python")

        result = PythonASTAnalyzer().analyze(str(txt_file))

        assert result.error is not None
        assert "Не Python файл" in result.error
        assert result.total_lines == 0

    def test_valid_file(self, tmp_path: Path):
        py_file = tmp_path / "test_module.py"
        py_file.write_text("def foo():\n    pass\n")

        result = PythonASTAnalyzer().analyze(str(py_file))

        assert result.error is None
        assert len(result.functions) == 1
        assert result.functions[0].name == "foo"
        assert result.file_path == str(py_file)

    def test_analyze_with_path_object(self, tmp_path: Path):
        py_file = tmp_path / "module.py"
        py_file.write_text("x = 1\n")

        result = PythonASTAnalyzer().analyze(py_file)

        assert result.error is None
        assert result.total_lines == 1


class TestCyclomaticComplexity:
    """Tests for cyclomatic complexity calculation (_calc_cyclomatic_complexity)."""

    def test_simple_function(self):
        source = textwrap.dedent("""\
            def simple():
                pass
        """)
        result = PythonASTAnalyzer().analyze_code(source)

        assert result.functions[0].cyclomatic_complexity == 1

    def test_if_statements(self):
        source = textwrap.dedent("""\
            def with_if(x):
                if x > 0:
                    return 1
                if x < 0:
                    return -1
                return 0
        """)
        result = PythonASTAnalyzer().analyze_code(source)

        assert result.functions[0].cyclomatic_complexity == 3  # 1 base + 2 ifs

    def test_while_loop(self):
        source = textwrap.dedent("""\
            def with_while(n):
                while n > 0:
                    n -= 1
                return n
        """)
        result = PythonASTAnalyzer().analyze_code(source)

        assert result.functions[0].cyclomatic_complexity == 2  # 1 base + 1 while

    def test_for_loop(self):
        source = textwrap.dedent("""\
            def with_for(items):
                for item in items:
                    print(item)
        """)
        result = PythonASTAnalyzer().analyze_code(source)

        assert result.functions[0].cyclomatic_complexity == 2  # 1 base + 1 for

    def test_nested_conditions(self):
        source = textwrap.dedent("""\
            def nested(x, y):
                if x > 0:
                    if y > 0:
                        return 1
                    return 2
                return 0
        """)
        result = PythonASTAnalyzer().analyze_code(source)

        assert result.functions[0].cyclomatic_complexity == 3  # 1 base + 2 ifs

    def test_boolean_operators(self):
        source = textwrap.dedent("""\
            def with_and_or(x, y):
                if x > 0 and y > 0:
                    return 1
                if x < 0 or y < 0:
                    return -1
                return 0
        """)
        result = PythonASTAnalyzer().analyze_code(source)
        # 1 base + 2 ifs + (2-1) and + (2-1) or = 5
        assert result.functions[0].cyclomatic_complexity == 5

    def test_try_except(self):
        source = textwrap.dedent("""\
            def with_except():
                try:
                    risky()
                except ValueError:
                    pass
                except:
                    pass
        """)
        result = PythonASTAnalyzer().analyze_code(source)

        assert result.functions[0].cyclomatic_complexity == 3  # 1 base + 2 excepts

    def test_assert_and_ternary(self):
        source = textwrap.dedent("""\
            def checks(x):
                assert x > 0
                return 1 if x > 10 else 0
        """)
        result = PythonASTAnalyzer().analyze_code(source)
        # 1 base + 1 assert + 1 IfExp (ternary) = 3
        assert result.functions[0].cyclomatic_complexity == 3

    def test_comprehension_with_if(self):
        source = textwrap.dedent("""\
            def filtered(items):
                return [x for x in items if x > 0 if x < 10]
        """)
        result = PythonASTAnalyzer().analyze_code(source)
        # 1 base + 2 ifs in comprehension = 3
        assert result.functions[0].cyclomatic_complexity == 3


class TestIssueDetection:
    """Tests for issue detection rules."""

    def test_function_too_long(self):
        lines = ["def long_func():"]
        lines += [f"    x{i} = {i}" for i in range(52)]
        source = "\n".join(lines)

        result = PythonASTAnalyzer().analyze_code(source)

        issues = [i for i in result.issues if i.rule == "function-too-long"]
        assert len(issues) == 1
        assert "long_func" in issues[0].message
        assert issues[0].severity == "warning"

    def test_high_complexity(self):
        conditions = "\n".join(f"    if x == {i}: pass" for i in range(11))
        source = f"def complex_func(x):\n{conditions}\n    pass\n"

        result = PythonASTAnalyzer().analyze_code(source)

        assert result.functions[0].cyclomatic_complexity >= 11
        issues = [i for i in result.issues if i.rule == "high-complexity"]
        assert len(issues) == 1
        assert "complex_func" in issues[0].message
        assert issues[0].severity == "warning"

    def test_too_many_args(self):
        source = textwrap.dedent("""\
            def too_many(a, b, c, d, e, f):
                pass
        """)
        result = PythonASTAnalyzer().analyze_code(source)

        issues = [i for i in result.issues if i.rule == "too-many-args"]
        assert len(issues) == 1
        assert "6 аргументов" in issues[0].message
        assert issues[0].severity == "warning"

    def test_missing_docstring_public_function(self):
        source = textwrap.dedent("""\
            def public_func():
                pass

            def _private_func():
                pass
        """)
        result = PythonASTAnalyzer().analyze_code(source)

        issues = [i for i in result.issues if i.rule == "missing-docstring"]
        assert len(issues) == 1
        assert "public_func" in issues[0].message
        assert issues[0].severity == "info"

    def test_bare_except(self):
        source = textwrap.dedent("""\
            def risky():
                try:
                    dangerous()
                except:
                    pass
        """)
        result = PythonASTAnalyzer().analyze_code(source)

        issues = [i for i in result.issues if i.rule == "bare-except"]
        assert len(issues) == 1
        assert issues[0].severity == "error"

    def test_bare_except_not_flagged_when_typed(self):
        source = textwrap.dedent("""\
            def safe():
                try:
                    dangerous()
                except ValueError:
                    pass
        """)
        result = PythonASTAnalyzer().analyze_code(source)

        issues = [i for i in result.issues if i.rule == "bare-except"]
        assert len(issues) == 0

    def test_wildcard_import(self):
        source = "from os import *\n"
        result = PythonASTAnalyzer().analyze_code(source)

        issues = [i for i in result.issues if i.rule == "wildcard-import"]
        assert len(issues) == 1
        assert issues[0].severity == "warning"

    def test_normal_import_no_issue(self):
        source = textwrap.dedent("""\
            import os
            from pathlib import Path
        """)
        result = PythonASTAnalyzer().analyze_code(source)

        issues = [i for i in result.issues if i.rule == "wildcard-import"]
        assert len(issues) == 0

    def test_function_with_docstring_no_issue(self):
        source = textwrap.dedent("""\
            def documented():
                \"\"\"This function has a docstring.\"\"\"
                pass
        """)
        result = PythonASTAnalyzer().analyze_code(source)

        issues = [i for i in result.issues if i.rule == "missing-docstring"]
        assert len(issues) == 0


class TestFormatForLLM:
    """Tests for format_for_llm()."""

    def test_without_issues(self):
        source = "def _private():\n    pass\n"
        result = PythonASTAnalyzer().analyze_code(source)
        output = PythonASTAnalyzer().format_for_llm(result)

        assert "Анализ файла:" in output
        assert "Функций: 1" in output
        assert "Проблемы" not in output

    def test_with_issues(self):
        source = "def foo(a, b, c, d, e, f):\n    pass\n"
        result = PythonASTAnalyzer().analyze_code(source)
        output = PythonASTAnalyzer().format_for_llm(result)

        assert "Проблемы" in output
        assert "6 аргументов" in output
        assert "Функций: 1" in output

    def test_with_error(self):
        result = ASTAnalysisResult(
            file_path="test.py",
            functions=[],
            classes=[],
            imports=[],
            issues=[],
            total_lines=0,
            error="Файл не найден: test.py",
        )
        output = PythonASTAnalyzer().format_for_llm(result)

        assert "Ошибка анализа" in output
        assert "Файл не найден" in output

    def test_with_classes_and_imports(self):
        source = textwrap.dedent("""\
            import os
            from pathlib import Path

            class MyClass:
                def method(self):
                    pass
        """)
        result = PythonASTAnalyzer().analyze_code(source)
        output = PythonASTAnalyzer().format_for_llm(result)

        assert "Классы" in output
        assert "MyClass" in output
        assert "Импорты" in output
        assert "os" in output

    def test_empty_result(self):
        result = ASTAnalysisResult(
            file_path="empty.py",
            functions=[],
            classes=[],
            imports=[],
            issues=[],
            total_lines=0,
        )
        output = PythonASTAnalyzer().format_for_llm(result)

        assert "Анализ файла: empty.py" in output


class TestAnalyzeClass:
    """Tests for _analyze_class() (via analyze_code)."""

    def test_class_with_bases(self):
        source = textwrap.dedent("""\
            class Child(Parent, mixins.Mixin):
                pass
        """)
        result = PythonASTAnalyzer().analyze_code(source)

        cls = result.classes[0]
        assert cls.name == "Child"
        assert cls.bases == ["Parent", "mixins.Mixin"]
        assert cls.docstring is None

    def test_class_with_methods(self):
        source = textwrap.dedent("""\
            class Service:
                def start(self):
                    pass

                async def stop(self):
                    pass
        """)
        result = PythonASTAnalyzer().analyze_code(source)

        cls = result.classes[0]
        assert len(cls.methods) == 2
        assert cls.methods[0].name == "start"
        assert cls.methods[0].is_async is False
        assert cls.methods[0].args == ["self"]
        assert cls.methods[1].name == "stop"
        assert cls.methods[1].is_async is True

    def test_class_with_decorators(self):
        source = textwrap.dedent("""\
            @dataclass
            @registry.register
            class Config:
                pass
        """)
        result = PythonASTAnalyzer().analyze_code(source)

        cls = result.classes[0]
        assert cls.decorators == ["dataclass", "registry.register"]
        assert cls.name == "Config"
