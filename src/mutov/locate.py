"""Finds the files that report paths mean.

A report made in a container says /app/src/a.js. A report of one package leaves out the folder of
the package, JaCoCo and PIT leave out src/main/java, and Infection can leave out src. Other
outputs need the path in the project, and two files must never look like one, so this looks for
the files below the root.

The principle: a path means a file only if the project leaves no other choice. The choices are
narrowed only by what is known about the report: it lies in the folder of its package, it was
written for the root, all its paths start in one place, or it names the module. A folder that
merely has more of the paths than another proves nothing, unless it is the only one with all. And a file that the change adds can make
a path unclear, but can never give it another meaning (Meanings).
"""

import os
import posixpath
from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypeVar

from mutov.paths import is_absolute, is_too_long, on_disk, one_form
from mutov.words import quoted

SKIPPED = frozenset(
    "node_modules vendor venv env target build dist out bin obj coverage __pycache__ mutants "
    "mutov-report site-packages StrykerOutput".split()
)
# A folder with one of these is a package, and reports in it are about it.
MANIFESTS = (
    "package.json pom.xml build.gradle build.gradle.kts composer.json pyproject.toml setup.py "
    "setup.cfg go.mod Cargo.toml build.xml build.sbt".split()
)
MOST_FILES = 200_000
MOST_PARTS = 100
"""No real path is longer, and the search tries each part."""

Start = tuple[str, str]
"""The start of a path that is taken away, and the folder that takes its place."""


@dataclass(frozen=True)
class Origin:
    """What is known about a report apart from its paths."""

    homes: Sequence[str] = ("",)
    """The folders around it, the most likely one first. Each is empty or ends with a slash."""
    is_from_root: bool = True
    """A tool wrote it for the root. If not, somebody put it in its folder."""
    modules: Mapping[str, tuple[str, str]] = field(default_factory=dict)
    """The paths that lack the source folder: each with its real form and the module, if known."""


@dataclass
class Places:
    found: dict[str, str] = field(default_factory=dict)
    """The path below the root for each path whose start is known. The file can be gone."""
    unclear: dict[str, list[str]] = field(default_factory=dict)
    """The files that a path could mean, if nothing decides between them."""
    lost: set[str] = field(default_factory=set)
    """Paths without any such file, whose start is unknown."""
    doubtful: dict[str, list[str]] = field(default_factory=dict)
    """Found below the root, but the whole report would fit other folders too."""
    taken: dict[str, list[str]] = field(default_factory=dict)
    """Found only because the change adds that file: each with the files that the path could mean
    without it. Empty if there was none."""


