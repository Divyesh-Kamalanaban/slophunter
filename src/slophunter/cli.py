# Copyright 2026 Slophunter contributors.
"""Run strict static checks and optional tests in an installed target environment."""

import argparse
import os
import sys
import tempfile
from pathlib import Path

from coverage import Coverage

from slophunter.analysis import inspect_complexity, inspect_structure
from slophunter.reporting import CheckReport, configure_logging

EXCLUDED = {
    ".git",
    ".venv",
    "venv",
    "build",
    "dist",
    "__pycache__",
    ".tox",
    "node_modules",
}


def _parse_options() -> tuple[argparse.ArgumentParser, argparse.Namespace]:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", default=".")
    parser.add_argument(
        "--tests",
        action="store_true",
        help="Run pytest with fresh coverage and CRAP scoring",
    )
    parser.add_argument("--max-complexity", type=int, default=10)
    parser.add_argument("--max-crap", type=float, default=30)
    parser.add_argument(
        "--log-level",
        choices=["debug", "info", "warning", "error", "off"],
        default="info",
    )
    parser.add_argument("--log-file")
    parser.add_argument("--ci", choices=["none", "github"], default="none")
    parser.add_argument("--json-report")
    parser.add_argument("--junit-report")
    parser.add_argument(
        "--timeout", type=float, default=300, help="Seconds per external gate"
    )
    options = parser.parse_args()
    if not 0 < options.timeout < float("inf"):
        parser.error("Timeout must be finite and positive")
    return parser, options


def _commands(paths: list[Path], root: Path) -> list[list[str]]:
    names = [str(path) for path in paths]
    config = str(Path(__file__).with_name("ruff.toml"))
    return [
        ["ruff", "check", "--config", config, *names],
        ["ruff", "format", "--check", "--config", config, *names],
        ["ty", "check", *names],
        ["pylint", "--enable=duplicate-code,cyclic-import", *names],
        ["vulture", *names, "--min-confidence", "100"],
        [
            "bandit",
            "-q",
            *[
                name
                for name in names
                if "tests" not in Path(name).relative_to(root).parts
            ],
        ],
    ]


def _measure_tests(root: Path, report: CheckReport, temporary: str) -> Coverage | None:
    data_file = str(Path(temporary) / "coverage")
    environment = dict(os.environ, COVERAGE_FILE=data_file)
    report.run(
        [
            sys.executable,
            "-m",
            "coverage",
            "run",
            "--branch",
            f"--source={root}",
            "-m",
            "pytest",
        ],
        cwd=root,
        env=environment,
    )
    if not Path(data_file).exists():
        report.record("coverage", 1, "No fresh coverage produced; CRAP unavailable")
        return None
    coverage = Coverage(data_file=data_file)
    coverage.load()
    return coverage


def _inspect_paths(
    paths: list[Path],
    options: argparse.Namespace,
    report: CheckReport,
    coverage: Coverage | None,
) -> None:
    for path in paths:
        findings = inspect_structure(path)
        try:
            findings += inspect_complexity(
                path, options.max_complexity, coverage, options.max_crap
            )
        except (SyntaxError, OSError) as error:
            report.record("analysis", 1, f"{path}: analysis failed: {error}")
        for finding in findings:
            report.record(
                "structure/complexity",
                1,
                f"{finding.path}:{finding.line}: {finding.message}",
            )


def _source_paths(root: Path) -> list[Path]:
    return sorted(
        path
        for path in root.rglob("*.py")
        if not EXCLUDED.intersection(path.relative_to(root).parts)
        and not any(part.endswith(".egg-info") for part in path.parts)
    )


def main() -> int:
    """Run quality gates using command-line arguments.

    :returns: Zero for success or one when any check fails.
    :raises SystemExit: With code two for invalid command-line usage.
    """
    parser, options = _parse_options()
    root = Path(options.path).resolve()
    if not root.is_dir() or options.max_complexity < 1 or options.max_crap < 1:
        parser.error("Require a directory and positive thresholds")
    paths = _source_paths(root)
    if not paths:
        parser.error("No Python files found")
    report = CheckReport(
        configure_logging(options.log_level, options.log_file),
        options.ci,
        options.timeout,
    )
    for command in _commands(paths, root):
        report.run([sys.executable, "-m", *command], cwd=root)
    with tempfile.TemporaryDirectory(prefix="slophunter-") as temporary:
        coverage = _measure_tests(root, report, temporary) if options.tests else None
        _inspect_paths(paths, options, report, coverage)
    failed = any(result.returncode for result in report.results)
    report.record("summary", int(failed), "Checks completed")
    report.write(options.json_report, options.junit_report)
    return int(failed)
