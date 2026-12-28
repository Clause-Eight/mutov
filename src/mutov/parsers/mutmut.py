"""The "mutants" folder of mutmut 3.

mutmut has no report file. For src/a.py it writes src/a.py.meta, with the exit code of the tests
for each mutant, and src/a.py, which has a copy of each function for each mutant beside the
original. From mutmut 3.9 the .meta file also says which code a mutant changes. For older versions
the place comes from comparing the copies and finding the function in the source file.
"""

import ast
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mutov.evidence import normal
from mutov.model import FileMutation, InputError, Mutant, MutationReport, Status
from mutov.parsers import numbers
from mutov.words import count

# From status_by_exit_code in mutmut 3.10. Any other code is "suspicious" there: the tests ended in
# an unusual way, and mutmut does not count that as killed.
STATUSES: dict[int | None, Status] = {
    0: Status.SURVIVED,
    1: Status.KILLED,
    3: Status.KILLED,
    5: Status.NO_COVERAGE,
    33: Status.NO_COVERAGE,
    34: Status.IGNORED,
    37: Status.COMPILE_ERROR,
    **dict.fromkeys((-24, 24, 36, 152, 255), Status.TIMEOUT),
    **dict.fromkeys((None, 2), Status.PENDING),
}
MUTATOR = "mutmut"  # It does not name its mutators.

Read = Callable[[str], str | None]
Span = tuple[int, int, int, int]
"""Start line, start column, end line, end column. Lines start at 1, columns at 0."""


@dataclass(frozen=True)
class Copy:
    """One mutated copy of a function, compared with the original."""

    original: list[str]
    mutated: list[str]
    first: int
    last: int
    """The changed lines of the original, counted from the start of the function."""


def is_folder(folder: Path) -> bool:
    return any(folder.rglob("*.meta"))


def parse(folder: Path, read_mutated: Read, read_source: Read) -> MutationReport:
    """The two functions read a file below the mutants folder and below the project folder."""
    report = MutationReport()
    lost = 0
    for meta in sorted(folder.rglob("*.meta")):
        name = meta.relative_to(folder).as_posix()
        path = name.removesuffix(".meta")
        text = read_mutated(name)
        about = _load(name, text) if text is not None else {}
        codes = about.get("exit_code_by_key")
        if not isinstance(codes, dict):
            raise InputError(f"{name!r} is not a file of mutmut 3: it has no exit codes.")
        if not codes:
            continue
        file = _File(path, about, read_mutated(path) or "", read_source(path))
        mutants = file.mutants(codes)
        lost += sum(1 for mutant in mutants if not mutant.start_line)
        report.files[path] = FileMutation(mutants, fits=[file.fits], is_comparable=True)
    if lost:
        report.warnings.append(
            f"{count(lost, 'mutant of mutmut has', 'mutants of mutmut have')} no known line, because "
            "the source file was not found or has changed since the run. This counts in the scores only. Run mutmut again, or "
            "use --root to name the project folder."
        )
    return report


def _load(name: str, text: str) -> dict[str, Any]:
    try:
        about = json.loads(text)
    except (ValueError, RecursionError) as error:
        raise InputError(f"{name!r} is not valid JSON: {error}") from error
    return about if isinstance(about, dict) else {}

COPY = re.compile(r"\bdef x(?:_|ǁ[^ǁ]+ǁ)(\w+)__mutmut_orig\b")


