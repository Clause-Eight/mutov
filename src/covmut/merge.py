"""Line states and metrics. Pure functions, no I/O."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, fields

from covmut.model import (
    FileCoverage, FileMutation, FileStatus, LineState, Mutant, Status,
)
from covmut.paths import Matches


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
    counts: Counts
    source: str | None
    """From the mutation report, so the mutants' lines fit it."""


@dataclass(frozen=True)
class Result:
    files: list[MergedFile]
    totals: Counts
    warnings: list[str]


def merge(
    coverage: dict[str, FileCoverage], mutation: dict[str, FileMutation], matches: Matches
) -> Result:
    files = [
        merge_file(_best_name(covered, mutated), coverage[covered], mutation[mutated])
        for mutated, covered in matches.pairs.items()
    ]
    files += [merge_file(path, coverage[path], None) for path in matches.coverage_only]
    files += [merge_file(path, None, mutation[path]) for path in matches.mutation_only]
    files.sort(key=lambda file: file.path)
    return Result(files, sum((file.counts for file in files), Counts()), _warnings(files))


def _best_name(one: str, other: str) -> str:
    """An absolute path here has a prefix from another machine. Of two relative paths, the
    shorter one lacks a folder: Infection, for example, leaves out src/."""
    return max(one, other, key=lambda path: (not path.startswith("/"), len(path)))


def merge_file(
    path: str, coverage: FileCoverage | None, mutation: FileMutation | None
) -> MergedFile:
    hits = coverage.lines if coverage else {}
    branches = coverage.branches if coverage else {}
    mutants = sorted(
        mutation.mutants if mutation else [], key=lambda m: (m.start_line, m.end_line, m.id)
    )
    counting = [mutant for mutant in mutants if mutant.status.counts]
    on_line: dict[int, list[Mutant]] = {}
    for mutant in counting:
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
        mutants=mutants,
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
        warnings.append(f"{pending} mutants are still Pending; the mutation run did not finish.")
    killed_unrun = missed_run = 0
    for file in files:
        hits = {line.number: line.hits for line in file.lines}
        for mutant in file.mutants:
            line_hits = hits.get(mutant.start_line)
            killed_unrun += mutant.status is Status.KILLED and line_hits == 0
            missed_run += mutant.status is Status.NO_COVERAGE and bool(line_hits)
    if killed_unrun or missed_run:
        warnings.append(
            f"The reports disagree: {killed_unrun} Killed mutants are on lines with no hits, and "
            f"{missed_run} NoCoverage mutants are on lines with hits. They may come from "
            "different commits or test sets."
        )
    return warnings
