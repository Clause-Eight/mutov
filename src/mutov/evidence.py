"""Signs that a report was made from another version of a source file.

Old reports can make changed code look tested, so thresholds must not pass with them. A false alarm
would block good code. So only what cannot be true of the present file counts: no file times, and
nothing that some tool does on purpose.
"""

import re
from collections.abc import Callable, Iterable
from pathlib import PurePosixPath

Fits = Callable[[str], bool]
"""Whether a report can have been made from this source."""

# Lines after the end of the file prove nothing here: the compiler gives inlined code such lines.
INLINED = frozenset(".kt .kts .scala .groovy".split())
MODIFIERS = "public|protected|private|static|final|abstract|synchronized|native|strictfp"


def normal(source: str) -> str:
    """Without the differences that editors, git and tools make."""
    return source.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


def same_text(one: str, other: str) -> bool:
    one, other = normal(one).rstrip(), normal(other).rstrip()
    if "\ufffd" in one + other:  # Not UTF-8, and the tool can have read it in another way.
        one, other = (re.sub(r"[^\x00-\x7f]+", "", text) for text in (one, other))
    return one == other


def made_from(reported: str) -> Fits:
    return lambda source: same_text(reported, source)


def is_in_package(source: str, package: str) -> bool:
    """Whether a file of a JVM language says that it is in this package. Only Java wants a folder of
    the same name."""
    found = re.search(r"^[ \t]*package[ \t]+([\w.`]+)", normal(source), re.M)
    return (found[1].replace("`", "") if found else "") == package


def can_have_lines(path: str, numbers: Iterable[int], source: str) -> bool:
    """Whether a tool can have measured these lines."""
    kind = PurePosixPath(path).suffix.lower()
    if kind in INLINED:
        return True
    text = normal(source)
    lines = text.split("\n")
    # Some tools count the end of the file as a line.
    last = max(len(lines), len(text.rstrip().split("\n")) + 1)
    for number in numbers:
        if number > last:
            return False
        # Other tools, such as V8 and PHPUnit, do measure these.
        if kind in (".java", ".py") and 1 <= number <= len(lines) and _is_empty(kind, lines[number - 1]):
            return False
    return True


def _is_empty(kind: str, line: str) -> bool:
    line = line.strip()
    if kind == ".py":
        return not line or line.startswith("#")
    return not line or line.startswith("//")


def declared_before(places: Iterable[tuple[str, int]]) -> Fits:
    """places: Java methods, each with a line of its code. That line cannot come before the
    declaration. Methods that the source does not declare are made by the compiler or a library,
    and some others have the line of their class."""
    first: dict[str, int] = {}
    for name, line in places:
        first[name] = min(line, first.get(name, line))

    def fits(source: str) -> bool:
        text = normal(source)
        if "lombok" in text:
            return True
        declared = {found[1] for found in DECLARATION.finditer(text)} & first.keys()
        lines = text.split("\n")
        # The first mention can be a method of another class, so nothing before it is enough.
        mentioned: dict[str, int] = {}
        for number, line in enumerate(lines, 1):
            for found in CALL.finditer(line):
                mentioned.setdefault(found[1], number)
        return all(
            first[name] >= mentioned.get(name, 0) or TYPE.search(lines[first[name] - 1])
            for name in declared
        )

    return fits


CALL = re.compile(r"\b(\w+)[ \t]*\(")
TYPE = re.compile(r"\b(class|record|enum|interface|object)\b")
DECLARATION = re.compile(rf"^[ \t]*(?:(?:{MODIFIERS})[ \t]+)+[^\n(){{}};=]*?\b(\w+)[ \t]*\(", re.M)
