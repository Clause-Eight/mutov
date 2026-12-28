"""Finds the files that report paths mean.

A report made in a container says /app/src/a.js. A report of one package leaves out the folder of
the package, JaCoCo and PIT leave out src/main/java, and Infection can leave out src. Other
outputs need the path in the project, and two files must never look like one, so this looks for
the files below the root.

The paths of one report start in one place. So the folder that explains the most of them decides,
and a path that it does not explain is not guessed.
"""

import os
import posixpath
import shlex
from collections import Counter
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from mutov.paths import is_absolute

SKIPPED = frozenset(
    "node_modules vendor venv env target build dist out bin obj coverage __pycache__ mutants "
    "mutov-report site-packages StrykerOutput".split()
)
MOST_FILES = 200_000


@dataclass
class Places:
    found: dict[str, str] = field(default_factory=dict)
    """The path below the root for each path whose start is known. The file can be gone."""
    unclear: dict[str, list[str]] = field(default_factory=dict)
    """The files that a path could mean, if nothing decides between them."""
    lost: set[str] = field(default_factory=set)
    """Paths without any such file, whose start is unknown."""
    warnings: list[str] = field(default_factory=list)


class Locator:
    def __init__(self, root: Path) -> None:
        self._root = root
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

    def __call__(
        self, paths: Collection[str], homes: Sequence[str] = ("",), is_from_root: bool = True
    ) -> Places:
        """paths: all paths of one report."""
        places = Places()
        self._place_relative(sorted(p for p in paths if not is_absolute(p)), homes, is_from_root, places)
        self._place_absolute(sorted(p for p in paths if is_absolute(p)), homes, is_from_root, places)
        return places

    def exists(self, path: str) -> bool:
        if is_absolute(path) or ".." in path.split("/") or "\0" in path:
            return False
        try:
            return (self._root / path).is_file()
        except OSError:
            return False

    def _place_relative(
        self, paths: list[str], homes: Sequence[str], is_from_root: bool, places: Places
    ) -> None:
        for near in homes if is_from_root else [home for home in homes if home]:
            if paths and all(self.exists(near + path) for path in paths):
                places.found |= {path: near + path for path in paths}
                return
        choices = {path: self._folders(path, homes) for path in paths}
        explained = Counter(folder for folders in choices.values() for folder in folders)
        most = max(explained.values(), default=0)
        known = [path for path in paths if choices[path]]
        best = [folder for folder, count in explained.items() if count == most]
        home = _first(homes, best)
        if home is not None:
            if home == "" and not is_from_root:
                self._warn_about_root(known, best, places)
            for path in paths:
                if choices[path] and home not in choices[path]:
                    places.unclear[path] = _named(path, choices[path])
                else:
                    places.found[path] = home + path
            return
        places.lost.update(path for path in paths if not choices[path])
        nearby = _nearest(homes, best)
        if len(nearby) == 1 and most == len(known):
            only = nearby[0]
            places.found |= {path: only + path for path in known}
            if any("" in choices[path] for path in known):
                places.warnings.append(
                    f"Some of its paths, for example {known[0]!r}, exist below --root and below "
                    f"{only!r}. Only {only!r} has all of them, so mutov used that folder. If this "
                    "is wrong, the report lists files that are gone: run its tool again."
                )
            return
        # Modules of one project in one report: each path has to speak for itself.
        nearest = {path: _nearest(homes, choices[path]) for path in known}
        uses = Counter(nearest[path][0] + path for path in known if len(nearest[path]) == 1)
        for path in known:
            if len(nearest[path]) == 1 and uses[nearest[path][0] + path] == 1:
                places.found[path] = nearest[path][0] + path
            else:
                places.unclear[path] = _named(path, choices[path])

    def _place_absolute(
        self, paths: list[str], homes: Sequence[str], is_from_root: bool, places: Places
    ) -> None:
        """These have the project folder of another machine, such as /app, in front."""
        explained: Counter[tuple[str, str]] = Counter()
        by_more_than_a_name = set()
        for path in paths:
            parts = path.split("/")
            for length in range(1, len(parts)):
                prefix = "/".join(parts[:length]) + "/"
                folders = self._folders(path[len(prefix) :], homes)
                for folder in folders:
                    explained[prefix, folder] += 1
                    # Everywhere is a file called index.js, so a name alone says too little.
                    if folder in homes or length < len(parts) - 1:
                        by_more_than_a_name.add((prefix, folder))
                if folders:
                    break  # A shorter end of the path would say less.
        if not by_more_than_a_name:
            places.lost.update(paths)
            return
        most = max(explained[pair] for pair in by_more_than_a_name)
        prefix = min(
            (old for old, folder in by_more_than_a_name if explained[old, folder] == most),
            key=lambda old: (len(old), old),
        )
        rivals = [folder for (old, folder), count in explained.items() if old == prefix and count >= most]
        best = [folder for folder in rivals if (prefix, folder) in by_more_than_a_name]
        home = _first(homes, best)
        best = _nearest(homes, best)
        below = {path: path[len(prefix) :] for path in paths if path.startswith(prefix)}
        if home == "" and not is_from_root:
            self._warn_about_root([path for path, rest in below.items() if self.exists(rest)], rivals, places)
        for path, rest in below.items():
            if home is not None:
                places.found[path] = home + rest
            elif options := [folder for folder in best if self.exists(folder + rest)]:
                if len(best) == 1:
                    places.found[path] = best[0] + rest
                else:
                    places.unclear[path] = _named(rest, options)
            else:
                places.lost.add(path)

    def _warn_about_root(self, known: list[str], best: Iterable[str], places: Places) -> None:
        """A path that exists below the root means that file. But a report of a package that
        somebody moved can have such paths by chance."""
        if others := sorted(folder for folder in best if folder):
            places.warnings.append(
                f"Its paths, for example {known[0]!r}, exist below --root, but just as many exist "
                f"below {others[0]!r}. mutov took the files of --root. If this is wrong, "
                f"{self.separately(others)}."
            )

    def separately(self, folders: Iterable[str]) -> str:
        """What to do about packages with the same paths. --path-map would not help, because it
        changes the paths of all reports."""
        parts = [folder.strip("/").split("/") for folder in sorted(folders)]
        # one/src/main/java and two/src/main/java are the packages one and two.
        while len(parts) > 1 and all(parts) and len({part[-1] for part in parts}) == 1:
            parts = [part[:-1] for part in parts]
        package = self._root / "/".join(next((part for part in parts if part), []))
        root, output = (shlex.quote(str(path)) for path in (package, package / "mutov-report"))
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
            count = 0
            for folder, below, names in os.walk(self._root):
                below[:] = sorted(name for name in below if not _is_skipped(name))
                start = Path(folder).relative_to(self._root).as_posix()
                for name in names:
                    self._by_name.setdefault(name, []).append(posixpath.join(start, name).removeprefix("./"))
                count += len(names)
                if count > MOST_FILES:
                    self._by_name = {}  # Half a list could hide that a name is not unique.
                    self.is_too_large = True
                    break
        return self._by_name


def _first(homes: Iterable[str], best: Collection[str]) -> str | None:
    return next((home for home in homes if home in best), None)


def _nearest(homes: Sequence[str], folders: list[str]) -> list[str]:
    """Those of the folders that share the closest folder with the report: the report of a Java
    module is in that module, but not in its src/main/java."""
    for home in homes[: homes.index("")] if "" in homes else homes:
        if near := [folder for folder in folders if folder.startswith(home)]:
            return near
    return folders


def _is_skipped(folder: str) -> bool:
    return folder.startswith(".") or folder in SKIPPED


def _named(path: str, folders: Iterable[str]) -> list[str]:
    return sorted(folder + path for folder in folders)
