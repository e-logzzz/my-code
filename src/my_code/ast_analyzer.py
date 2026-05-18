"""AST-анализ Python кода.

Анализирует Python файлы и возвращает структурированную информацию:
- Функции (аргументы, декораторы, сложность, docstring)
- Классы (методы, базовые классы)
- Импорты
- Потенциальные проблемы (слишком длинные функции, высокая сложность и т.д.)
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class FunctionInfo:
    """Информация о функции."""

    name: str
    line_start: int
    line_end: int
    args: list[str]
    decorators: list[str]
    cyclomatic_complexity: int
    docstring: str | None = None
    is_async: bool = False
    returns: str | None = None


@dataclass
class ClassInfo:
    """Информация о классе."""

    name: str
    line_start: int
    line_end: int
    bases: list[str]
    methods: list[FunctionInfo]
    decorators: list[str] = field(default_factory=list)
    docstring: str | None = None


@dataclass
class ImportInfo:
    """Информация об импорте."""

    module: str
    names: list[str]
    line: int
    is_from: bool = False  # from X import Y vs import X


@dataclass
class Issue:
    """Потенциальная проблема в коде."""

    severity: str  # "error", "warning", "info"
    line: int
    message: str
    rule: str


@dataclass
class ASTAnalysisResult:
    """Результат AST-анализа файла."""

    file_path: str
    functions: list[FunctionInfo]
    classes: list[ClassInfo]
    imports: list[ImportInfo]
    issues: list[Issue]
    total_lines: int
    error: str | None = None


class PythonASTAnalyzer:
    """AST-анализатор Python кода."""

    def analyze(self, file_path: str | Path) -> ASTAnalysisResult:
        """Полный анализ Python файла.

        Args:
            file_path: Путь к .py файлу

        Returns:
            ASTAnalysisResult с полной структурой файла
        """
        path = Path(file_path)
        if not path.exists():
            return ASTAnalysisResult(
                file_path=str(file_path),
                functions=[],
                classes=[],
                imports=[],
                issues=[],
                total_lines=0,
                error=f"Файл не найден: {file_path}",
            )
        if path.suffix != ".py":
            return ASTAnalysisResult(
                file_path=str(file_path),
                functions=[],
                classes=[],
                imports=[],
                issues=[],
                total_lines=0,
                error=f"Не Python файл: {file_path}",
            )

        try:
            source = path.read_text(encoding="utf-8")
        except OSError as e:
            return ASTAnalysisResult(
                file_path=str(file_path),
                functions=[],
                classes=[],
                imports=[],
                issues=[],
                total_lines=0,
                error=f"Ошибка чтения: {e}",
            )

        return self.analyze_code(source, str(file_path))

    def analyze_code(self, source: str, file_path: str = "") -> ASTAnalysisResult:
        """Анализ строки Python кода.

        Args:
            source: Исходный код Python
            file_path: Путь к файлу (для информации)

        Returns:
            ASTAnalysisResult
        """
        try:
            tree = ast.parse(source)
        except SyntaxError as e:
            return ASTAnalysisResult(
                file_path=file_path,
                functions=[],
                classes=[],
                imports=[],
                issues=[
                    Issue(
                        severity="error",
                        line=e.lineno or 0,
                        message=f"SyntaxError: {e.msg}",
                        rule="syntax-error",
                    )
                ],
                total_lines=len(source.splitlines()),
                error=str(e),
            )

        functions: list[FunctionInfo] = []
        classes: list[ClassInfo] = []
        imports: list[ImportInfo] = []
        issues: list[Issue] = []

        for node in ast.iter_child_nodes(tree):
            # Импорты
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(
                        ImportInfo(
                            module=alias.name,
                            names=[alias.asname or alias.name],
                            line=node.lineno,
                            is_from=False,
                        )
                    )

            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                names = [alias.asname or alias.name for alias in node.names]
                imports.append(
                    ImportInfo(
                        module=module,
                        names=names,
                        line=node.lineno,
                        is_from=True,
                    )
                )

            # Функции верхнего уровня
            elif isinstance(node, ast.FunctionDef) or isinstance(
                node, ast.AsyncFunctionDef
            ):
                func_info = self._analyze_function(node)
                functions.append(func_info)
                issues.extend(self._check_function_issues(func_info))

            # Классы
            elif isinstance(node, ast.ClassDef):
                class_info = self._analyze_class(node)
                classes.append(class_info)
                # Проверяем методы класса
                for method in class_info.methods:
                    issues.extend(self._check_function_issues(method))

        # Дополнительные проверки
        issues.extend(self._check_imports(imports))
        issues.extend(self._check_tree_issues(tree))

        total_lines = len(source.splitlines())

        return ASTAnalysisResult(
            file_path=file_path,
            functions=functions,
            classes=classes,
            imports=imports,
            issues=issues,
            total_lines=total_lines,
        )

    def _analyze_function(self, node: ast.AST) -> FunctionInfo:
        """Проанализировать функцию/метод."""
        name = node.name  # type: ignore
        args = [
            arg.arg
            for arg in node.args.args  # type: ignore
        ]
        decorators = [
            self._get_decorator_name(d)
            for d in node.decorator_list  # type: ignore
        ]
        docstring = ast.get_docstring(node)  # type: ignore

        complexity = self._calc_cyclomatic_complexity(node)

        return FunctionInfo(
            name=name,
            line_start=node.lineno,  # type: ignore
            line_end=node.end_lineno or node.lineno,  # type: ignore
            args=args,
            decorators=decorators,
            cyclomatic_complexity=complexity,
            docstring=docstring,
            is_async=isinstance(node, ast.AsyncFunctionDef),
        )

    def _analyze_class(self, node: ast.ClassDef) -> ClassInfo:
        """Проанализировать класс."""
        bases = [self._get_expr_name(b) for b in node.bases]
        decorators = [self._get_decorator_name(d) for d in node.decorator_list]
        docstring = ast.get_docstring(node)

        methods: list[FunctionInfo] = []
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                methods.append(self._analyze_function(item))

        return ClassInfo(
            name=node.name,
            line_start=node.lineno,
            line_end=node.end_lineno or node.lineno,
            bases=bases,
            methods=methods,
            decorators=decorators,
            docstring=docstring,
        )

    def _calc_cyclomatic_complexity(self, node: ast.AST) -> int:
        """Вычислить циклическую сложность МакКейба.

        +1 за каждое: if, while, for, except, and, or, assert,
        ternary (if/else), comprehension with if
        """
        complexity = 1  # Базовая сложность

        for child in ast.walk(node):
            if isinstance(child, (ast.If, ast.While, ast.For, ast.AsyncFor)):
                complexity += 1
            elif isinstance(child, ast.ExceptHandler):
                complexity += 1
            elif isinstance(child, ast.BoolOp):
                # and/or — каждый оператор увеличивает сложность
                complexity += len(child.values) - 1
            elif isinstance(child, ast.Assert):
                complexity += 1
            elif isinstance(child, ast.IfExp):
                # Тернарный оператор: x if cond else y
                complexity += 1
            elif isinstance(child, ast.comprehension) and child.ifs:
                # if в list/dict/set comprehensions
                complexity += len(child.ifs)

        return complexity

    def _get_decorator_name(self, node: ast.AST) -> str:
        """Получить имя декоратора."""
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Attribute):
            return f"{self._get_expr_name(node.value)}.{node.attr}"
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                return node.func.id
            elif isinstance(node.func, ast.Attribute):
                return f"{self._get_expr_name(node.func.value)}.{node.func.attr}"
        return "?"

    def _get_expr_name(self, node: ast.AST | None) -> str:
        """Получить имя выражения."""
        if node is None:
            return "?"
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Attribute):
            return f"{self._get_expr_name(node.value)}.{node.attr}"
        elif isinstance(node, ast.Subscript):
            return f"{self._get_expr_name(node.value)}[...]"
        elif isinstance(node, ast.Call):
            return f"{self._get_expr_name(node.func)}(...)"
        return "?"

    def _check_function_issues(self, func: FunctionInfo) -> list[Issue]:
        """Проверить функцию на потенциальные проблемы."""
        issues: list[Issue] = []
        body_len = func.line_end - func.line_start

        # Слишком длинная функция
        if body_len > 50:
            issues.append(
                Issue(
                    severity="warning",
                    line=func.line_start,
                    message=f"Функция '{func.name}' слишком длинная ({body_len} строк)",
                    rule="function-too-long",
                )
            )

        # Высокая сложность
        if func.cyclomatic_complexity > 10:
            issues.append(
                Issue(
                    severity="warning",
                    line=func.line_start,
                    message=(
                        f"Функция '{func.name}' имеет высокую цикломатическую "
                        f"сложность ({func.cyclomatic_complexity})"
                    ),
                    rule="high-complexity",
                )
            )

        # Слишком много аргументов
        if len(func.args) > 5:
            issues.append(
                Issue(
                    severity="warning",
                    line=func.line_start,
                    message=(
                        f"Функция '{func.name}' имеет {len(func.args)} "
                        f"аргументов (максимум рекомендуется 5)"
                    ),
                    rule="too-many-args",
                )
            )

        # Нет docstring у публичной функции
        if not func.docstring and not func.name.startswith("_"):
            issues.append(
                Issue(
                    severity="info",
                    line=func.line_start,
                    message=f"Публичная функция '{func.name}' без docstring",
                    rule="missing-docstring",
                )
            )

        return issues

    def _check_imports(self, imports: list[ImportInfo]) -> list[Issue]:
        """Проверить импорты."""
        issues: list[Issue] = []

        # Проверяем wildcard импорты
        for imp in imports:
            if imp.is_from and "*" in imp.names:
                issues.append(
                    Issue(
                        severity="warning",
                        line=imp.line,
                        message=f"Wildcard import: from {imp.module} import *",
                        rule="wildcard-import",
                    )
                )

        return issues

    def _check_tree_issues(self, tree: ast.AST) -> list[Issue]:
        """Проверить AST-дерево на проблемы."""
        issues: list[Issue] = []

        for node in ast.walk(tree):
            # Голый except
            if isinstance(node, ast.ExceptHandler):
                if node.type is None:
                    issues.append(
                        Issue(
                            severity="error",
                            line=node.lineno,
                            message="Голый except: укажи конкретное исключение",
                            rule="bare-except",
                        )
                    )

            # Слишком глубокая вложенность
            if isinstance(node, (ast.For, ast.While, ast.If)):
                depth = self._calc_nesting_depth(node)
                if depth > 4:
                    issues.append(
                        Issue(
                            severity="warning",
                            line=node.lineno,
                            message=f"Глубина вложенности {depth} (рекомендуется ≤ 4)",
                            rule="nested-depth",
                        )
                    )

        return issues

    def _calc_nesting_depth(self, node: ast.AST, depth: int = 0) -> int:
        """Вычислить глубину вложенности."""
        max_depth = depth
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.For, ast.While, ast.If, ast.AsyncFor, ast.Try)):
                child_depth = self._calc_nesting_depth(child, depth + 1)
                max_depth = max(max_depth, child_depth)
        return max_depth

    def format_for_llm(self, result: ASTAnalysisResult) -> str:
        """Форматировать результат анализа для передачи LLM.

        Args:
            result: Результат AST-анализа

        Returns:
            Текстовое представление для LLM
        """
        if result.error:
            return f"❌ Ошибка анализа: {result.error}"

        parts: list[str] = [
            f"📊 Анализ файла: {result.file_path}",
            f"   Всего строк: {result.total_lines}",
            f"   Функций: {len(result.functions)}",
            f"   Классов: {len(result.classes)}",
            f"   Импортов: {len(result.imports)}",
        ]

        if result.functions:
            parts.append(f"\n📋 Функции ({len(result.functions)}):")
            for func in result.functions:
                complexity_note = ""
                if func.cyclomatic_complexity > 10:
                    complexity_note = " ⚠️"
                decorators_str = ""
                if func.decorators:
                    decorators_str = f" [@{' @'.join(func.decorators)}]"

                parts.append(
                    f"  • {func.name}({', '.join(func.args)})"
                    f" — строки {func.line_start}-{func.line_end}"
                    f", сложность {func.cyclomatic_complexity}{complexity_note}"
                    f"{' async' if func.is_async else ''}"
                    f"{decorators_str}"
                )

        if result.classes:
            parts.append(f"\n📦 Классы ({len(result.classes)}):")
            for cls in result.classes:
                bases_str = ""
                if cls.bases:
                    bases_str = f"({', '.join(cls.bases)})"
                parts.append(
                    f"  • {cls.name}{bases_str}"
                    f" — строки {cls.line_start}-{cls.line_end}"
                    f", методов: {len(cls.methods)}"
                )

        if result.imports:
            parts.append(f"\n📦 Импорты ({len(result.imports)}):")
            for imp in result.imports:
                if imp.is_from:
                    parts.append(f"  • from {imp.module} import {', '.join(imp.names)}")
                else:
                    parts.append(f"  • import {imp.module}")

        if result.issues:
            parts.append(f"\n⚠️  Проблемы ({len(result.issues)}):")
            for issue in result.issues:
                severity_icon = {
                    "error": "❌",
                    "warning": "⚠️",
                    "info": "ℹ️",
                }.get(issue.severity, "•")
                parts.append(
                    f"  {severity_icon} [{issue.severity}] строка {issue.line}: "
                    f"{issue.message}"
                )

        return "\n".join(parts)
