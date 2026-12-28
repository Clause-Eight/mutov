"""Finds the files that report paths mean.

A report made in a container says /app/src/a.js. JaCoCo and PIT leave out src/main/java, and
Infection can leave out src. Other outputs need the path in the project, so this looks for the
files below the root. It uses a place only if the files there leave no other choice.
"""

import os
import posixpath
from collections import Counter
from collections.abc import Collection
from pathlib import Path

from mutov.paths import is_absolute

SKIPPED = frozenset(
    "node_modules vendor venv env target build dist out bin obj coverage __pycache__ mutants "
    "mutov-report site-packages StrykerOutput".split()
)
MOST_FILES = 200_000


class Locator:
    def __init__(self, root: Path) -> None:
        self._root = root
        self._by_name: dict[str, list[str]] | None = None

    def __call__(self, paths: Collection[str]) -> dict[str, str]:
        """The path below the root for each path that needs another one."""
        found = {path: path for path in paths if self.exists(path)}
        lost = [path for path in paths if path not in found]
        moved = self._without_prefix([path for path in lost if is_absolute(path)])
        moved |= self._with_folder([path for path in lost if not is_absolute(path)])
        # Two paths for one file would be a wrong guess for at least one of them.
        uses = Counter([*found.values(), *moved.values()])
        return {path: place for path, place in moved.items() if uses[place] == 1}

    def exists(self, path: str) -> bool:
        if is_absolute(path) or ".." in path.split("/") or "\0" in path:
            return False
        try:
            return (self._root / path).is_file()
        except OSError:
            return False

    def _without_prefix(self, paths: list[str]) -> dict[str, str]:
        """Takes away the project folder of another machine, such as /app."""
        votes: Counter[str] = Counter()
        for path in paths:
            parts = path.split("/")
            for length in range(1, len(parts)):
                if self.exists("/".join(parts[length:])):
                    votes["/".join(parts[:length])] += 1
        if not votes:
            return {}
        prefix = min(votes, key=lambda folder: (-votes[folder], len(folder))) + "/"
        return {path: path[len(prefix) :] for path in paths if path.startswith(prefix)}

    def _with_folder(self, paths: list[str]) -> dict[str, str]:
        """Adds a source folder, such as src/main/java."""
        choices = {path: self._ending_with(path) for path in paths}
        folders = Counter(
            place[: -len(path)] for path, places in choices.items() for place in places
        )
        shared = [folder for folder, count in folders.items() if count == len(paths)]
        found = {}
        for path, places in choices.items():
            if len(places) == 1:
                found[path] = places[0]
            elif len(shared) == 1:
                found[path] = shared[0] + path
        return found

    def _ending_with(self, path: str) -> list[str]:
        return [
            place
            for place in self._files().get(posixpath.basename(path), [])
            if place.endswith("/" + path)
        ]

    def _files(self) -> dict[str, list[str]]:
        if self._by_name is None:
            self._by_name = {}
            count = 0
            for folder, below, names in os.walk(self._root):
                below[:] = sorted(n for n in below if n[0] != "." and n not in SKIPPED)
                start = Path(folder).relative_to(self._root).as_posix()
                for name in names:
                    self._by_name.setdefault(name, []).append(posixpath.join(start, name).removeprefix("./"))
                count += len(names)
                if count > MOST_FILES:
                    self._by_name = {}  # Half a list could hide that a name is not unique.
                    break
        return self._by_name
