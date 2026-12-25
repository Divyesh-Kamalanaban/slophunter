# Copyright 2026 Slophunter contributors.
"""CI artifact and subprocess failure regression tests."""

import json
import sys
from pathlib import Path

from defusedxml.ElementTree import parse

from slophunter.reporting import CheckReport, configure_logging, escape_annotation


def test_artifacts_preserve_failure(tmp_path: Path) -> None:
    """Artifacts preserve failure.

    :param tmp_path: Isolated temporary test directory.
    """
    report = CheckReport(configure_logging("off", None))
    result = report.run([sys.executable, "-c", "raise SystemExit(7)"], tmp_path)
    expected_code = 7
    assert result.returncode == expected_code
    report.write(str(tmp_path / "result.json"), str(tmp_path / "result.xml"))
    assert json.loads((tmp_path / "result.json").read_text())["failed"] == 1
    assert parse(tmp_path / "result.xml").getroot().attrib["failures"] == "1"


def test_timeout_is_failure(tmp_path: Path) -> None:
    """Timeout is failure.

    :param tmp_path: Isolated temporary test directory.
    """
    report = CheckReport(configure_logging("off", None), timeout=0.01)
    result = report.run([sys.executable, "-c", "import time; time.sleep(2)"], tmp_path)
    expected_code = 2
    assert result.returncode == expected_code


def test_file_logging(tmp_path: Path) -> None:
    """File logging.

    :param tmp_path: Isolated temporary test directory.
    """
    destination = tmp_path / "check.log"
    report = CheckReport(configure_logging("info", str(destination)))
    report.record("fixture", 0, "hello")
    assert "hello" in destination.read_text()


def test_annotation_escaping() -> None:
    """Annotation escaping."""
    assert escape_annotation("%\r\n::error::bad") == "%25%0D%0A::error::bad"
