# Slophunter

**Strict Python quality checks, from local development to CI.**

![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)
![Development status](https://img.shields.io/badge/status-in%20development-orange)
[![Linting: Ruff](https://img.shields.io/badge/linting-Ruff-D7FF64?logo=ruff&logoColor=black)](https://docs.astral.sh/ruff/)
[![API docs: Sphinx](https://img.shields.io/badge/API%20docs-Sphinx-000000?logo=sphinx&logoColor=white)](#api-documentation)
[![Reports: JSON and JUnit](https://img.shields.io/badge/reports-JSON%20%7C%20JUnit-blue)](#continuous-integration)

Slophunter brings linting, typing, security, dead-code detection, complexity,
and documentation checks into one CLI. Enable tests to measure coverage-based
CRAP scores and identify complex functions that need better tests or refactoring.

> **Status:** Installable from source or a built wheel. Not yet published to
> PyPI. CI templates are included; hosted CI has not been verified. Badges
> describe supported features, not live build results.

[Installation](#installation) · [Quick start](#quick-start) ·
[Checks](#checks) · [CI](#continuous-integration) ·
[API docs](#api-documentation) · [Contributing](#contributing)

## Features

- **One quality gate:** Ruff, ty, Pylint, Bandit, Vulture, and Radon.
- **Structural guardrails:** small functions, explicit annotations, and Sphinx API docstrings.
- **Risk scoring:** optional pytest execution with fresh coverage and CRAP checks.
- **CI output:** JSON, JUnit XML, GitHub annotations, and nonzero failure statuses.
- **Native logging:** spdlog through the `spydlog` Python binding, with console and file output.

## Installation

Requires **Python 3.12 or newer**. Install into the environment containing your
project and its test dependencies.

From a local checkout:

```sh
python -m pip install /path/to/slophunter
```

Or build and install a wheel from the Slophunter repository:

```sh
uv build
python -m pip install dist/slophunter-0.1.0-py3-none-any.whl
```

## Quick start

Run from the project you want to check:

```sh
slophunter .
```

Include tests, fresh coverage, and CRAP scoring:

```sh
slophunter . --tests
```

Save diagnostics and CI reports:

```sh
slophunter . --tests --log-file artifacts/slophunter.log --json-report artifacts/slophunter.json --junit-report artifacts/slophunter.xml
```

Slophunter does not apply source fixes. The `--tests` option executes the target
project's tests. Static analyzers may also use the target project's configuration.

## Checks

| Check | Tool or policy | Default |
| --- | --- | --- |
| Lint and formatting | Ruff | All stable rules, with documented formatter/convention exceptions |
| Type correctness | ty | Target project configuration |
| Code quality, duplication, circular imports | Pylint | Duplicate-code and cyclic-import checks enabled |
| Security | Bandit | Source files; excludes `tests/` |
| Dead code | Vulture | 100% confidence threshold |
| Cyclomatic complexity | Radon | Maximum 10 |
| File size | AST/source inspection | Maximum 500 lines |
| Function size | AST inspection | Maximum 100 lines |
| Function parameters | AST inspection | Maximum five, excluding `self` and `cls` |
| Annotations | AST inspection | Explicit parameter and return annotations |
| Public API documentation | AST inspection | Sphinx parameter/return fields and class constructor documentation |
| Tests and CRAP | pytest + coverage.py + Radon | Opt-in; maximum CRAP score 30 |

Ruff uses the [packaged policy](src/slophunter/ruff.toml). Other analyzers can
use their existing project configuration. The structural checks validate
explicit constructors and dataclass fields, but do not resolve inherited or
dynamically generated constructors.

Discovery excludes `.git`, `.venv`, `venv`, `build`, `dist`, `__pycache__`,
`.tox`, `node_modules`, and `*.egg-info` directories. Other Python files,
including tests, are checked; Bandit's test exclusion is separate.

### CRAP scoring

```text
CRAP = complexity² × (1 − statement coverage)³ + complexity
```

Coverage is a fraction from zero to one. Each test-enabled run uses fresh,
isolated coverage data; existing coverage files are never reused. Only scores
above the configured threshold are reported. Test failures and collecting no
tests both fail the gate.

The score uses **statement coverage**, not branch coverage. Nested-function
line ranges can overlap, so scores are an approximation. Coverage measures
execution, not assertion quality. Static duplicate and import checks likewise
cannot detect every semantic clone or dynamic import cycle.

## CLI reference

```sh
slophunter [path] [options]
python -m slophunter --help
```

| Option | Default | Purpose |
| --- | --- | --- |
| `path` | `.` | Project directory to inspect |
| `--tests` | Off | Run pytest, measure coverage, and check CRAP scores |
| `--max-complexity` | `10` | Maximum cyclomatic complexity |
| `--max-crap` | `30` | Maximum CRAP score |
| `--log-level` | `info` | `debug`, `info`, `warning`, `error`, or `off` |
| `--log-file` | None | Also write logs to a file |
| `--ci` | `none` | Use `github` for workflow failure annotations |
| `--json-report` | None | Write structured results and captured tool output |
| `--junit-report` | None | Write JUnit XML for CI test-report viewers |
| `--timeout` | `300` | Maximum seconds per external command |

Console logs go to stderr without ANSI color. Child output is captured and
logged when each gate finishes. File logging uses the same severity threshold.
GitHub annotations go to stdout.

| Exit code | Meaning |
| --- | --- |
| `0` | All checks passed |
| `1` | A quality gate, test, or tool execution failed |
| `2` | Invalid CLI arguments |

Timeouts count as failures. Reports are written after completed runs, including
failed checks; invalid arguments or interruptions may prevent report creation.

## Continuous integration

Use the supplied templates:

- [GitHub Actions](examples/github-actions.yml): copy to `.github/workflows/slophunter.yml`.
- [GitLab CI](examples/gitlab-ci.yml): incorporate into `.gitlab-ci.yml`.

The templates install Slophunter from this repository. For another project,
install that project's dependencies and a Slophunter wheel from your artifact
store or private package index.

```sh
slophunter . --tests --ci github --json-report artifacts/slophunter.json --junit-report artifacts/slophunter.xml
```

Upload artifacts even when checks fail. JSON preserves tool output and exit
codes; JUnit contains cases for recorded gates and findings. Keep the CLI's
nonzero exit status so failed checks block the CI job.

## API documentation

Public classes, functions, and methods use Sphinx reStructuredText docstrings
for constructor fields, parameters, return values, and relevant errors.

Build the API reference from this repository:

```sh
uv sync --group docs
uv run sphinx-build -W -b html docs build/docs
```

Open `build/docs/index.html`. Documentation sources live in [docs/](docs/index.rst).

## Contributing

Install the development environment and run the same checks used by the package:

```sh
uv sync --group docs
uv run pytest -q
uv run slophunter . --tests --json-report artifacts/self-check.json
uv run sphinx-build -W -b html docs build/docs
uv build
```

Keep changes focused, add regression tests for behavior and failure modes, and
document public APIs with Sphinx field lists. Refactor code to meet the quality
limits rather than weakening the policy. Necessary suppressions must identify
the specific rule and explain why it does not apply.

For a bug report, include the Python version, operating system, command,
relevant diagnostic output, and a minimal reproducer. Remove credentials and
private source data before sharing logs.

## License

A license has not been selected yet. This repository does not currently grant
an open-source license; a license must be added before an open-source release.
