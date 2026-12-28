"""Clover XML coverage reports, as written by OpenClover, PHPUnit and Istanbul (Jest)."""

from dataclasses import dataclass, field

from mutov.model import CoverageReport, FileCoverage, InputError
from mutov.parsers import numbers
from mutov.parsers.xml import events

PHPUNIT_NAMES = ("Clover Coverage", "OpenClover Coverage")


@dataclass
class _File:
    path: str
    coverage: FileCoverage = field(default_factory=FileCoverage)
    methods: dict[int, int] = field(default_factory=dict)
    """Hits per line with a method declaration. Such a line is not a statement."""
    statements: int = 0
    covered_statements: int = 0


def parse(data: bytes | str) -> CoverageReport:
    report = CoverageReport()
    is_phpunit = False
    left_out = 0
    file: _File | None = None
    parents: list[str] = []
    for event in events(data):
        about = event.attributes
        if not event.is_start:
            parents.pop()
            if event.name == "file" and file is not None:
                if is_phpunit:
                    left_out += _restore(file)
                report.files.setdefault(file.path, FileCoverage()).keep_most(file.coverage)
                file = None
            continue
        if event.name == "project":
            is_phpunit = about.get("name") in PHPUNIT_NAMES
        elif event.name == "file" and "testproject" not in parents:  # OpenClover lists tests too
            path = about.get("path") or about.get("name")
            if not path:
                raise InputError("The Clover report has a file without a name.")
            file = _File(path)
        elif event.name == "line" and file is not None:
            _add_line(file, about)
        elif event.name == "metrics" and file is not None and parents[-1:] == ["file"]:
            file.statements = _count(about, "statements")
            file.covered_statements = _count(about, "coveredstatements")
        parents.append(event.name)
    if left_out:
        report.warnings.append(
            f"PHPUnit counts {left_out} more lines than its Clover report lists, so the line "
            "coverage here differs from its own. This happens to code that shares a line with a "
            "method declaration."
        )
    return report


def _add_line(file: _File, about: dict[str, str]) -> None:
    try:
        line = numbers.line_number(about["num"])
        if about.get("type") == "method":
            file.methods[line] = numbers.hit_count(about.get("count", "0"))
            return
        found = FileCoverage({line: numbers.hit_count(about.get("count", "0"))})
        if about.get("type") == "cond":
            yes, no = (numbers.hit_count(about.get(k, "0")) for k in ("truecount", "falsecount"))
            if "count" in about:  # Istanbul: how many branches were taken, and how many not
                found.branches = numbers.branches(line, yes, yes + no)
            else:  # OpenClover: how often the condition was true, and how often false
                found.lines[line] = yes + no
                number = str(sum(1 for branch in file.coverage.branches if branch[0] == line))
                file.coverage.branches |= {(line, number, "true"): yes, (line, number, "false"): no}
    except KeyError as error:
        raise InputError(f"The Clover report has a line without {error}.") from error
    except ValueError as error:
        raise InputError(f"The Clover report has a line that is not valid: {error}.") from error
    file.coverage.keep_most(found)


def _count(about: dict[str, str], key: str) -> int:
    try:
        return numbers.hit_count(about.get(key, "0"))
    except ValueError:
        return 0


def _restore(file: _File) -> int:
    """PHPUnit lists a line once, so a method written on one line, such as
    "function id(): int { return $this->id; }", is there as a method but not as a statement.
    Its totals still count the statement. The lines are put back only if they explain the totals
    exactly. Returns the number of lines that stay missing.
    """
    lines = file.coverage.lines
    missing = file.statements - len(lines)
    if missing <= 0:
        return 0
    starts = sorted(file.methods)
    ends = [*starts[1:], numbers.LAST_LINE]
    one_line = {
        start: file.methods[start]
        for start, end in zip(starts, ends)
        if not any(start <= line < end for line in lines)
    }
    covered = sum(1 for hits in [*lines.values(), *one_line.values()] if hits)
    if len(one_line) != missing or covered != file.covered_statements:
        return missing
    lines.update(one_line)
    return 0