class Locator:
    def __init__(
        self, root: Path, without: Collection[str] = (), deleted: Collection[str] = ()
    ) -> None:
        """without: files to look away from. deleted: files to see although they are gone."""
        self._root = root
        self._deleted = deleted
        self._without = without
        self._by_name: dict[str, list[str]] | None = None
        self._by_end: dict[str, dict[str, list[str]]] = {}
        self.is_too_large = False

    def homes(self, report: Path) -> list[str]:
        """The folders where the paths of a report can start, the most likely one first: those
        around the report, up to the root. Each one is empty or ends with a slash."""
        folder = self._folder_of(report)
        if folder is None:
            return [""]
        above = [f"{place.as_posix()}/" for place in [folder, *folder.parents] if place.parts]
        # A folder such as build can hold copies of the source files.
        unlikely = [home for home in above if any(map(_is_skipped, home.split("/")[:-1]))]
        return [*(home for home in above if home not in unlikely), "", *unlikely]

    def is_from_root(self, report: Path) -> bool:
        """Whether the place of a report shows that a tool wrote it for the root: directly in it,
        or in an output folder such as coverage. Somebody put it in any other folder."""
        folder = self._folder_of(report)
        return folder is not None and (not folder.parts or _is_skipped(folder.parts[0]))

    def _folder_of(self, report: Path) -> Path | None:
        try:
            return report.resolve().parent.relative_to(self._root.resolve())
        except (OSError, ValueError, RuntimeError):
            return None

    def __call__(self, paths: Collection[str], origin: Origin = Origin()) -> Places:
        """paths: all paths of one report."""
        places = Places()
        short = {path for path in paths if path.count("/") < MOST_PARTS}
        places.lost.update(set(paths) - short)
        self._place_packaged(sorted(short & origin.modules.keys()), origin, places)
        rest = sorted(short - origin.modules.keys())
        self._place_relative([path for path in rest if not is_absolute(path)], origin, places)
        self._place_absolute([path for path in rest if is_absolute(path)], origin, places)
        return places

    def exists(self, path: str) -> bool:
        if is_too_long(path) or is_absolute(path) or ".." in path.split("/") or "\0" in path or path in self._without:
            return False
        if path in self._deleted:
            return True
        try:
            return on_disk(self._root, path).is_file()
        except OSError:
            return False

    def _place_packaged(self, paths: list[str], origin: Origin, places: Places) -> None:
        """Each path speaks for itself, because one report can be about several modules."""
        choices = {}
        for path in paths:
            real, module = origin.modules[path]
            files = _nearest(origin.homes, [f + real for f in self._folders(real, origin.homes)])
            if module:
                files = [file for file in files if module in file.split("/")[:-1]] or files
            choices[path] = files
        _settle(choices, places)

    def _place_relative(self, paths: list[str], origin: Origin, places: Places) -> None:
        choices = {path: self._folders(path, origin.homes) for path in paths}
        explained: dict[str, set[str]] = {}
        for path, folders in choices.items():
            for folder in folders:
                explained.setdefault(folder, set()).add(path)
        home = _first_home(origin.homes, explained)
        if home is None:
            only = _only_complete(explained)
            _settle({
                path: _nearest(
                    origin.homes, [folder + path for folder in folders if only in (None, folder)]
                )
                for path, folders in choices.items()
            }, places)
            return
        others = {folder: known for folder, known in explained.items() if folder not in origin.homes}
        rivals = _rivals(explained[home], others, home, origin)
        for path, folders in choices.items():
            if home not in folders and folders or any(path in explained[r] for r in rivals):
                places.unclear[path] = sorted(folder + path for folder in folders)
            else:
                places.found[path] = home + path
        same = [folder for folder, known in others.items() if known >= explained[home]]
        if home == "" and not rivals and same:
            places.doubtful |= {
                path: sorted(f + path for f in ["", *same]) for path in explained[home]
            }

    def _place_absolute(self, paths: list[str], origin: Origin, places: Places) -> None:
        """These have the project folder of another machine, such as /app, in front."""
        near, far, by_name = self._starts(paths, origin.homes)
        home = _first_home(origin.homes, {
            folder: set().union(*(known for (_, other), known in near.items() if other == folder))
            for _, folder in near
        })
        starts = {start: known for start, known in near.items() if start[1] == home}
        starts = {
            start: known for start, known in starts.items()
            if not any(known < other for other in starts.values())
        }
        most = set().union(*starts.values())
        # A name alone is enough to doubt a start, but not to choose one.
        doubts = far | {
            start: known | far.get(start, set()) for start, known in by_name.items()
            if any(start[0] == old for old, _ in starts)
        }
        rivals = _rivals(most, doubts, home, origin) if home is not None else []
        if home is None and (only := _only_complete(far)):
            far = {only: far[only]}
        choices: dict[str, list[str]] = {}
        for path in paths:
            mine = {start[1] + path[len(start[0]) :] for start, known in starts.items() if path in known}
            other = {start[1] + path[len(start[0]) :] for start, known in far.items() if path in known}
            gone = {
                start[1] + path[len(start[0]) :] for start, known in starts.items()
                if path not in known and path.startswith(start[0])
            }
            if mine or gone:
                mine |= {
                    start[1] + path[len(start[0]) :] for start in rivals if path in doubts[start]
                }
            if home is None:
                mine = set(_nearest(origin.homes, sorted(other)))
            elif gone:
                mine |= gone | other if mine or other or len(gone) > 1 else set()
                if not mine:
                    places.found[path] = gone.pop()
                    continue
            choices[path] = sorted(mine or other)
        _settle(choices, places)
        same = [start for start, known in doubts.items() if known >= most]
        if home == "" and not rivals:
            places.doubtful |= {
                path: sorted({places.found[path], *(s[1] + path[len(s[0]) :] for s in same)})
                for path in most if same and path in places.found
            }

    def _starts(
        self, paths: list[str], homes: Sequence[str]
    ) -> tuple[dict[Start, set[str]], dict[Start, set[str]], dict[Start, set[str]]]:
        """The starts that explain paths, each with those paths: with the folders around the
        report, with other folders, and with other folders where only the file name is the same."""
        near: dict[Start, set[str]] = {}
        far: dict[Start, set[str]] = {}
        by_name: dict[Start, set[str]] = {}
        strong = set()
        for path in paths:
            parts = path.split("/")
            is_found = False
            for length in range(1, len(parts)):
                start = "/".join(parts[:length]) + "/"
                rest = path[len(start) :]
                for home in homes:
                    if self.exists(home + rest):
                        near.setdefault((start, home), set()).add(path)
                        if length < len(parts) - 1:
                            strong.add((start, home))
                # Everywhere is a file called index.js, so a name alone says too little. And a
                # shorter end of the path would say less.
                if not is_found:
                    folders = self._folders_by_end(parts[-1]).get(rest, [])
                    is_found = bool(folders)
                    others = far if length < len(parts) - 1 else by_name
                    for folder in folders:
                        if folder not in homes:
                            others.setdefault((start, folder), set()).add(path)
        if strong:
            near = {start: known for start, known in near.items() if start in strong}
        return near, far, by_name

    def is_package(self, folder: str) -> bool:
        return any(self.exists(folder + name) for name in MANIFESTS)

    def separately(self, folders: Iterable[str]) -> str:
        """What to do about packages with the same paths. --path-map would not help, because it
        changes the paths of all reports. folders: the best example first."""
        parts = [folder.strip("/").split("/") for folder in folders]
        # one/src/main/java and two/src/main/java are the packages one and two.
        while len(parts) > 1 and all(parts) and len({part[-1] for part in parts}) == 1:
            parts = [part[:-1] for part in parts]
        package = self._root / "/".join(next((part for part in parts if any(part)), []))
        root, output = (quoted(str(path)) for path in (package, package / "mutov-report"))
        return (
            "keep the reports of each package in the folder of that package, or run mutov once per "
            f"package, for example with --root {root} --out-dir {output}"
        )

    def _folders(self, path: str, homes: Iterable[str]) -> list[str]:
        """The folders that have this path below them."""
        near = [home for home in homes if self.exists(home + path)]
        return list(dict.fromkeys(near + self._folders_by_end(posixpath.basename(path)).get(path, [])))

    def _folders_by_end(self, name: str) -> dict[str, list[str]]:
        """For all files of this name: each end of their paths, with the folders before it."""
        if name not in self._by_end:
            ends: dict[str, list[str]] = {}
            for place in self._files().get(name, []):
                parts = place.split("/")
                for length in range(len(parts)):
                    folder = "".join(f"{part}/" for part in parts[:length])
                    ends.setdefault(place[len(folder) :], []).append(folder)
            self._by_end[name] = ends
        return self._by_end[name]

    def _files(self) -> dict[str, list[str]]:
        if self._by_name is None:
            self._by_name = {}
            for path in sorted(self._deleted):
                if not any(map(_is_skipped, path.split("/")[:-1])):
                    self._by_name.setdefault(posixpath.basename(path), []).append(path)
            count = 0
            for folder, below, names in os.walk(self._root):
                below[:] = sorted(name for name in below if not _is_skipped(name))
                start = Path(folder).relative_to(self._root).as_posix()
                for name in names:
                    path = one_form(posixpath.join(start, name).removeprefix("./"))
                    if path not in self._without:
                        self._by_name.setdefault(one_form(name), []).append(path)
                count += len(names)
                if count > MOST_FILES:
                    self._by_name = {}  # Half a list could hide that a name is not unique.
                    self.is_too_large = True
                    break
        return self._by_name


