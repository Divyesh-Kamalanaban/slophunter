# Copyright 2026 Slophunter contributors.
"""Regression tests for structural and risk decisions."""

from pathlib import Path

import pytest
from coverage import Coverage

from slophunter.analysis import crap_score, inspect_complexity, inspect_structure


def test_crap_boundaries() -> None:
    """Crap boundaries."""
    expected_scores = (110, 10, 22.5)
    assert (
        crap_score(10, 0),
        crap_score(10, 1),
        crap_score(10, 0.5),
    ) == expected_scores
    with pytest.raises(ValueError, match="Invalid complexity or coverage"):
        crap_score(1, 1.1)


def test_structure_and_complexity(tmp_path: Path) -> None:
    """Structure and complexity.

    :param tmp_path: Isolated temporary test directory.
    """
    source = tmp_path / "bad.py"
    source.write_text(
        "def choose(a, b, c, d, e, f):\n    if a:\n        return b\n    return c\n"
    )
    messages = [finding.message for finding in inspect_structure(source)]
    assert "Function exceeds five parameters" in messages
    assert "Missing explicit annotations" in messages
    assert inspect_complexity(source, 1, None, 30)


def test_syntax_error(tmp_path: Path) -> None:
    """Syntax error.

    :param tmp_path: Isolated temporary test directory.
    """
    source = tmp_path / "bad.py"
    source.write_text("def (")
    assert inspect_structure(source)


def test_fresh_coverage_changes_crap(tmp_path: Path) -> None:
    """Fresh coverage changes crap.

    :param tmp_path: Isolated temporary test directory.
    """
    source = tmp_path / "branch.py"
    source.write_text(
        "def choose(value):\n    if value:\n        return 1\n    return 0\n"
    )
    measured = Coverage(data_file=str(tmp_path / "coverage"), source=[str(tmp_path)])
    measured.get_data().add_lines({str(source.resolve()): {1}})
    assert any(
        "CRAP" in item.message for item in inspect_complexity(source, 10, measured, 3)
    )


def test_public_sphinx_function_passes(tmp_path: Path) -> None:
    """Public sphinx function passes.

    :param tmp_path: Isolated temporary test directory.
    """
    source = tmp_path / "valid.py"
    source.write_text(
        'def identity(value: int) -> int:\n    """Return value.\n\n'
        "    :param value: Input.\n"
        '    :returns: Input unchanged.\n    """\n    return value\n'
    )
    assert not inspect_structure(source)


def test_public_class_documentation(tmp_path: Path) -> None:
    """Reject undocumented constructor parameters on public classes.

    :param tmp_path: Isolated temporary source directory.
    """
    source = tmp_path / "classes.py"
    source.write_text(
        "from dataclasses import dataclass\n@dataclass\n"
        'class Result:\n    """A result."""\n    value: int\n',
        encoding="utf-8",
    )
    messages = [finding.message for finding in inspect_structure(source)]
    assert "Missing Sphinx class parameter documentation" in messages