class _File:
    def __init__(self, path: str, about: dict[str, Any], mutated: str, source: str | None) -> None:
        self.path = path
        self.spans = {
            key: span
            for key, value in _dictionary(about, "source_span_by_key").items()
            if (span := _span(value))
        }
        mutated, source = normal(mutated), normal(source or "")
        self.mutated = mutated.split("\n")
        self.functions = _functions(mutated)
        self.source = source.split("\n")
        self.places = _functions(source)
        self.ranges: dict[str, tuple[int, int]] = {}
        """Where each function started at the time of the run: the first and last possible line."""

    def mutants(self, codes: dict[str, Any]) -> list[Mutant]:
        copies = {key: self._copy(key) for key in codes}
        starts = self._starts(copies)
        return [
            self._mutant(key, _status(code), copies[key], starts.get(_owner(key)))
            for key, code in codes.items()
        ]

    def _copy(self, key: str) -> Copy | None:
        name = key.rpartition(".")[2]
        original, mutated = self._code(_owner(name) + "__mutmut_orig"), self._code(name)
        if not original or not mutated or original == mutated:
            return None
        first = 0
        while original[first : first + 1] == mutated[first : first + 1]:
            first += 1
        after = 0
        while after < min(len(original), len(mutated)) - first and (
            original[-1 - after] == mutated[-1 - after]
        ):
            after += 1
        return Copy(original, mutated, first, max(first, len(original) - 1 - after))

    def _code(self, name: str) -> list[str]:
        """The lines of a generated function, under the name it has in the source."""
        if name not in self.functions:
            return []
        start, end = self.functions[name]
        lines = self.mutated[start - 1 : end]
        lines[0] = lines[0].replace(name, _short(name), 1)
        return lines

    def _starts(self, copies: dict[str, Copy | None]) -> dict[str, int]:
        """The line of the source file on which each mutated function starts."""
        starts: dict[str, int] = {}
        for key, copy in copies.items():
            owner = _owner(key)
            if copy is None:
                continue
            place = self.places.get(owner.rpartition(".")[2])
            if place and self.source[place[0] - 1 : place[1]] == copy.original:
                starts[owner] = place[0]
            if key in self.spans:
                # Without the source: the changed lines must lie inside the span of each mutant.
                span = self.spans[key]
                low, high = self.ranges.get(owner, (1, numbers.LAST_LINE))
                self.ranges[owner] = max(low, span[0] - copy.first), min(high, span[2] - copy.last)
        # The mutants keep the lines of the run, so the start does too.
        return starts | {owner: low for owner, (low, high) in self.ranges.items() if low == high}

    def fits(self, source: str) -> bool:
        """mutmut keeps an exact copy of each function that it mutates, under another name, and
        all other lines as they were."""
        source = normal(source)
        functions = _find_functions(source)
        if functions is None or not any(line.strip() for line in self.mutated):
            return True
        places, twice = functions
        lines = source.split("\n")
        ranges = {owner.rpartition(".")[2]: found for owner, found in self.ranges.items()}
        for name in self.functions:
            if not name.endswith("__mutmut_orig"):
                continue
            owner = _owner(name)
            if owner in twice:
                continue  # Such as overloads.
            if owner not in places:
                return False
            start, end = places[owner]
            low, high = ranges.get(owner, (start, start))
            if lines[start - 1 : end] != self._code(name) or not low <= start <= high:
                return False
        kept = {COPY.sub(r"def \1", line).rstrip() for line in self.mutated}
        return all(line.rstrip() in kept for line in source.rstrip().split("\n"))

    def _mutant(self, key: str, status: Status, copy: Copy | None, start: int | None) -> Mutant:
        span = self.spans.get(key)
        replacement = None
        if copy and start:
            if span:
                replacement = _replacement(copy, span, start)
            else:
                text = copy.original[copy.last]
                indent = len(copy.original[copy.first]) - len(copy.original[copy.first].lstrip())
                span = (start + copy.first, indent, start + copy.last, len(text))
                end = len(copy.mutated) - (len(copy.original) - 1 - copy.last)
                replacement = "\n".join(copy.mutated[copy.first : end]).lstrip()
        first, start_column, last, end_column = span or (0, 0, 0, 0)
        return Mutant(
            id=key, file=self.path, start_line=first, end_line=last, mutator=MUTATOR,
            replacement=replacement, status=status, description=None,
            start_column=start_column + 1, end_column=end_column + 1,
            has_stable_id=True,
        )


def _replacement(copy: Copy, span: Span, start: int) -> str | None:
    """The code that a mutant has in place of the span."""
    lines = copy.original
    first, last = span[0] - start, span[2] - start
    if not 0 <= first <= last < len(lines):
        return None
    before = "\n".join([*lines[:first], lines[first][: span[1]]])
    after = "\n".join([lines[last][span[3] :], *lines[last + 1 :]])
    text = "\n".join(copy.mutated)
    if len(before) + len(after) > len(text):
        return None
    if not text.startswith(before) or not text.endswith(after):
        return None
    return text[len(before) : len(text) - len(after)]


def _functions(code: str) -> dict[str, tuple[int, int]]:
    """First and last line of each function and method, by the name that mutmut gives it. Names
    that occur twice are left out."""
    found, twice = _find_functions(code) or ({}, set())
    return {name: place for name, place in found.items() if name not in twice}


def _find_functions(code: str) -> tuple[dict[str, tuple[int, int]], set[str]] | None:
    """All functions, and the names that occur twice. mutmut mutates only functions of the module
    and methods of its classes. None if this Python cannot read the code."""
    try:
        module = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    found: dict[str, tuple[int, int]] = {}
    twice: set[str] = set()
    for node in module.body:
        inside = node.body if isinstance(node, ast.ClassDef) else [node]
        for child in inside:
            if not isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            name = child.name
            if "__mutmut_" not in name:
                name = f"xǁ{node.name}ǁ{name}" if isinstance(node, ast.ClassDef) else f"x_{name}"
            if name in found:
                twice.add(name)
            found[name] = child.lineno, child.end_lineno or child.lineno
    return found, twice


def _owner(name: str) -> str:
    return name.rpartition("__mutmut_")[0]


def _short(name: str) -> str:
    owner = _owner(name)
    return owner.rpartition("ǁ")[2] if owner.startswith("xǁ") else owner.removeprefix("x_")


def _status(code: Any) -> Status:
    if code is not None and not isinstance(code, int):
        raise InputError(f"The mutmut folder has an exit code that is not a number: {code!r}.")
    return STATUSES.get(code, Status.RUNTIME_ERROR)


def _dictionary(about: dict[str, Any], key: str) -> dict[str, Any]:
    value = about.get(key)
    return value if isinstance(value, dict) else {}


def _span(value: Any) -> Span | None:
    if not isinstance(value, list) or len(value) != 4:
        return None
    if any(type(n) is not int or not 0 <= n <= numbers.LAST_LINE for n in value):
        return None
    first, start, last, end = value
    return (first, start, last, end) if 1 <= first <= last else None