class Meanings:
    """The places of report paths, but unclear where only the files that a change adds or deletes
    make a path mean what it seems to mean."""

    def __init__(
        self, root: Path, added: Collection[str] = (), deleted: Collection[str] = ()
    ) -> None:
        self.now = Locator(root)
        self._added, self._deleted = frozenset(added), frozenset(deleted)
        self._before = Locator(root, self._added, self._deleted) if added or deleted else None

    def __call__(self, paths: Collection[str], origin: Origin) -> Places:
        places = self.now(paths, origin)
        if self._before is None:
            return places
        before = self._before(paths, origin)
        for path, old in before.found.items():
            new = places.found.get(path)
            if new is None or new == old:
                continue
            if old in self._deleted and new in self._added:
                continue  # The file moved, and all of the new one counts as changed.
            if self._is_new_package(path, old, new, origin):
                places.taken[path] = [old]
            else:
                del places.found[path]
                places.unclear[path] = sorted([old, new])
        for path, files in before.unclear.items():
            if path in places.found and self._deleted.intersection(files):
                del places.found[path]
                places.unclear[path] = files
            elif path in places.found:
                places.taken[path] = files
        places.taken |= {
            path: [] for path in before.lost if places.found.get(path) in self._added
        }
        return places

    def _is_new_package(self, path: str, old: str, new: str, origin: Origin) -> bool:
        """The report lies in a package that did not have this file yet. Before, only the search
        in all other folders found one."""
        assert self._before
        own = next((home for home in origin.homes if home and self.now.is_package(home)), None)
        if own is None or not new.startswith(own) or old.startswith(own):
            return False
        return not self._before.is_package(own) or old not in {home + path for home in origin.homes}


