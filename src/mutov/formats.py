"""Recognises report formats by their content, and says what to do about the wrong file."""

from collections.abc import Callable, Mapping
from typing import TypeVar

from mutov.model import CoverageReport, InputError, MutationReport
from mutov.parsers import clover, cobertura, jacoco, lcov, pit, stryker
from mutov.parsers.xml import events

HEAD = 65_536

CoverageParser = Callable[[bytes], CoverageReport]
MutationParser = Callable[[bytes], MutationReport]
Parser = TypeVar("Parser")


def _text(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise InputError(f"The file is not UTF-8 text: {error}") from error


COVERAGE: Mapping[str, CoverageParser] = {
    "lcov": lambda data: lcov.parse(_text(data)),
    "cobertura": cobertura.parse,
    "clover": clover.parse,
    "jacoco": jacoco.parse,
}
MUTATION: Mapping[str, MutationParser] = {
    "stryker": lambda data: stryker.parse(_text(data)),
    "pit": pit.parse,
}
MUTMUT = "mutmut"  # A folder, so it has no parser for a file.

HINTS = (
    (b"SQLite format 3", "This is a database of coverage.py or mutmut 2. For coverage.py, run "
     "`coverage lcov` and use coverage.lcov. mutov reads mutmut 3, not mutmut 2."),
    (b"\x1f\x8b", "This file is compressed. Unpack it first."),
    (b"\x01\xc0\xc0", "This is JaCoCo's binary data. Run its report goal, for example "
     "`mvn jacoco:report`, and use target/site/jacoco/jacoco.xml."),
    (b"mode: ", "This is a Go coverage profile. Convert it first, for example with gcov2lcov."),
    (b'"statementMap"', "This is Istanbul's own JSON. Add the lcov reporter to Jest, Vitest, nyc "
     "or c8, and use coverage/lcov.info."),
    (b'"escaped"', "This is Infection's own JSON, which has no source positions. Set "
     '"logs": {"html": "infection.html"} in infection.json5 and use that file.'),
    (b"schema.phpunit.de/coverage", "This is PHPUnit's own XML. Use --coverage-cobertura or "
     "--coverage-clover instead."),
    (b'name="mutmut"', "This is a report of mutmut 2. mutov reads the mutants folder of mutmut 3."),
    (b'"executed_lines"', "This is the JSON of coverage.py. Run `coverage lcov` and use "
     "coverage.lcov."),
    (b"<html", "This is an HTML page. For coverage, use the LCOV or XML report of the same tool. "
     "For mutation, use its JSON or XML report."),
)


def detect(data: bytes) -> str | None:
    head = data[:HEAD].removeprefix(b"\xef\xbb\xbf").lstrip()
    if head.startswith((b"<", b"\xff\xfe", b"\xfe\xff")):
        if b"mutation-test-report-app" in data and b"<html" in head.lower():
            return "stryker"
        return None if b"<html" in head[:2000].lower() else _xml(data)
    if head.startswith(b"{"):
        # A run without any files has no mutants either.
        is_empty = len(data) < 1000 and b'"executed_lines"' not in data
        is_stryker = b'"files"' in data and (b'"mutants"' in data or is_empty)
        return "stryker" if is_stryker else None
    if any(line.startswith((b"SF:", b"TN:")) for line in head.split(b"\n")):
        return "lcov"
    return None


def _xml(data: bytes) -> str | None:
    """Looks at the first elements only, so that a large report is not read twice."""
    root = ""
    for count, event in enumerate(events(data)):
        if not event.is_start:
            continue
        if not root:
            root = event.name
            if root == "report":
                return "jacoco"
            if root == "mutations":
                return "pit"
            if root != "coverage":
                return None
            if "line-rate" in event.attributes or "lines-valid" in event.attributes:
                return "cobertura"
        elif event.name == "project":
            return "clover"
        elif event.name in ("sources", "packages"):
            return "cobertura"
        if count > 20:
            break
    return None


def choose(
    kind: str, data: bytes, chosen: str | None, parsers: Mapping[str, Parser]
) -> tuple[str, Parser]:
    """kind: "coverage" or "mutation"."""
    if chosen and chosen in parsers:
        return chosen, parsers[chosen]
    if chosen:
        raise InputError(f"This is a file, but {chosen} results are a folder, usually named mutants.")
    found = detect(data)
    if found and found in parsers:
        return found, parsers[found]
    if found:
        other = "mutation" if kind == "coverage" else "coverage"
        raise InputError(f"This is a {found} {other} report, so use it with --{other}.")
    head = data[:HEAD]
    for mark, hint in HINTS:
        if mark in (head if mark.startswith((b'"', b"<", b"schema", b"name")) else head[:16]):
            raise InputError(hint)
    known = ", ".join([*parsers, MUTMUT] if kind == "mutation" else parsers)
    raise InputError(f"This is not a {kind} format that mutov knows ({known}).")
