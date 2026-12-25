# Copyright 2026 Slophunter contributors.
"""spdlog logging and portable CI result artifacts."""

import json

# Child processes use explicit argument vectors with no shell.
import subprocess  # nosec B404
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

# XML is generated only; no external XML is parsed here.
from xml.etree.ElementTree import Element, ElementTree, SubElement  # nosec B405

from spydlog import spydlog


@dataclass
class CheckResult:
    """One completed gate and its captured diagnostic output.

    :param name: Quality gate name.
    :param returncode: Zero for success, nonzero for failure.
    :param output: Captured stdout and stderr.
    """

    name: str
    returncode: int
    output: str


def configure_logging(level: str, log_file: str | None) -> spydlog.logger:
    """Create stderr and optional file sinks.

    :param level: Minimum logging severity.
    :param log_file: Optional log artifact path.
    :returns: Configured native spdlog logger.
    :raises KeyError: If the logging level is not supported.
    :raises OSError: If the destination directory cannot be created.
    """
    sinks = [spydlog.stderr_sink_mt()]
    if log_file:
        destination = Path(log_file)
        destination.parent.mkdir(parents=True, exist_ok=True)
        sinks.append(spydlog.basic_file_sink_mt(str(destination)))
    logger = spydlog.logger("slophunter", sinks)
    levels = {
        "debug": spydlog.level.debug,
        "info": spydlog.level.info,
        "warning": spydlog.level.warn,
        "error": spydlog.level.err,
        "off": spydlog.level.off,
    }
    logger.set_level(levels[level])
    logger.set_pattern("[%l] %v")
    return logger


def escape_annotation(message: str) -> str:
    """Escape GitHub workflow-command data.

    :param message: Untrusted diagnostic text.
    :returns: Text safe for one workflow command.
    """
    return message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


@dataclass
class CheckReport:
    """Collect tool results without losing failing exit codes.

    :param logger: Native spdlog logger used for diagnostic output.
    :param ci: Annotation mode, either ``none`` or ``github``.
    :param timeout: Maximum seconds allowed per child process.
    :param results: Ordered results accumulated during this run.
    """

    logger: spydlog.logger
    ci: str = "none"
    timeout: float = 300
    results: list[CheckResult] = field(default_factory=list)

    def record(self, name: str, returncode: int, output: str) -> None:
        """Record and log a result.

        :param name: Gate name.
        :param returncode: Process status or one for findings.
        :param output: Diagnostic text.
        """
        self.results.append(CheckResult(name, returncode, output))
        status = "failed" if returncode else "passed"
        message = f"{name}: {status}"
        self.logger.log(
            spydlog.level.err if returncode else spydlog.level.info, message
        )
        if output:
            self.logger.info(output.rstrip())
        if self.ci == "github" and returncode:
            sys.stdout.write(f"::error::{escape_annotation(name + ': ' + status)}\n")
        self.logger.flush()

    def run(
        self,
        command: list[str],
        cwd: Path,
        env: dict[str, str] | None = None,
    ) -> CheckResult:
        """Run a gate with captured output and a finite timeout.

        :param command: Argument vector, never shell text.
        :param cwd: Target project root.
        :param env: Optional child environment.
        :returns: Completed gate result; execution errors use status two.
        """
        name = " ".join(command[1:3])
        message = f"Running {name}"
        self.logger.info(message)
        try:
            # Explicit argv executes the requested checks; shell expansion is disabled.
            result = subprocess.run(  # noqa: S603  # nosec B603
                command,
                cwd=cwd,
                env=env,
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout,
            )
            code, output = result.returncode, result.stdout + result.stderr
        except (OSError, subprocess.TimeoutExpired) as error:
            code, output = 2, str(error)
        self.record(name, code, output)
        return self.results[-1]

    def write(self, json_path: str | None, junit_path: str | None) -> None:
        """Write portable CI artifacts, including successful gates.

        :param json_path: Optional JSON destination.
        :param junit_path: Optional JUnit XML destination.
        :raises OSError: If an artifact cannot be written.
        """
        failed = sum(result.returncode != 0 for result in self.results)
        if json_path:
            path = Path(json_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "failed": failed,
                        "checks": [asdict(result) for result in self.results],
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
        if junit_path:
            suite = Element(
                "testsuite",
                name="slophunter",
                tests=str(len(self.results)),
                failures=str(failed),
            )
            for result in self.results:
                case = SubElement(
                    suite, "testcase", name=result.name, classname="slophunter"
                )
                if result.returncode:
                    SubElement(
                        case, "failure", message="Quality gate failed"
                    ).text = result.output
                SubElement(case, "system-out").text = result.output
            path = Path(junit_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            ElementTree(suite).write(path, encoding="utf-8", xml_declaration=True)
