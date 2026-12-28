"""Line states and metrics. Pure functions, no I/O."""

from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, fields

from mutov.model import (
    FileCoverage, FileMutation, FileStatus, LineState, Mutant, Status,
)
from mutov.paths import Matches, is_absolute
from mutov.words import count


@dataclass(frozen=True)
class Counts:
    """Raw counts. Ratios always come from these, so totals are never averages."""

    covered_lines: int = 0
    coverable_lines: int = 0
    covered_branches: int = 0
    branches: int = 0
    detected: int = 0
    undetected: int = 0
    survived: int = 0
    uncovered: int = 0
    weak: int = 0
    verified: int = 0
    unjudged: int = 0
    unmapped_mutants: int = 0
    ignored_mutants: int = 0
    """Undetected, but left out of findings and weak lines on request."""
    timeouts: int = 0
    """Detected, but a time limit that is too short makes them of survivors."""
    unmeasured_survivors: int = 0
    """Survived on lines without coverage data. Findings, but these lines have no state."""
    unmeasured_lines: int = 0
    """The lines of those. They count for --max-weak-lines."""

    def __add__(self, other: "Counts") -> "Counts":
        return Counts(*(getattr(self, f.name) + getattr(other, f.name) for f in fields(self)))

    @property
    def line_coverage(self) -> float | None:
        return _ratio(self.covered_lines, self.coverable_lines)

    @property
    def mutation_score(self) -> float | None:
        return _ratio(self.detected, self.detected + self.undetected)

    @property
    def covered_mutation_score(self) -> float | None:
        return _ratio(self.detected, self.detected + self.survived)


def _ratio(part: int, whole: int) -> float | None:
    return part / whole if whole else None


@dataclass(frozen=True)
class Line:
    number: int
    hits: int
    state: LineState


@dataclass(frozen=True)
class MergedFile:
    path: str
    status: FileStatus
    lines: list[Line]
    mutants: list[Mutant]
    """Without the ignored ones."""
    counts: Counts
    source: str | None
    """From the mutation report, so the mutants' lines fit it."""


@dataclass(frozen=True)
class Result:
    files: list[MergedFile]
    """Sorted by path."""
    totals: Counts
    warnings: list[str]
    base: str | None = None
    """The --diff-base, if the result has only the lines changed since then."""
    changed: Mapping[str, set[int]] | None = None
    """Those lines, by path."""
    missed_on_unchanged: int = 0
    """Missed changes that are not in the result: they reach into changed lines, but start on an
    unchanged one."""


def merge(
    coverage: dict[str, FileCoverage],
    mutation: dict[str, FileMutation],
    matches: Matches,
    *,
    base: str | None = None,
    changed: Mapping[str, set[int]] | None = None,
    is_ignored: Callable[[str, Mutant], bool] | None = None,
) -> Result:
    """changed: keep only these lines of these files, by their path in the result.
    base: where the changes start, as the user wrote it.
    is_ignored: says whether to leave an undetected mutant of a file out of the weak lines."""
    named = [
        (path, coverage[covered] if covered else None, mutation[mutated] if mutated else None)
        for path, (covered, mutated) in names(matches).items()
    ]
    missed_on_unchanged = 0
    if changed is not None:
        missed_on_unchanged = sum(
            1 for path, _, mutated in named if mutated and path in changed
            for mutant in mutated.mutants
            if _is_missed_nearby(mutant, changed[path]) and not (is_ignored and is_ignored(path, mutant))
        )
        named = [
            (path, _covered_on(covered, changed[path]), _mutated_on(mutated, changed[path]))
            for path, covered, mutated in named if path in changed
        ]
    files = [
        merge_file(path, covered, mutated, is_ignored)
        for path, covered, mutated in sorted(named, key=lambda file: file[0])
    ]
    totals = sum((file.counts for file in files), Counts())
    return Result(files, totals, _warnings(files), base, changed, missed_on_unchanged)


def _is_missed_nearby(mutant: Mutant, lines: set[int]) -> bool:
    """Reaches into changed lines without starting on one."""
    if mutant.status is not Status.SURVIVED or mutant.start_line in lines:
        return False
    span = range(mutant.start_line + 1, mutant.end_line + 1)
    # The shorter one is searched, because a report can claim any last line.
    return any(line in span for line in lines) if len(lines) < len(span) else any(
        line in lines for line in span
    )


def _covered_on(coverage: FileCoverage | None, lines: set[int]) -> FileCoverage | None:
    return coverage and FileCoverage(
        {line: hits for line, hits in coverage.lines.items() if line in lines},
        {branch: taken for branch, taken in coverage.branches.items() if branch[0] in lines},
    )


def _mutated_on(mutation: FileMutation | None, lines: set[int]) -> FileMutation | None:
    return mutation and FileMutation(
        [mutant for mutant in mutation.mutants if mutant.start_line in lines], mutation.source
    )


