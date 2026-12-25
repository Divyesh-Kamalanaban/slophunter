# Copyright 2026 Slophunter contributors.
"""Structural guardrails and function-level risk measurements."""

import ast
from dataclasses import dataclass
from pathlib import Path

from coverage import Coverage
from radon.complexity import cc_visit

MAX_FILE_LINES = 500
MAX_FUNCTION_LINES = 100
MAX_PARAMETERS = 5


@dataclass(frozen=True)
class Finding:
    """A source location and actionable diagnostic.

    :param path: Source filename.
    :param line: One-based source line number.
    :param message: Actionable violation description.
    """

    path: str
    line: int
    message: str


def crap_score(complexity: int, coverage: float) -> float:
    """Calculate CRAP from complexity and statement coverage fraction.

    :param complexity: Cyclomatic complexity, at least one.
    :param coverage: Executed statement fraction between zero and one.
    :returns: Change Risk Anti-Patterns score.
    :raises ValueError: If complexity or coverage is outside its valid range.
    """
    if complexity < 1 or not 0 <= coverage <= 1:
        message = "Invalid complexity or coverage"
        raise ValueError(message)
    return complexity**2 * (1 - coverage) ** 3 + complexity


def inspect_structure(path: Path) -> list[Finding]:
    """Check size, annotations, and Sphinx documentation.

    :param path: Python source file.
    :returns: Structural violations, including syntax errors as findings.
    :raises OSError: If the source file cannot be read.
    """
    source = path.read_text(encoding="utf-8-sig")
    findings = []
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        return [Finding(str(path), error.lineno or 1, str(error))]
    if len(source.splitlines()) > MAX_FILE_LINES:
        findings.append(Finding(str(path), 1, "File exceeds 500 lines"))
    for node in ast.walk(tree):
        findings.extend(_class_findings(node, path))
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        messages = _function_messages(node)
        findings.extend(
            Finding(str(path), node.lineno, message) for message in messages
        )
    return findings


def inspect_complexity(
    path: Path, limit: int, coverage: Coverage | None, crap_limit: float
) -> list[Finding]:
    """Measure function complexity and optionally fresh coverage risk.

    :param path: Source to inspect.
    :param limit: Maximum cyclomatic complexity.
    :param coverage: Fresh test coverage, or None when tests are disabled.
    :param crap_limit: Maximum allowed CRAP score.
    :returns: Complexity and CRAP violations exceeding the supplied limits.
    :raises OSError: If the source file cannot be read.
    :raises SyntaxError: If the source is not valid Python.
    """
    findings = []
    blocks = cc_visit(path.read_text(encoding="utf-8-sig"))
    functions = []
    for block in blocks:
        functions.extend(block.methods if hasattr(block, "methods") else [block])
    statements, missing = set(), set()
    if coverage is not None:
        _, lines, _, missed, _ = coverage.analysis2(str(path))
        statements, missing = set(lines), set(missed)
    for function in functions:
        if function.complexity > limit:
            findings.append(
                Finding(
                    str(path),
                    function.lineno,
                    f"Complexity {function.complexity} exceeds {limit}",
                )
            )
        if coverage is not None:
            lines = statements.intersection(
                range(function.lineno, function.endline + 1)
            )
            fraction = len(lines - missing) / len(lines) if lines else 1.0
            score = crap_score(function.complexity, fraction)
            if score > crap_limit:
                findings.append(
                    Finding(
                        str(path),
                        function.lineno,
                        f"CRAP {score:.2f} exceeds {crap_limit}; "
                        f"statement coverage {fraction:.1%}",
                    )
                )
    return findings


def _function_messages(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    parameters = _parameters(node)
    messages = []
    if (node.end_lineno or node.lineno) - node.lineno + 1 > MAX_FUNCTION_LINES:
        messages.append("Function exceeds 100 lines")
    if len(parameters) > MAX_PARAMETERS:
        messages.append("Function exceeds five parameters")
    if node.returns is None or any(arg.annotation is None for arg in parameters):
        messages.append("Missing explicit annotations")
    messages.extend(_function_docs(node, parameters))
    return messages


def _function_docs(
    node: ast.FunctionDef | ast.AsyncFunctionDef, parameters: list[ast.arg]
) -> list[str]:
    messages: list[str] = []
    if not node.name.startswith("_"):
        doc = ast.get_docstring(node) or ""
        if any(f":param {arg.arg}:" not in doc for arg in parameters):
            messages.append("Missing Sphinx parameter documentation")
        returns_none = (
            isinstance(node.returns, ast.Constant) and node.returns.value is None
        )
        if not doc or (not returns_none and ":returns:" not in doc):
            messages.append("Missing Sphinx return documentation or docstring")
    return messages


def _parameters(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.arg]:
    arguments = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
    arguments += [arg for arg in (node.args.vararg, node.args.kwarg) if arg]
    return [arg for arg in arguments if arg.arg not in {"self", "cls"}]


def _class_findings(node: ast.AST, path: Path) -> list[Finding]:
    if not isinstance(node, ast.ClassDef) or node.name.startswith("_"):
        return []
    doc = ast.get_docstring(node) or ""
    fields = _constructor_fields(node)
    messages = []
    if not doc:
        messages.append("Missing public class docstring")
    if any(f":param {name}:" not in doc for name in fields):
        messages.append("Missing Sphinx class parameter documentation")
    return [Finding(str(path), node.lineno, message) for message in messages]


def _constructor_fields(node: ast.ClassDef) -> list[str]:
    for child in node.body:
        if isinstance(child, ast.FunctionDef) and child.name == "__init__":
            return [arg.arg for arg in _parameters(child)]
    if not any(_is_dataclass(decorator) for decorator in node.decorator_list):
        return []
    return [
        child.target.id
        for child in node.body
        if isinstance(child, ast.AnnAssign) and isinstance(child.target, ast.Name)
    ]


def _is_dataclass(node: ast.expr) -> bool:
    decorator = node.func if isinstance(node, ast.Call) else node
    if isinstance(decorator, ast.Name):
        return decorator.id == "dataclass"
    return isinstance(decorator, ast.Attribute) and decorator.attr == "dataclass"
