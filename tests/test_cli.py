# Copyright 2026 Slophunter contributors.
"""Exercise CLI orchestration without rerunning external analyzers."""

import json
import sys
from pathlib import Path

import pytest

from slophunter.cli import main
from slophunter.reporting import CheckReport, CheckResult


def _successful_gate(
    self: CheckReport, command: list[str], cwd: Path, env: dict[str, str] | None = None
) -> CheckResult:
    del command, cwd, env
    self.record("fixture tool", 0, "Passed")
    return self.results[-1]


@pytest.mark.parametrize(("source", "expected"), [("x = 1\n", 0), ("def broken(:", 1)])
def test_cli_preserves_structural_status(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    source: str,
    expected: int,
) -> None:
    """Preserve structural failures and write CI artifacts after tool success.

    :param tmp_path: Isolated project directory.
    :param monkeypatch: Scoped argument and tool substitutions.
    :param source: Valid or invalid project source.
    :param expected: Expected overall exit status.
    """
    (tmp_path / "sample.py").write_text(source, encoding="utf-8")
    artifact = tmp_path / "report.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "slophunter",
            str(tmp_path),
            "--log-level",
            "off",
            "--json-report",
            str(artifact),
        ],
    )
    monkeypatch.setattr(CheckReport, "run", _successful_gate)
    assert main() == expected
    report = json.loads(artifact.read_text(encoding="utf-8"))
    assert bool(report["failed"]) == bool(expected)
