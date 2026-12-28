"""Cobertura XML coverage reports."""

import re

from mutov.model import CoverageReport, FileCoverage, InputError
from mutov.parsers import numbers
from mutov.parsers.xml import events

CONDITIONS = re.compile(r"\(\s*(\d{1,9})\s*/\s*(\d{1,9})\s*\)")


def parse(data: bytes | str) -> CoverageReport:
    report = CoverageReport()
    path = ""
    own = in_methods = FileCoverage()
    is_in_methods = False
    claimed = 0
    for event in events(data):
        if event.name == "line" and event.is_start:
            _add_line(in_methods if is_in_methods else own, event.attributes)
        elif event.name == "methods":
            is_in_methods = event.is_start
        elif event.name == "coverage" and event.is_start:
            claimed = _claimed_lines(event.attributes)
        elif event.name == "source" and not event.is_start and event.text.strip():
            report.folders.append(event.text.strip())
        elif event.name == "class" and event.is_start:
            path = event.attributes.get("filename", "")
            if not path:
                raise InputError("The Cobertura report has a class without a filename.")
            own, in_methods = FileCoverage(), FileCoverage()
        elif event.name == "class":
            # The lines of the methods repeat those of the class, in some tools with other hits.
            report.files.setdefault(path, FileCoverage()).keep_most(own if own.lines else in_methods)
    listed = sum(len(file.lines) for file in report.files.values())
    if listed < claimed:
        # PHPUnit does this to code outside functions and classes.
        report.warnings.append(
            f"The Cobertura report counts {claimed} lines but lists only {listed}, so the line "
            "coverage here differs from that of the tool that wrote it."
        )
    return report


def _claimed_lines(about: dict[str, str]) -> int:
    try:
        return numbers.hit_count(about.get("lines-valid", "0"))
    except ValueError:
        return 0


def _add_line(coverage: FileCoverage, about: dict[str, str]) -> None:
    try:
        line = numbers.line_number(about["number"])
        found = FileCoverage({line: numbers.hit_count(about["hits"])})
        if conditions := CONDITIONS.search(about.get("condition-coverage", "")):
            found.branches = numbers.branches(line, int(conditions[1]), int(conditions[2]))
    except KeyError as error:
        raise InputError(f"The Cobertura report has a line without {error}.") from error
    except ValueError as error:
        raise InputError(f"The Cobertura report has a line that is not valid: {error}.") from error
    coverage.keep_most(found)
