"""LCOV coverage reports."""

from covmut.model import CoverageReport, FileCoverage, InputError


def looks_like(text: str) -> bool:
    return any(line.startswith(("SF:", "TN:")) for line in text.splitlines())


def parse(text: str) -> CoverageReport:
    report = CoverageReport()
    current: FileCoverage | None = None
    for number, raw in enumerate(text.splitlines(), start=1):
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
    return FileCoverage(lines={_at_least(1, line): _at_least(0, hits)})


def _branch(value: str) -> FileCoverage:
    line, block, rest = value.split(",", 2)
    branch, taken = rest.rsplit(",", 1)
    times = 0 if taken == "-" else _at_least(0, taken)
    return FileCoverage(branches={(_at_least(1, line), block, branch): times})


def _at_least(minimum: int, text: str) -> int:
    number = int(text)
    if number < minimum:
        raise ValueError(f"{number} is less than {minimum}")
    return number
