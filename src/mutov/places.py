"""Finds reports in the places where the supported tools put them by default."""

from pathlib import Path

from mutov.model import InputError
from mutov.words import quoted

# Each row is the output of one tool. Files in a row hold the same results in several formats, so
# only the first one that exists counts. A "*" stands for a folder named after the time of the run,
# and only the last run counts.
COVERAGE = (
    ("coverage/lcov.info", "coverage/cobertura-coverage.xml", "coverage/clover.xml"),  # Istanbul
    ("coverage.lcov", "coverage.xml"),  # coverage.py
    ("lcov.info",),
    ("cobertura.xml", "clover.xml"),
    ("build/logs/cobertura.xml", "build/logs/clover.xml"),  # PHPUnit
    ("build/coverage/cobertura.xml", "build/coverage/clover.xml"),
    ("target/site/jacoco/jacoco.xml",),  # Maven
    ("build/reports/jacoco/test/jacocoTestReport.xml",),  # Gradle
)
MUTATION = (
    ("reports/mutation/mutation.json", "reports/mutation/mutation.html"),  # StrykerJS
    ("StrykerOutput/*/reports/mutation-report.json", "StrykerOutput/*/reports/mutation-report.html"),
    ("infection.html", "build/infection.html", "build/logs/infection.html",
     "build/infection/infection.html"),
    ("target/pit-reports/mutations.xml", "target/pit-reports/*/mutations.xml"),  # Maven
    ("build/reports/pitest/mutations.xml", "build/reports/pitest/*/mutations.xml"),  # Gradle
    ("mutants",),  # mutmut
)


def find(root: Path, kind: str) -> Path:
    """kind: "coverage" or "mutation"."""
    rows = COVERAGE if kind == "coverage" else MUTATION
    found = [place for row in rows if (place := _first(root, row))]
    if len(found) == 1:
        return found[0]
    if found:
        listed = "\n".join(f"  --{kind} {quoted(str(place))}" for place in found)
        raise InputError(f"There is more than one {kind} report. Choose one, or several:\n{listed}")
    looked = "\n".join(f"  {place}" for row in rows for place in row)
    raise InputError(
        f"There is no {kind} report in the usual places below {str(root)!r}.\n"
        f"Run your {'tests with coverage' if kind == 'coverage' else 'mutation tests'} first, or "
        f"name the report with --{kind} FILE. mutov looked for:\n{looked}"
    )


def _first(root: Path, row: tuple[str, ...]) -> Path | None:
    for place in row:
        if matching := sorted(root.glob(place)):
            return matching[-1]
    return None


def is_default(root: Path, report: Path) -> bool:
    """Whether the report lies where a tool puts it that runs in the root."""
    return any(
        report.resolve() == found.resolve()
        for row in (*COVERAGE, *MUTATION) for place in row for found in root.glob(place)
    )
