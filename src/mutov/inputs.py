"""Reads reports, and joins several of them into one."""

import posixpath
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import TypeVar

from mutov.formats import COVERAGE, MUTATION, MUTMUT, choose
from mutov.locate import Locator
from mutov.model import (
    CoverageReport, FileCoverage, FileMutation, InputError, Mutant, MutationReport, Status,
)
from mutov.parsers import mutmut
from mutov.paths import Normaliser, is_absolute, read_inside, same_files

# For a mutant that is in several reports: the tests as a whole noticed it if any run did.
BEST_FIRST = (
    Status.KILLED, Status.TIMEOUT, Status.SURVIVED, Status.NO_COVERAGE, Status.RUNTIME_ERROR,
    Status.COMPILE_ERROR, Status.PENDING, Status.IGNORED,
)

Report = TypeVar("Report", CoverageReport, MutationReport)
File = TypeVar("File")


class Reader:
    def __init__(self, root: Path, path_map: Iterable[tuple[str, str]]) -> None:
        self.root = root
        self.warnings: list[str] = []
        self._normalise = Normaliser(root, path_map)
        self._locate = Locator(root)

    def coverage(self, paths: Sequence[Path], chosen: str | None) -> dict[str, FileCoverage]:
        total: dict[str, FileCoverage] = {}
        for path in paths:
            report = self._read(path, lambda: _coverage_report(path, chosen))
            files: dict[str, FileCoverage] = {}
            names = {name: self._in_folder(name, report.folders) for name in report.files}
            places = self._locate(set(names.values()))
            for name, coverage in report.files.items():
                place = places.get(names[name], names[name])
                files.setdefault(place, FileCoverage()).add_run(coverage)
            for name, coverage in _aligned(total, files, "coverage").items():
                total.setdefault(name, FileCoverage()).add_run(coverage)
        return total

    def mutation(self, paths: Sequence[Path], chosen: str | None) -> dict[str, FileMutation]:
        total: dict[str, FileMutation] = {}
        differing = 0
        for path in paths:
            report = self._read(path, lambda: _mutation_report(path, chosen, self.root))
            files: dict[str, FileMutation] = {}
            names = {name: self._normalise(name) for name in report.files}
            places = self._locate(set(names.values()))
            for name, mutation in report.files.items():
                place = places.get(names[name], names[name])
                file = files.setdefault(place, FileMutation(source=mutation.source))
                file.mutants.extend(mutation.mutants)
            for name, mutation in _aligned(total, files, "mutation").items():
                if name not in total:
                    total[name] = mutation
                    continue
                before = total[name]
                differing += None not in (before.source, mutation.source) and (
                    before.source != mutation.source
                )
                total[name] = FileMutation(
                    _join(before.mutants, mutation.mutants), before.source or mutation.source
                )
        if differing:
            self.warnings.append(
                f"The mutation reports have different versions of {differing} files, so some "
                "mutants may be on the wrong line. Make all reports from the same commit."
            )
        return total

    def _read(
        self, path: Path, read: Callable[[], Report]
    ) -> Report:
        try:
            report = read()
        except InputError as error:
            raise InputError(f"{str(path)!r}: {error}") from error
        self.warnings += [f"{path.name}: {warning}" for warning in report.warnings]
        return report

    def _in_folder(self, name: str, folders: list[str]) -> str:
        """Cobertura lists the source folders apart from the paths. With several folders it does
        not say which one belongs to a path, so only a file that exists can tell."""
        name = name.replace("\\", "/")
        if is_absolute(name) or not folders:
            return self._normalise(name)
        full = [self._normalise(posixpath.join(folder.replace("\\", "/"), name)) for folder in folders]
        if len(full) == 1:
            return full[0]
        places = {place for place in full if self._locate.exists(self._locate([place]).get(place, place))}
        return places.pop() if len(places) == 1 else self._normalise(name)


def _coverage_report(path: Path, chosen: str | None) -> CoverageReport:
    if path.is_dir():
        raise InputError("This is a folder. Name the report file inside it.")
    data = _bytes(path)
    if not data.strip():
        return CoverageReport(warnings=["The coverage report is empty."])
    return choose("coverage", data, chosen, COVERAGE)[1](data)


def _mutation_report(path: Path, chosen: str | None, root: Path) -> MutationReport:
    if path.is_dir():
        if chosen not in (None, MUTMUT) or not mutmut.is_folder(path):
            raise InputError(
                "This is a folder without mutmut 3 results. Name the report file inside it, or "
                "the mutants folder of mutmut."
            )
        return mutmut.parse(
            path, lambda name: read_inside(path, name), lambda name: read_inside(root, name)
        )
    data = _bytes(path)
    if not data.strip():
        raise InputError("The mutation report is empty. Did the mutation run fail?")
    return choose("mutation", data, chosen, MUTATION)[1](data)


def _bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except FileNotFoundError as error:
        raise InputError(
            "There is no such file. Did the tool run, and does it write the report there?"
        ) from error
    except OSError as error:
        raise InputError(f"Cannot read the file: {error.strerror}") from error


def _aligned(total: dict[str, File], files: dict[str, File], kind: str) -> dict[str, File]:
    """Two reports of one kind can write the same path differently too."""
    known = same_files(set(total), set(files), f"earlier {kind} reports", f"next {kind} report")
    return {known.get(name, name): file for name, file in files.items()}


def _join(one: list[Mutant], other: list[Mutant]) -> list[Mutant]:
    joined = list(one)
    places: dict[tuple[object, ...], list[int]] = {}
    for index, mutant in enumerate(one):
        places.setdefault(_change(mutant), []).append(index)
    for mutant in other:
        same = places.get(_change(mutant))
        if not same:
            joined.append(mutant)
            continue
        # A report can have equal mutants, so each one is used once.
        index = same.pop(0)
        joined[index] = min(joined[index], mutant, key=lambda m: BEST_FIRST.index(m.status))
    return joined


def _change(mutant: Mutant) -> tuple[object, ...]:
    return (
        mutant.start_line, mutant.start_column, mutant.end_line, mutant.end_column,
        mutant.mutator, mutant.replacement, mutant.description,
    )