def _settle(choices: Mapping[str, list[str]], places: Places) -> None:
    uses = Counter(files[0] for files in choices.values() if len(files) == 1)
    for path, files in choices.items():
        if not files:
            places.lost.add(path)
        elif len(files) == 1 and uses[files[0]] == 1:
            places.found[path] = files[0]
        else:
            places.unclear[path] = files


def _first_home(homes: Iterable[str], explained: Mapping[str, set[str]]) -> str | None:
    """The first folder around the report that explains paths, unless another one of them explains
    the same ones and more."""
    near = [home for home in homes if explained.get(home)]
    return next(
        (home for home in near if not any(explained[home] < explained[other] for other in near)), None
    )


T = TypeVar("T")


def _only_complete(explained: Mapping[T, set[str]]) -> T | None:
    """The folder that has every path of the report, if it is the only one: they start in one place.
    To have the most of them is not enough."""
    every = set().union(*explained.values())
    complete = [folder for folder, known in explained.items() if known == every]
    return complete[0] if len(complete) == 1 else None


def _rivals(known: set[str], others: Mapping[T, set[str]], home: str, origin: Origin) -> list[T]:
    """The other folders that explain the paths better than this one. Then either the report is
    about such a folder, or some of its files are gone."""
    is_put_there = home == "" and not origin.is_from_root
    return [
        other for other, theirs in others.items()
        if known < theirs or is_put_there and known == theirs
    ]


def _nearest(homes: Sequence[str], files: list[str]) -> list[str]:
    """Those of the files that share the closest folder with the report: the report of a Java
    module is in that module, but not in its src/main/java."""
    for home in homes[: homes.index("")]:
        if near := [file for file in files if file.startswith(home)]:
            return near
    return sorted(files)


def _is_skipped(folder: str) -> bool:
    # mutmut's folder is sometimes kept under a longer name. It holds copies of the source files.
    return folder.startswith((".", "mutants-")) or folder in SKIPPED
