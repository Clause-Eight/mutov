"""Reads reports, and joins several of them into one."""

import posixpath
import shlex
from collections.abc import Callable, Iterable, Sequence
from itertools import zip_longest
from pathlib import Path
from typing import TypeVar

from mutov.formats import COVERAGE, MUTATION, MUTMUT, choose
from mutov.locate import MOST_FILES, Locator
from mutov.model import (
    CoverageReport, FileCoverage, FileMutation, InputError, Mutant, MutationReport, Status,
)
from mutov.parsers import mutmut
from mutov.paths import (
    Matches, Normaliser, common_end, is_absolute, match, read_inside, same_files,
)

# For a mutant that is in several reports: the tests as a whole noticed it if any run did.
BEST_FIRST = (
    Status.KILLED, Status.TIMEOUT, Status.SURVIVED, Status.NO_COVERAGE, Status.RUNTIME_ERROR,
    Status.COMPILE_ERROR, Status.PENDING, Status.IGNORED,
)

Report = TypeVar("Report", CoverageReport, MutationReport)
File = TypeVar("File")

NO_MUTANTS = (
    "Either there is no code to change, or the mutation tool does not know the source folder."
)


class Reader:
    def __init__(self, root: Path, path_map: Iterable[tuple[str, str]]) -> None:
        self.root = root
        self.warnings: list[str] = []
        self._normalise = Normaliser(root, path_map)
        self._below_root = Normaliser(root)
        self._locate = Locator(root)
        self._unclear: dict[str, list[str]] = {}
        """The files that a path in the results could mean, if nothing decides between them."""
        self._lost: set[str] = set()
        """Paths in the results that nothing below the root explains."""
        self._sure: set[str] = set()
        """Paths in the results whose start is known, so another path is another file."""
        self._in_several_sources: set[str] = set()
        """Those of the unclear paths that come from a Cobertura report with several folders."""
        self._unproven: list[str] = []
        self.empty_coverage: list[Path] = []
        """Reports without any measured line."""
        self.empty_mutation: list[Path] = []
        """Reports without any mutant."""

    def coverage(self, paths: Sequence[Path], chosen: str | None) -> dict[str, FileCoverage]:
        total: dict[str, FileCoverage] = {}
        for path in paths:
            report = self._read(path, lambda: _coverage_report(path, chosen))
            if not any(file.lines for file in report.files.values()):
                self.empty_coverage.append(path)
            files: dict[str, FileCoverage] = {}
            homes = self._locate.homes(path)
            for name, place in self._places(path, self._in_folders(report, homes), homes).items():
                files.setdefault(place, FileCoverage()).add_run(report.files[name])
            for name, coverage in self._aligned(total, files, "coverage").items():
                total.setdefault(name, FileCoverage()).add_run(coverage)
        return total

    def mutation(self, paths: Sequence[Path], chosen: str | None) -> dict[str, FileMutation]:
        total: dict[str, FileMutation] = {}
        differing: list[str] = []
        for path in paths:
            homes = self._locate.homes(path)
            is_certain = False
            report = self._read(path, lambda: _mutation_report(path, chosen, self.root, homes))
            if not any(file.mutants for file in report.files.values()):
                self.empty_mutation.append(path)
            files: dict[str, FileMutation] = {}
            if report.folder:
                # The normaliser needs a file to tell the root from a folder outside.
                own = self._normalise(posixpath.join(report.folder.replace("\\", "/"), "x"))
                if not is_absolute(own):
                    homes, is_certain = [own.removesuffix("x"), *homes], True
            names = {name: self._normalise(name) for name in report.files}
            for name, place in self._places(path, names, homes, is_certain).items():
                mutation = report.files[name]
                file = files.setdefault(place, FileMutation(source=mutation.source))
                file.mutants.extend(mutation.mutants)
            for name, mutation in self._aligned(total, files, "mutation").items():
                if name not in total:
                    total[name] = mutation
                    continue
                before = total[name]
                if None not in (before.source, mutation.source) and before.source != mutation.source:
                    differing.append(name)
                total[name] = FileMutation(
                    _join(before.mutants, mutation.mutants), before.source or mutation.source
                )
        if self.empty_mutation and len(self.empty_mutation) < len(paths):
            # Honest for a package with only types, for example. Stryker writes such a report.
            self.warnings.append(
                f"{len(self.empty_mutation)} of the {len(paths)} mutation reports have no mutants, "
                f"for example {str(self.empty_mutation[0])!r}. {NO_MUTANTS}"
            )
        if differing:
            self.warnings.append(
                f"The mutation reports have different source code for {len(differing)} files, for "
                f"example {differing[0]!r}. Either the reports are from different commits, and "
                "some mutants are on the wrong line, or these are different files with the same "
                "name in several packages. Then run mutov once per package."
            )
        return total

    def match(self, coverage: Iterable[str], mutation: Iterable[str]) -> Matches:
        matches = match(coverage, mutation, self._are_different, self._sure.__contains__)
        assumed = []
        for mutated, covered in matches.pairs.items():
            unclear = [path for path in (covered, mutated) if path in self._unclear]
            if unclear and covered != mutated:
                raise InputError(
                    f"The coverage report has {covered!r} and the mutation report has "
                    f"{mutated!r}. {self._explain(unclear[0])}"
                )
            if unclear:
                assumed.append(covered)
                continue
            if covered in self._lost or mutated in self._lost:
                self._unproven.append(covered)
            if self._locate.exists(covered) != self._locate.exists(mutated):
                matches.names[mutated] = covered if self._locate.exists(covered) else mutated
        files = {matches.names.get(m, c) for m, c in matches.pairs.items()}
        self._warn_about_lost(files.union(matches.coverage_only, matches.mutation_only))
        if assumed:
            self.warnings.append(
                f"mutov assumes that {len(assumed)} paths mean the same file in the coverage "
                f"report and in the mutation report, for example {min(assumed)!r}, but each of "
                f"them could be one of several files: {_listed(self._unclear[min(assumed)])}. To be "
                f"sure, {self._advice(min(assumed))}."
            )
        return matches

    def _read(self, path: Path, read: Callable[[], Report]) -> Report:
        try:
            report = read()
        except InputError as error:
            raise InputError(f"{str(path)!r}: {error}") from error
        self.warnings += [f"{str(path)!r}: {warning}" for warning in report.warnings]
        return report

    def _places(
        self, report: Path, names: dict[str, str], homes: Sequence[str], is_certain: bool = False
    ) -> dict[str, str]:
        """The place below the root for each name in a report. is_certain: the report says where
        its paths start."""
        # An absolute path below the root needs no search, even if the file is gone.
        exact = {
            path for name, path in names.items()
            if is_absolute(name.replace("\\", "/")) and not is_absolute(path)
            and self._below_root(name) == path
        }
        is_from_root = is_certain or self._locate.is_from_root(report)
        places = self._locate(set(names.values()) - exact, homes, is_from_root)
        self._unclear |= places.unclear
        self._lost |= places.lost
        self._sure |= exact | set(places.found.values())
        if taken := sorted(path for path in places.unclear if self._locate.exists(path)):
            self.warnings.append(
                f"{str(report)!r}: {len(taken)} paths, for example {taken[0]!r}, could be one of "
                f"several files: {_listed(places.unclear[taken[0]])}. mutov took the file of --root. "
                f"If this is wrong, {self._advice(taken[0])}."
            )
        self.warnings += [f"{str(report)!r}: {warning}" for warning in places.warnings]
        return {name: places.found.get(path, path) for name, path in names.items()}

    def _in_folders(self, report: CoverageReport, homes: Sequence[str]) -> dict[str, str]:
        """Cobertura lists the source folders apart from the paths. With several folders it does
        not say which one belongs to a path, so only a file that exists can tell."""
        folders = [folder.replace("\\", "/") for folder in dict.fromkeys(report.folders)]
        names = {}
        choices: dict[str, list[str]] = {}
        for original in report.files:
            name = original.replace("\\", "/")
            names[original] = self._normalise(name)
            if folders and not is_absolute(name):
                choices[original] = [self._normalise(posixpath.join(f, name)) for f in folders]
        found = self._locate({path for paths in choices.values() for path in paths}, homes).found
        several = {}
        for name, paths in choices.items():
            exist = sorted({p for path in paths if self._locate.exists(p := found.get(path, path))})
            if len(folders) == 1 or len(exist) == 1:
                names[name] = exist[0] if exist else paths[0]
            elif exist:
                several[names[name]] = exist
        if several:
            self._unclear |= several
            self._in_several_sources |= several.keys()
            path = min(several)
            self.warnings.append(
                f"{len(several)} paths of the Cobertura report are in more than one of its source "
                f"folders, for example {path!r}, which could be {_listed(several[path])}. The "
                "report does not say which one it means, and could count them as one file. Write "
                "one report per source folder."
            )
        return names

    def _aligned(self, total: dict[str, File], files: dict[str, File], kind: str) -> dict[str, File]:
        """Two reports of one kind can write the same path differently too."""
        known = same_files(
            set(total), set(files), f"earlier {kind} reports", f"next {kind} report",
            self._are_different,
        )
        for name, same in sorted(known.items()):
            if unclear := [path for path in (name, same) if path in self._unclear]:
                raise InputError(f"{name!r} is in several {kind} reports. {self._explain(unclear[0])}")
            if name in self._lost or same in self._lost:
                self._unproven.append(name)
        return {known.get(name, name): file for name, file in files.items()}

    def _are_different(self, one: str, other: str) -> bool:
        if self._locate.exists(one) and self._locate.exists(other):
            return not (self.root / one).samefile(self.root / other)
        return one in self._sure and other in self._sure

    def _explain(self, path: str) -> str:
        places = self._unclear[path]
        listed = "\n".join(f"  {place!r}" for place in places[:20])
        if len(places) > 20:
            listed += f"\n  and {len(places) - 20} more"
        advice = self._advice(path)
        return f"{path!r} could be any of these files:\n{listed}\n{advice[0].upper()}{advice[1:]}."

    def _advice(self, path: str) -> str:
        """What to do about an unclear path."""
        if path in self._in_several_sources:
            return "write one report per source folder, instead of one for all of them"
        places = self._unclear[path]
        if len(places) == 1:
            pair = shlex.quote(f"{path}={places[0]}")
            return (
                f"use --path-map {pair} if it is that file. If not, it is gone, so run the tools "
                "again"
            )
        return self._locate.separately(place[: -common_end(path, place)] for place in places)

    def _warn_about_lost(self, files: set[str]) -> None:
        missing = sorted(
            file for file in files if not self._locate.exists(file) and file not in self._unclear
        )
        if missing and len(missing) == len(files):
            self.warnings.append(
                f"None of the files in the reports exists below --root ({str(self.root)!r}), so "
                "mutov could not check that the same name means the same file. Set --root to your "
                "project folder."
            )
        elif self._unproven:
            self.warnings.append(
                f"{len(set(self._unproven))} files are in several reports but not below --root, for "
                f"example {min(self._unproven)!r}, so mutov only assumes from their names that "
                "they are the same files."
            )
        if len(files) > len(missing) > len(files) / 2:
            self.warnings.append(
                f"{len(missing)} of the {len(files)} files in the reports do not exist below --root "
                f"({str(self.root)!r}), for example {missing[0]!r}. Is --root your project folder, "
                "and are the reports from this commit?"
            )
        if self._locate.is_too_large and self._lost:
            self.warnings.append(
                f"There are more than {MOST_FILES} files below --root, so mutov did not search "
                "them for the files in the reports. Use a smaller --root, or --path-map FROM=TO."
            )


