"""JaCoCo XML coverage reports.

JaCoCo says whether a line ran, not how often, so the hits are 0 or 1. It names a source file by
its package, without the source folder.
"""

from mutov.model import CoverageReport, FileCoverage, InputError
from mutov.parsers import numbers
from mutov.parsers.xml import events


def parse(data: bytes | str) -> CoverageReport:
    groups: list[str] = []
    package = ""
    current: FileCoverage | None = None
    found: dict[str, dict[str, FileCoverage]] = {}
    for event in events(data):
        about = event.attributes
        if event.name == "line" and event.is_start and current is not None:
            _add_line(current, about)
        elif event.name == "sourcefile":
            current = None
            if event.is_start:
                path = "/".join(part for part in (package, about.get("name", "")) if part)
                current = found.setdefault(path, {}).setdefault("/".join(groups), FileCoverage())
        elif event.name == "package" and event.is_start:
            package = about.get("name", "")
        elif event.name == "group":
            groups = [*groups, about.get("name", "")] if event.is_start else groups[:-1]
    report = CoverageReport()
    for path, by_group in found.items():
        for group, coverage in by_group.items():
            # Two modules can have a file with the same package and name.
            name = f"{group}/{path}" if len(by_group) > 1 and group else path
            report.files[name] = coverage
            report.modules[name] = path, group.rpartition("/")[2]
    return report


def _add_line(coverage: FileCoverage, about: dict[str, str]) -> None:
    try:
        line = numbers.line_number(about["nr"])
        ran = numbers.hit_count(about["ci"]) > 0
        taken, missed = (numbers.hit_count(about.get(key, "0")) for key in ("cb", "mb"))
        coverage.keep_most(
            FileCoverage({line: int(ran)}, numbers.branches(line, taken, taken + missed))
        )
    except KeyError as error:
        raise InputError(f"The JaCoCo report has a line without {error}.") from error
    except ValueError as error:
        raise InputError(f"The JaCoCo report has a line that is not valid: {error}.") from error