def names(matches: Matches) -> dict[str, tuple[str | None, str | None]]:
    """The path of each file in the result, with its paths in the coverage and the mutation."""
    named: dict[str, tuple[str | None, str | None]] = {
        matches.names.get(mutated) or _best_name(covered, mutated): (covered, mutated)
        for mutated, covered in matches.pairs.items()
    }
    named |= {path: (path, None) for path in matches.coverage_only}
    return named | {path: (None, path) for path in matches.mutation_only}


def _best_name(one: str, other: str) -> str:
    """An absolute path here has a prefix from another machine. Of two relative paths, the
    shorter one lacks a folder: Infection, for example, leaves out src/."""
    return max(one, other, key=lambda path: (not is_absolute(path), len(path)))


def merge_file(
    path: str,
    coverage: FileCoverage | None,
    mutation: FileMutation | None,
    is_ignored: Callable[[str, Mutant], bool] | None = None,
) -> MergedFile:
    hits = coverage.lines if coverage else {}
    branches = coverage.branches if coverage else {}
    mutants = sorted(
        mutation.mutants if mutation else [], key=lambda m: (m.start_line, m.end_line, m.id)
    )
    counting = [mutant for mutant in mutants if mutant.status.counts]
    ignored = {
        id(mutant) for mutant in counting
        if is_ignored and mutant.status.is_undetected and is_ignored(path, mutant)
    }
    unmeasured = [
        mutant.start_line for mutant in counting if mutant.status is Status.SURVIVED
        and mutant.start_line and mutant.start_line not in hits and id(mutant) not in ignored
    ]
    on_line: dict[int, list[Mutant]] = {}
    for mutant in counting:
        if id(mutant) in ignored:
            continue
        on_line.setdefault(mutant.start_line, []).append(mutant)
    lines = [Line(n, hits[n], line_state(hits[n], on_line.get(n, []))) for n in sorted(hits)]
    states = Counter(line.state for line in lines)
    return MergedFile(
        path=path,
        status=(
            FileStatus.NO_COVERAGE_DATA if coverage is None
            else FileStatus.NOT_MUTATED if mutation is None
            else FileStatus.MATCHED
        ),
        lines=lines,
        mutants=[mutant for mutant in mutants if id(mutant) not in ignored],
        source=mutation.source if mutation else None,
        counts=Counts(
            covered_lines=sum(1 for line in lines if line.hits),
            coverable_lines=len(lines),
            covered_branches=sum(1 for taken in branches.values() if taken),
            branches=len(branches),
            detected=sum(1 for mutant in counting if mutant.status.is_detected),
            undetected=sum(1 for mutant in counting if mutant.status.is_undetected),
            survived=sum(1 for mutant in counting if mutant.status is Status.SURVIVED),
            uncovered=states[LineState.UNCOVERED],
            weak=states[LineState.WEAK],
            verified=states[LineState.VERIFIED],
            unjudged=states[LineState.UNJUDGED],
            unmapped_mutants=(
                sum(1 for mutant in counting if mutant.start_line not in hits) if coverage else 0
            ),
            ignored_mutants=len(ignored),
            timeouts=sum(1 for mutant in counting if mutant.status is Status.TIMEOUT),
            unmeasured_survivors=len(unmeasured),
            unmeasured_lines=len(set(unmeasured)),
        ),
    )


def line_state(hits: int, mutants: Iterable[Mutant]) -> LineState:
    """The first rule that fits wins."""
    statuses = [mutant.status for mutant in mutants]
    if hits == 0:
        return LineState.UNCOVERED
    if any(status.is_undetected for status in statuses):
        return LineState.WEAK
    if any(status.is_detected for status in statuses):
        return LineState.VERIFIED
    return LineState.UNJUDGED


def _warnings(files: list[MergedFile]) -> list[str]:
    warnings = []
    pending = sum(1 for f in files for m in f.mutants if m.status is Status.PENDING)
    if pending:
        warnings.append(
            f"{count(pending, 'mutant is still Pending', 'mutants are still Pending')}: the mutation run did not finish, or you chose only a "
            "part."
        )
    killed_unrun = missed_run = 0
    for file in files:
        hits = {line.number: line.hits for line in file.lines}
        for mutant in file.mutants:
            line_hits = hits.get(mutant.start_line)
            killed_unrun += mutant.status is Status.KILLED and line_hits == 0
            missed_run += mutant.status is Status.NO_COVERAGE and bool(line_hits)
    if killed_unrun or missed_run:
        warnings.append(
            f"The reports disagree: {count(killed_unrun, 'Killed mutant is', 'Killed mutants are')} on "
            "lines with no hits, and "
            f"{count(missed_run, 'NoCoverage mutant is', 'NoCoverage mutants are')} on lines with hits. A few are normal, when only "
            "part of a line runs. Many mean that the reports come from different commits or test "
            "sets."
        )
    return warnings