def _listed(places: Sequence[str]) -> str:
    more = f" and {len(places) - 5} more" if len(places) > 5 else ""
    return ", ".join(repr(place) for place in places[:5]) + more


def _coverage_report(path: Path, chosen: str | None) -> CoverageReport:
    if path.is_dir():
        raise InputError("This is a folder. Name the report file inside it.")
    data = _bytes(path)
    if not data.strip():
        return CoverageReport(warnings=["The coverage report is empty."])
    return choose("coverage", data, chosen, COVERAGE)[1](data)


def _mutation_report(
    path: Path, chosen: str | None, root: Path, homes: Sequence[str]
) -> MutationReport:
    if path.is_dir():
        if chosen not in (None, MUTMUT) or not mutmut.is_folder(path):
            raise InputError(
                "This is a folder without mutmut 3 results. Name the report file inside it, or "
                "the mutants folder of mutmut."
            )
        return mutmut.parse(
            path,
            lambda name: read_inside(path, name),
            lambda name: _first_source(root, homes, name),
        )
    data = _bytes(path)
    if not data.strip():
        raise InputError("The mutation report is empty. Did the mutation run fail?")
    return choose("mutation", data, chosen, MUTATION)[1](data)


def _first_source(root: Path, homes: Sequence[str], name: str) -> str | None:
    found = (read_inside(root, home + name) for home in homes)
    return next((source for source in found if source is not None), None)


