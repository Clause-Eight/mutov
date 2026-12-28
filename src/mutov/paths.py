"""Path normalisation and matching. A wrong match gives a believable but wrong report, so
this never guesses."""

import posixpath
import re
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from itertools import takewhile
from pathlib import Path

from mutov.model import InputError
from mutov.words import quoted

MOST_COMPARED = 100
LONGEST = 4096
"""No system opens a longer path below the root, and pathlib needs time that grows with the square
of the depth."""


class Normaliser:
    def __init__(self, root: Path, path_map: Iterable[tuple[str, str]] = ()) -> None:
        roots = {root.absolute().as_posix(), root.resolve().as_posix()}
        self._roots = sorted((_clean(path) for path in roots), key=len, reverse=True)
        self._map = [(_clean(old), _clean(new) if new else "") for old, new in path_map]

    def is_mapped(self, path: str) -> bool:
        """Whether the user said with --path-map what this path means."""
        return any(_below(_clean(path), old) is not None for old, _ in self._map)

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


def is_absolute(path: str) -> bool:
    return path.startswith("/") or re.match(r"[A-Za-z]:/", path) is not None


def _clean(path: str) -> str:
    # normpath keeps a double slash at the start, which would hide a match.
    return one_form(re.sub(r"^//+", "/", posixpath.normpath(path.replace("\\", "/"))))


def one_form(path: str) -> str:
    """Unicode has two ways to write an é, and tools, git and file systems differ in it."""
    return unicodedata.normalize("NFC", path)


def is_too_long(path: str) -> bool:
    return len(path) > LONGEST


def on_disk(root: Path, path: str) -> Path:
    """The file below the root, in the form that the file system has."""
    file = root / path
    if path.isascii() or file.exists():
        return file
    other = root / unicodedata.normalize("NFD", path)
    return other if other.exists() else file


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
    names: dict[str, str] = field(default_factory=dict)
    """For a matched mutation path: which of its two paths exists, if only one does."""
    only_pending: int = 0
    """Matched files whose mutants were all not run."""


def _never(one: str, other: str) -> bool:
    return False


def match(
    coverage: Iterable[str],
    mutation: Iterable[str],
    are_different: Callable[[str, str], bool] = _never,
    is_sure: Callable[[str], bool] = lambda path: False,
    has_unclear: bool = False,
) -> Matches:
    """Finds the coverage path for each mutation path. is_sure: this path is right as it is.
    has_unclear: some paths were set apart, which can be why nothing matches.

    Two paths that only share their last part, such as a/index.js and b/index.js, are
    different files.
    """
    covered, mutated = set(coverage), set(mutation)
    pairs = same_files(covered, mutated, "coverage report", "mutation report", are_different)
    if covered and mutated and not pairs and not has_unclear:
        raise InputError(
            "No file in the coverage report matches a file in the mutation report.\n"
            f"  coverage, for example: {min(covered)!r}\n"
            f"  mutation, for example: {min(mutated)!r}\n"
            + _how_to_line_up(covered, mutated, are_different, is_sure)
        )
    return Matches(pairs, sorted(covered - set(pairs.values())), sorted(mutated - pairs.keys()))


def _how_to_line_up(
    covered: set[str],
    mutated: set[str],
    are_different: Callable[[str, str], bool],
    is_sure: Callable[[str], bool],
) -> str:
    by_name: dict[str, list[str]] = {}
    for path in sorted(covered):
        by_name.setdefault(posixpath.basename(path), []).append(path)
    best = 0
    pair = "", ""
    for path in sorted(mutated):
        for other in by_name.get(posixpath.basename(path), [])[:MOST_COMPARED]:
            if (length := common_end(path, other)) > best and not are_different(path, other):
                best, pair = length, (path, other)
    if not best:
        return "They look like reports of different projects, or of different parts of one."
    old, new = pair if not is_sure(pair[0]) else pair[::-1]
    change = quoted(f"{old[:-best].rstrip('/') or old}={new[:-best].rstrip('/') or '.'}")
    return (
        f"If {pair[1]!r} and {pair[0]!r} are the same file, line the paths up with "
        f"--path-map {change}."
    )


def common_end(one: str, other: str) -> int:
    """Length of the shared end of two paths, in whole segments."""
    shared = 0
    parts = zip(reversed(one.split("/")), reversed(other.split("/")))
    for first, _ in takewhile(lambda pair: pair[0] and pair[0] == pair[1], parts):
        shared += len(first) + 1
    return shared - 1 if shared else 0


def same_files(
    these: set[str],
    others: set[str],
    these_name: str,
    others_name: str,
    are_different: Callable[[str, str], bool] = _never,
) -> dict[str, str]:
    """For each of the others, the path in these that means the same file: an equal path, or a
    path where one is the whole end of the other. are_different can tell that two such paths are
    two files after all."""
    pairs = {path: path for path in these & others}
    free_these, free_others = these - pairs.keys(), others - pairs.keys()

    by_name: dict[str, list[str]] = {}
    for path in sorted(free_these):
        by_name.setdefault(posixpath.basename(path), []).append(path)
    options = {
        path: {
            other: length
            for other in by_name.get(posixpath.basename(path), [])
            if (length := _overlap(path, other)) and not are_different(path, other)
        }
        for path in sorted(free_others)
    }
    # The longest overlaps go first, so that a short path cannot take a better match's file.
    while lengths := [n for choices in options.values() for n in choices.values()]:
        longest = max(lengths)
        links = [(m, c) for m, choices in options.items() for c, n in choices.items() if n == longest]
        _refuse_ties(links, these_name, others_name)
        pairs.update(links)
        taken = {c for _, c in links}
        options = {
            m: {c: n for c, n in choices.items() if c not in taken}
            for m, choices in options.items()
            if m not in pairs
        }
    return pairs


def _overlap(one: str, other: str) -> int:
    """Number of shared path segments if one path is the whole end of the other, else 0."""
    first, second = one.strip("/").split("/"), other.strip("/").split("/")
    length = min(len(first), len(second))
    return length if first[-length:] == second[-length:] else 0


def _refuse_ties(links: list[tuple[str, str]], these_name: str, others_name: str) -> None:
    for side, name in ((0, these_name), (1, others_name)):
        choices: dict[str, list[str]] = {}
        for link in links:
            choices.setdefault(link[side], []).append(link[1 - side])
        for path, candidates in sorted(choices.items()):
            if len(candidates) > 1:
                listed = "\n".join(f"  {candidate!r}" for candidate in sorted(candidates))
                first, _, rest = path.strip("/").partition("/")
                one = min(candidates)
                start = one[: len(one) - len(rest) - 1] if rest else one
                change = quoted(f"{'/' * path.startswith('/')}{first}={start}")
                raise InputError(
                    f"{path!r} matches several files in the {name} equally well:\n{listed}\n"
                    "If the other report is about only one of them, choose it, for example with "
                    f"--path-map {change}. If it is about several packages, run mutov once per "
                    "package."
                )


def read_inside(root: Path, path: str) -> str | None:
    """Reads a file named by a report. Security: only if it really is inside the root,
    and not hidden."""
    if is_too_long(path):
        return None
    try:
        base = root.resolve()
        file = on_disk(base, path).resolve()
        if not file.is_relative_to(base) or not file.is_file():
            return None
        # A report could name .env or .git/config, and the HTML report shows what is read here.
        if any(part.startswith(".") for part in file.relative_to(base).parts):
            return None
        return file.read_bytes().decode("utf-8", errors="replace")
    except (OSError, ValueError, RuntimeError):
        return None
