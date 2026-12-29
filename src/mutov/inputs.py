"""Reads reports, and joins several of them into one."""

import posixpath
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import replace
from functools import partial
from itertools import zip_longest
from pathlib import Path
from typing import TypeVar

from mutov import places as default_places
from mutov.doubt import Doubts, Reading
from mutov.evidence import same_text
from mutov.formats import COVERAGE, MUTATION, MUTMUT, choose
from mutov.kinds import is_example
from mutov.locate import MOST_FILES, Meanings, Origin, Places
from mutov.model import (
    CoverageReport, FileCoverage, FileMutation, InputError, Mutant, MutationReport, Status,
)
from mutov.parsers import mutmut
from mutov.paths import (
    Matches, Normaliser, common_end, is_absolute, match, on_disk, read_inside, same_files,
)
from mutov.words import count, quoted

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
    def __init__(
        self, root: Path, path_map: Iterable[tuple[str, str]], added: Collection[str] = (),
        deleted: Collection[str] = (),
    ) -> None:
        """added, deleted: the files that the change adds and deletes, if one is looked at."""
        self.root = root
        self.warnings: list[str] = []
        self._normalise = Normaliser(root, path_map)
        self._below_root = Normaliser(root)
        self._meanings = Meanings(root, added, deleted)
        self._locate = self._meanings.now
        self.unclear: dict[str, list[str]] = {}
        """The files that a path could mean, if nothing decides between them, by its name in the
        results. That is no name of a file, so nothing can be joined with it by chance."""
        self._written: dict[str, str] = {}
        """Those paths as the reports have them."""
        self._doubtful: dict[str, list[str]] = {}
        """The same for paths where the root is likely, but not certain."""
        self._lost: set[str] = set()
        """Paths in the results that nothing below the root explains."""
        self._taken: list[tuple[str, str, str, list[str]]] = []
        """Paths that mean a file that the change adds, and could mean others without it: the kind of
        the report, the path, the added file, and the others."""
        self._readings: list[Reading] = []
        self._claimed: dict[str, set[str]] = {}
        """For each kind of report, the other files that its reports are surely about."""
        self._added, self._deleted = frozenset(added), deleted
        self._counts: dict[str, int] = {}
        self._sure: set[str] = set()
        """Paths in the results whose start is known, so another path is another file."""
        self._in_several_sources: dict[str, list[str]] = {}
        """Unclear paths from a Cobertura report with several folders."""
        self._unproven: list[str] = []
        self.empty_coverage: list[Path] = []
        """Reports without any measured line."""
        self.has_hits = False
        """Whether a test ran any line of any report."""
        self.unhit_coverage: list[Path] = []
        """Reports with measured lines of which no test ran any."""
        self.empty_mutation: list[Path] = []
        """Reports without any mutant."""
        self.without_result: dict[Path, Counter[Status]] = {}
        """Reports with mutants of which none has a result, and what they have instead."""
        self._times: dict[str, dict[str, float]] = {"coverage": {}, "mutation": {}}
        """When the oldest report about a file was written, for reports that hold no code."""

    def coverage(self, paths: Sequence[Path], chosen: str | None) -> dict[str, FileCoverage]:
        self._counts["coverage"] = len(paths)
        total: dict[str, FileCoverage] = {}
        for path in paths:
            report = self._read(path, lambda: _coverage_report(path, chosen))
            if not any(file.lines for file in report.files.values()):
                self.empty_coverage.append(path)
            elif not any(hits for file in report.files.values() for hits in file.lines.values()):
                self.unhit_coverage.append(path)
            else:
                self.has_hits = True
            files: dict[str, FileCoverage] = {}
            origin = Origin(self._locate.homes(path), self._locate.is_from_root(path), report.modules)
            places = self._places(path, self._in_folders(report, origin), origin, "coverage")
            for name, place in places.items():
                files.setdefault(place, FileCoverage()).add_run(report.files[name])
            for name, coverage in self._aligned(total, files, "coverage").items():
                total.setdefault(name, FileCoverage()).add_run(coverage)
                self._note_time("coverage", name, path)
        return total

    def mutation(self, paths: Sequence[Path], chosen: str | None) -> dict[str, FileMutation]:
        self._counts["mutation"] = len(paths)
        total: dict[str, FileMutation] = {}
        differing: list[str] = []
        for path in paths:
            homes = self._locate.homes(path)
            report = self._read(path, lambda: _mutation_report(path, chosen, self.root, homes))
            is_from_root = self._locate.is_from_root(path) or (
                default_places.is_default(self.root, path) and self._has_code_of_root(report)
            )
            if not any(file.mutants for file in report.files.values()):
                self.empty_mutation.append(path)
            statuses = Counter(m.status for file in report.files.values() for m in file.mutants)
            if statuses and not any(status.counts for status in statuses):
                self.without_result[path] = statuses
            files: dict[str, FileMutation] = {}
            if report.folder:
                # The normaliser needs a file to tell the root from a folder outside.
                own = self._normalise(posixpath.join(report.folder.replace("\\", "/"), "x"))
                if not is_absolute(own):
                    homes, is_from_root = [own.removesuffix("x"), *homes], True
            names = {name: self._normalise(name) for name in report.files}
            origin = Origin(homes, is_from_root, report.modules)
            for name, place in self._places(path, names, origin, "mutation").items():
                mutation = report.files[name]
                file = files.setdefault(
                    place, FileMutation(source=mutation.source, is_comparable=mutation.is_comparable)
                )
                file.mutants.extend(mutation.mutants)
                file.fits.extend(mutation.fits)
            for name, mutation in self._aligned(total, files, "mutation").items():
                if not mutation.is_comparable:
                    self._note_time("mutation", name, path)
                if name not in total:
                    total[name] = mutation
                    continue
                before = total[name]
                if None not in (before.source, mutation.source) and before.source != mutation.source:
                    differing.append(name)
                total[name] = FileMutation(
                    _join(before.mutants, mutation.mutants), before.source or mutation.source,
                    before.fits + mutation.fits, before.is_comparable and mutation.is_comparable,
                )
        if self.empty_mutation and len(self.empty_mutation) < len(paths):
            # Honest for a package with only types, for example. Stryker writes such a report.
            self.warnings.append(
                f"{len(self.empty_mutation)} of the {len(paths)} mutation reports "
                f"{'has' if len(self.empty_mutation) == 1 else 'have'} no mutants, "
                f"for example {str(self.empty_mutation[0])!r}. {NO_MUTANTS}"
            )
        if differing:
            self.warnings.append(
                f"The mutation reports have different source code for {count(len(differing), 'file', 'files')}, for "
                f"example {differing[0]!r}. Either the reports are from different commits, and "
                "some mutants are on the wrong line, or these are different files with the same "
                "name in several packages. Then run mutov once per package."
            )
        return total

    def _has_code_of_root(self, report: MutationReport) -> bool:
        """Whether it holds the source code of files, and the files of the root are the same."""
        return bool(report.files) and all(
            file.source and (here := read_inside(self.root, self._normalise(name))) is not None
            and same_text(file.source, here)
            for name, file in report.files.items()
        )

    def _note_time(self, kind: str, name: str, report: Path) -> None:
        times = self._times[kind]
        try:
            times[name] = min(report.stat().st_mtime, times.get(name, float("inf")))
        except OSError:  # Gone since it was read.
            pass

    def written(self, covered: str | None, mutated: str | None) -> float | None:
        """When the oldest report about a file was written, unless its code can be compared: a tool
        that changes the file in place gives it a new time."""
        times = self._times["mutation"].get(mutated or ""), self._times["coverage"].get(covered or "")
        if mutated and times[0] is None:
            return None
        return min((time for time in times if time is not None), default=None)

    def match(self, coverage: Iterable[str], mutation: Iterable[str]) -> Matches:
        matches = match(
            coverage, mutation, self._are_different, self._sure.__contains__, bool(self.unclear)
        )
        for mutated, covered in matches.pairs.items():
            if covered in self._lost or mutated in self._lost:
                self._unproven.append(covered)
            if self._locate.exists(covered) != self._locate.exists(mutated):
                matches.names[mutated] = covered if self._locate.exists(covered) else mutated
        files = {matches.names.get(m, c) for m, c in matches.pairs.items()}
        self._warn_about_lost(files.union(matches.coverage_only, matches.mutation_only))
        return matches

    def _read(self, path: Path, read: Callable[[], Report]) -> Report:
        try:
            report = read()
        except InputError as error:
            raise InputError(f"{str(path)!r}: {error}") from error
        self.warnings += [f"{str(path)!r}: {warning}" for warning in report.warnings]
        return report

    def _places(
        self, report: Path, names: dict[str, str], origin: Origin, kind: str
    ) -> dict[str, str]:
        """The place below the root for each name in a report, or a name that says that the place
        is unclear."""
        # An absolute path below the root needs no search, even if the file is gone. And the user
        # knows best.
        exact = {
            path for name, path in names.items()
            if is_absolute(name.replace("\\", "/")) and not is_absolute(path)
            and self._below_root(name) == path
            or self._normalise.is_mapped(name) and self._locate.exists(path)
        }
        modules = {names[name]: about for name, about in origin.modules.items() if names[name] == name}
        several = {path for path in names.values() if path in self._in_several_sources}
        places = self._meanings(
            set(names.values()) - exact - several, replace(origin, modules=modules)
        )
        places.unclear |= {path: self._in_several_sources[path] for path in several}
        self._lost |= places.lost
        self._sure |= exact | set(places.found.values())
        self._doubtful |= {
            places.found[path]: files for path, files in places.doubtful.items() if path in places.found
        }
        self._warn_about_places(report, places)
        self._taken += [
            (kind, path, places.found[path], files)
            for path, files in places.taken.items()
        ]
        self._readings.append(Reading(
            kind, origin.homes, dict(places.found), {path: real for path, (real, _) in modules.items()},
            places.unclear.keys(), places.lost,
        ))
        self._claimed.setdefault(kind, set()).update(
            exact, (file for path, file in places.found.items() if path not in places.taken)
        )
        for path, files in places.unclear.items():
            name = f"{path} ({kind}, unclear place)"
            self.unclear[name] = sorted(set(self.unclear.get(name, [])) | set(files))
            self._written[name] = path
            places.found[path] = name
        return {name: places.found.get(path, path) for name, path in names.items()}

    def _warn_about_places(self, report: Path, places: Places) -> None:
        if places.unclear:
            path = min(places.unclear)
            self.warnings.append(
                f"{str(report)!r}: {count(len(places.unclear), 'path', 'paths')}, for example {path!r}, "
                f"could be one of several files: {_listed(places.unclear[path])}. So these results are "
                f"not joined with those of the other report. To fix it, {self._advice(path, places.unclear[path])}."
            )
        if places.doubtful:
            path = min(places.doubtful)
            files = places.doubtful[path]
            self.warnings.append(
                f"{str(report)!r}: all its paths, for example {path!r}, exist below --root, but also "
                f"in another folder: {_listed(files)}. mutov took the files of --root. If this is "
                f"wrong, {self._advice(path, files)}."
            )

    def refuse_unclear(self, changed: Collection[str] | None) -> None:
        """For thresholds: they must not pass while it is open which file a result is about.
        changed: only these files count."""
        for name, files in sorted(self.unclear.items()):
            if changed is None or any(file in changed for file in files):
                path = self._written[name]
                raise InputError(
                    f"The thresholds need to know which file {path!r} in the reports is. "
                    f"{self._explain(path, files)}"
                )

    def taken(self, changed: Collection[str]) -> list[str]:
        """What is open because a path that means one changed file could mean another one too. Then
        the results of that one would leave the gate. It is not open if a report has the other."""
        doubts = Doubts(changed, self._added, self._existed, partial(read_inside, self.root))
        open_paths = doubts.others(self._readings)
        for reading in self._readings:
            for path in open_paths.keys() & reading.found.keys():
                open_paths[path].add(reading.found[path])
        for kind, path, new, files in self._taken:
            if any(file in changed and file not in self._claimed[kind] for file in files):
                open_paths.setdefault(path, set()).update([new, *files])
        return [self._explain(path, sorted(files)) for path, files in sorted(open_paths.items())]

    def _existed(self, path: str) -> bool:
        return path in self._deleted or self._locate.exists(path)

    def raising(self) -> dict[str, str]:
        """The same for older files that did not change: their good results would count for the added
        file. Each added file with what is open."""
        return {
            new: self._explain(path, sorted({new, *files}))
            for kind, path, new, files in self._taken if set(files) - self._claimed[kind]
        }

    def refuse_taken(self, changed: Collection[str]) -> None:
        if problems := self.taken(changed):
            raise InputError(
                f"The files that the branch changed make a path in the reports unclear. {problems[0]}"
            )

    def lost_among(self, files: Collection[str]) -> list[str]:
        """Those of the files that a path without a known place could mean."""
        lost = {posixpath.basename(path) for path in self._lost}
        return sorted(file for file in files if posixpath.basename(file) in lost)

    def explained_by(self, files: Collection[str]) -> set[str]:
        """The paths without a known place that could mean one of the files."""
        names = {posixpath.basename(file) for file in files}
        return {path for path in self._lost if posixpath.basename(path) in names}

    def refuse_lost(self, changed: Collection[str], known: Collection[str]) -> None:
        """The same for changed files that no report seems to have, but that a path without a
        known place could mean. known: the files in the reports."""
        by_name: dict[str, str] = {}
        for path in sorted(self._lost, reverse=True):
            by_name[posixpath.basename(path)] = path
        for file in sorted(set(changed) - set(known)):
            if lost := by_name.get(posixpath.basename(file)):
                raise InputError(
                    f"The thresholds need to know which file {lost!r} in the reports is. It could be "
                    f"{file!r}, which changed. {_map_advice(lost, [file])}."
                )

    def _in_folders(self, report: CoverageReport, origin: Origin) -> dict[str, str]:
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
        if len(folders) == 1:
            return names | {name: paths[0] for name, paths in choices.items()}
        found = self._locate({path for paths in choices.values() for path in paths}, origin).found
        several = {}
        for name, paths in choices.items():
            exist = sorted({p for path in paths if self._locate.exists(p := found.get(path, path))})
            if len(exist) == 1:
                names[name] = exist[0]
            elif exist:
                several[names[name]] = exist
        if several:
            self._in_several_sources |= several
            path = min(several)
            self.warnings.append(
                count(
                    len(several), "path of the Cobertura report is in more than one of its source folders",
                    "paths of the Cobertura report are in more than one of its source folders",
                )
                + f", for example {path!r}, which could be {_listed(several[path])}. The "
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
            if places := self.unclear.get(name) or self._doubtful.get(name):
                path = self._written.get(name, name)
                raise InputError(
                    f"{path!r} is in several {kind} reports. {self._explain(path, places)}"
                )
            if name in self._lost or same in self._lost:
                self._unproven.append(name)
        return {known.get(name, name): file for name, file in files.items()}

    def _are_different(self, one: str, other: str) -> bool:
        if self._locate.exists(one) and self._locate.exists(other):
            return not on_disk(self.root, one).samefile(on_disk(self.root, other))
        return one in self._sure and other in self._sure

    def _explain(self, path: str, places: Sequence[str]) -> str:
        listed = "\n".join(f"  {place!r}" for place in places[:20])
        if len(places) > 20:
            listed += f"\n  and {len(places) - 20} more"
        advice = self._advice(path, places)
        return f"{path!r} could be any of these files:\n{listed}\n{advice[0].upper()}{advice[1:]}."

    def _advice(self, path: str, places: Sequence[str]) -> str:
        """What to do about an unclear path."""
        # Nobody should be told to choose the copy that hides a change, or an example.
        places = sorted(places, key=lambda place: (place in self._added, place != path, is_example(place), place))
        if path in self._in_several_sources:
            return "write one report per source folder, instead of one for all of them"
        apart = self._locate.separately(place[: -common_end(path, place) or None] for place in places)
        if max(self._counts.values()) > 1:
            return apart  # --path-map changes the paths of all reports.
        return f"{_map_advice(path, places)}. For reports of several packages, {apart}"

    def _warn_about_lost(self, files: set[str]) -> None:
        # The change deleted or renamed these, so the root can be right.
        gone = self.explained_by(self._deleted)
        missing = sorted(
            file for file in files - gone
            if not self._locate.exists(file) and file not in self.unclear
        )
        if missing and len(missing) == len(files):
            self.warnings.append(
                f"None of the files in the reports exists below --root ({str(self.root)!r}), so "
                "mutov could not check that the same name means the same file. Set --root to your "
                "project folder."
            )
        elif self._unproven:
            self.warnings.append(
                count(
                    len(set(self._unproven)), "file is in several reports but not below --root",
                    "files are in several reports but not below --root",
                )
                + f", for example {min(self._unproven)!r}. mutov only assumes from the names that the "
                "same file is meant."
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


def _map_advice(path: str, places: Sequence[str]) -> str:
    pairs = [quoted(f"{path}={place}") for place in places]
    if len(pairs) == 1:
        return f"Use --path-map {pairs[0]} if it is that file. If not, it is gone, so run the tools again"
    return f"say which one it is, for example with --path-map {pairs[0]}"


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