def _bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except FileNotFoundError as error:
        raise InputError(
            "There is no such file. Did the tool run, and does it write the report there?"
        ) from error
    except OSError as error:
        raise InputError(f"Cannot read the file: {error.strerror}") from error


def _join(one: list[Mutant], other: list[Mutant]) -> list[Mutant]:
    joined = _by_change(one)
    for change, mutants in _by_change(other).items():
        # A report can have mutants that look the same. Which one is which is not known, so the
        # killed ones are taken to be the same ones, and no survivor disappears by chance.
        pairs = zip_longest(joined.get(change, []), mutants)
        joined[change] = [
            min((mutant for mutant in pair if mutant), key=_rank) for pair in pairs
        ]
    return [mutant for mutants in joined.values() for mutant in mutants]


def _by_change(mutants: list[Mutant]) -> dict[tuple[object, ...], list[Mutant]]:
    found: dict[tuple[object, ...], list[Mutant]] = {}
    for mutant in sorted(mutants, key=_rank):
        found.setdefault(_change(mutant), []).append(mutant)
    return found


def _rank(mutant: Mutant) -> int:
    return BEST_FIRST.index(mutant.status)


def _change(mutant: Mutant) -> tuple[object, ...]:
    return (
        mutant.id if mutant.has_stable_id else None,
        mutant.start_line, mutant.start_column, mutant.end_line, mutant.end_column,
        mutant.mutator, mutant.replacement, mutant.description,
    )
