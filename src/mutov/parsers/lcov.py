"""LCOV coverage reports."""

from mutov.model import CoverageReport, FileCoverage, InputError
from mutov.parsers import numbers


def parse(text: str) -> CoverageReport:
    report = CoverageReport()
    current: FileCoverage | None = None
    for number, raw in enumerate(text.split("\n"), start=1):
        line = raw.strip()
        kind, _, value = line.partition(":")
        try:
            if kind == "SF":
                if not value:
                    raise ValueError("SF has no path")
                current = report.files.setdefault(value, FileCoverage())
            elif line == "end_of_record":
                current = None
            elif kind in ("DA", "BRDA"):
                if current is None:
                    raise ValueError(f"{kind} outside a file record")
                record = _line(value) if kind == "DA" else _branch(value)
                current.add(record)
        except ValueError as error:
            raise InputError(f"LCOV line {number}: {error}") from error
    if current is not None:
        report.warnings.append("The LCOV report ends in the middle of a file; it may be cut off.")
    return report


def _line(value: str) -> FileCoverage:
    line, hits = value.split(",")[:2]
    return FileCoverage(lines={numbers.line_number(line): numbers.hit_count(hits)})


def _branch(value: str) -> FileCoverage:
    line, block, rest = value.split(",", 2)
    branch, taken = rest.rsplit(",", 1)
    times = 0 if taken == "-" else numbers.hit_count(taken)
    return FileCoverage(branches={(numbers.line_number(line), block, branch): times})
