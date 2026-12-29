"""Which other changed files a path in a report can mean.

The rule: if a path can mean several files, and a change adds or edits more than one of them, it is
open which one the results are about. Only a report that surely has the other file, or a start that
the rest of the report proves, settles it. Where a file lies and what it says about itself do not:
whoever adds a file chooses both.
"""

import posixpath
import re
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from mutov.paths import common_end, is_absolute

FREE_FOLDERS = (".kt", ".kts", ".scala", ".sc", ".groovy")
"""Files of these languages can lie outside of a folder for their package."""


@dataclass(frozen=True)
class Reading:
    """What the paths of one report were taken to mean."""

    kind: str
    homes: Sequence[str]
    found: Mapping[str, str]
    packaged: Mapping[str, str] = field(default_factory=dict)
    """The paths that lack the source folder, each with its real form. They speak for themselves,
    as one report can be about several modules."""
    unclear: Collection[str] = ()
    lost: Collection[str] = ()


class Doubts:
    def __init__(
        self, changed: Collection[str], added: Collection[str], exists: Callable[[str], bool],
        read: Callable[[str], str | None],
    ) -> None:
        """exists: also true for files that the change deletes."""
        self._changed, self._added = changed, added
        self._exists, self._read = exists, read

    def others(self, readings: Collection[Reading]) -> dict[str, set[str]]:
        """The changed files that each path could mean too, if no report surely has them."""
        by_name: dict[str, list[str]] = {}
        for changed in self._changed:
            by_name.setdefault(posixpath.basename(changed), []).append(changed)
        doubts: dict[str, set[str]] = {}
        for reading in readings:
            known = {
                place for other in readings if other.kind == reading.kind
                for path, place in other.found.items() if self._is_sure(other, path, place)
            }
            for path in {*reading.found, *reading.unclear, *reading.lost}:
                file = reading.found.get(path)
                for rival in by_name.get(posixpath.basename(path), []):
                    if rival not in known | {file} and self._is_open(reading, path, file, rival):
                        doubts.setdefault(path, set()).add(rival)
        return doubts

    def _is_sure(self, reading: Reading, path: str, file: str) -> bool:
        """Unless the file says that it is in another package."""
        if path not in reading.packaged:
            return True
        text = self._read(file) or ""
        named = _named_package(text)
        package = reading.packaged[path].rpartition("/")[0].replace("/", ".")
        return bool(named) and named == package or "package" not in _words(text)

    def _is_open(self, reading: Reading, path: str, file: str | None, rival: str) -> bool:
        if file and file not in self._added:
            if rival not in self._added:
                return False  # Then the change does not decide what the path means.
            if path not in reading.packaged or file not in self._changed:
                return _is_nearer(rival, file, reading.homes)
            # The code can have moved to the new file, with something else left in its place.
        if path in reading.packaged:
            return self._can_be_in_package(rival, reading.packaged[path])
        if not is_absolute(path) and not _ends_with(rival, path) and not _ends_with(path, rival):
            return False
        if file is None:
            return path not in reading.lost  # refuse_lost has its own rule for these.
        return not self._is_ruled_out(reading, path, file, rival)

    def _can_be_in_package(self, rival: str, path: str) -> bool:
        if _ends_with(rival, path):
            return True
        if not rival.endswith(FREE_FOLDERS):
            return False
        # There are many ways to write a package, but each one holds all parts of its name.
        text = self._read(rival)
        package = path.rpartition("/")[0]
        named = _named_package(text or "").replace(".", "/")
        if named and _ends_with(rival.rpartition("/")[0], named):
            return False  # Its folder and its text agree on another package.
        return text is None or not package.isascii() or _words(package) <= _words(text)

    def _is_ruled_out(self, reading: Reading, path: str, file: str, rival: str) -> bool:
        """All paths of the report start in one place. An older file proves that place, if the path
        of that file would mean nothing in the place where the rival is."""
        mine, other = _start(path, file), _start(path, rival)
        paths = [each for each in reading.found if each not in reading.packaged]
        if any(_moved(each, mine) != reading.found[each] for each in paths):
            return False
        return any(
            reading.found[each] not in self._added and self._exists(reading.found[each])
            and not ((there := _moved(each, other)) and self._exists(there))
            for each in paths
        )


def _named_package(text: str) -> str:
    """Scala can spread the name over several lines."""
    return ".".join(re.findall(r"^[ \t]*package[ \t]+([\w.`]+)", text, re.M)).replace("`", "")


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text))


def _is_nearer(one: str, other: str, homes: Iterable[str]) -> bool:
    """Whether a file shares a closer folder with the report."""
    near = (home for home in homes if home and (one.startswith(home) or other.startswith(home)))
    longest = max(near, key=len, default="")
    return bool(longest) and not other.startswith(longest)


def _ends_with(path: str, end: str) -> bool:
    return path == end or path.endswith(f"/{end}")


def _start(path: str, file: str) -> tuple[str, str]:
    """The start of a path that is taken away, and what takes its place."""
    shared = common_end(path, file)
    return path[: len(path) - shared], file[: len(file) - shared]


def _moved(path: str, start: tuple[str, str]) -> str | None:
    return start[1] + path[len(start[0]) :] if path.startswith(start[0]) else None
