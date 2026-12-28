"""Path normalisation and matching. A wrong match gives a believable but wrong report, so
this never guesses."""

import posixpath
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from covmut.model import InputError


class Normaliser:
    def __init__(self, root: Path, path_map: Iterable[tuple[str, str]] = ()) -> None:
        roots = {root.absolute().as_posix(), root.resolve().as_posix()}
        self._roots = sorted((_clean(path) for path in roots), key=len, reverse=True)
        self._map = [(_clean(old), _clean(new) if new else "") for old, new in path_map]

    def __call__(self, path: str) -> str:
        path = _clean(path)
        for old, new in self._map:
            rest = _below(path, old)
            if rest is not None:
                path = _clean(posixpath.join(new, rest))
                break
        for root in self._roots:
            rest = _below(path, root)
            if rest:
                return rest
        return path


def _clean(path: str) -> str:
    # normpath keeps a double slash at the start, which would hide a match.
    return re.sub(r"^//+", "/", posixpath.normpath(path.replace("\\", "/")))


def _below(path: str, folder: str) -> str | None:
    if path == folder:
        return ""
    prefix = folder if folder.endswith("/") else folder + "/"
    return path[len(prefix):] if path.startswith(prefix) else None


@dataclass
class Matches:
    pairs: dict[str, str]
    """Coverage path for each matched mutation path."""
    coverage_only: list[str]
    mutation_only: list[str]


def match(coverage: Iterable[str], mutation: Iterable[str]) -> Matches:
    """Matches equal paths, then paths where one is the whole end of the other.

    Two paths that only share their last part, such as a/index.js and b/index.js, are
    different files.
    """
    covered, mutated = set(coverage), set(mutation)
    pairs = {path: path for path in covered & mutated}
    free_covered, free_mutated = covered - pairs.keys(), mutated - pairs.keys()

    by_name: dict[str, list[str]] = {}
    for path in sorted(free_covered):
        by_name.setdefault(posixpath.basename(path), []).append(path)
    options = {
        path: {
            other: length
            for other in by_name.get(posixpath.basename(path), [])
            if (length := _overlap(path, other))
        }
        for path in sorted(free_mutated)
    }
    # The longest overlaps go first, so that a short path cannot take a better match's file.
    while lengths := [n for choices in options.values() for n in choices.values()]:
        longest = max(lengths)
        links = [(m, c) for m, choices in options.items() for c, n in choices.items() if n == longest]
        _refuse_ties(links)
        pairs.update(links)
        taken = {c for _, c in links}
        options = {
            m: {c: n for c, n in choices.items() if c not in taken}
            for m, choices in options.items()
            if m not in pairs
        }
    if covered and mutated and not pairs:
        raise InputError(
            "No file in the coverage report matches a file in the mutation report.\n"
            f"  coverage, for example: {min(covered)!r}\n"
            f"  mutation, for example: {min(mutated)!r}\n"
            "Use --root or --path-map FROM=TO to line them up."
        )
    return Matches(pairs, sorted(covered - set(pairs.values())), sorted(mutated - pairs.keys()))


def _overlap(one: str, other: str) -> int:
    """Number of shared path segments if one path is the whole end of the other, else 0."""
    first, second = one.strip("/").split("/"), other.strip("/").split("/")
    length = min(len(first), len(second))
    return length if first[-length:] == second[-length:] else 0


def _refuse_ties(links: list[tuple[str, str]]) -> None:
    for side, name in ((0, "coverage"), (1, "mutation")):
        choices: dict[str, list[str]] = {}
        for link in links:
            choices.setdefault(link[side], []).append(link[1 - side])
        for path, candidates in sorted(choices.items()):
            if len(candidates) > 1:
                listed = "\n".join(f"  {candidate!r}" for candidate in sorted(candidates))
                raise InputError(
                    f"{path!r} matches several files in the {name} report equally well:\n"
                    f"{listed}\nUse --path-map FROM=TO to choose."
                )


def read_inside(root: Path, path: str) -> str | None:
    """Reads a file named by a report. Security: only if it really is inside the root,
    and not hidden."""
    try:
        base = root.resolve()
        file = (base / path).resolve()
        if not file.is_relative_to(base) or not file.is_file():
            return None
        # A report could name .env or .git/config, and the HTML report shows what is read here.
        if any(part.startswith(".") for part in file.relative_to(base).parts):
            return None
        return file.read_bytes().decode("utf-8", errors="replace")
    except (OSError, ValueError, RuntimeError):
        return None
