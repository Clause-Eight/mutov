"""The shared model. Parsers convert their format to these types and know nothing else."""

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum


class InputError(Exception):
    """Bad input or usage. The command prints it and exits with code 2."""


class Status(Enum):
    KILLED = "Killed"
    TIMEOUT = "Timeout"
    SURVIVED = "Survived"
    NO_COVERAGE = "NoCoverage"
    COMPILE_ERROR = "CompileError"
    RUNTIME_ERROR = "RuntimeError"
    IGNORED = "Ignored"
    PENDING = "Pending"

    @property
    def is_detected(self) -> bool:
        return self in (Status.KILLED, Status.TIMEOUT)

    @property
    def is_undetected(self) -> bool:
        return self in (Status.SURVIVED, Status.NO_COVERAGE)

    @property
    def counts(self) -> bool:
        return self.is_detected or self.is_undetected


class LineState(Enum):
    UNCOVERED = "uncovered"
    WEAK = "weak"
    VERIFIED = "verified"
    UNJUDGED = "unjudged"


class FileStatus(Enum):
    MATCHED = "matched"
    NOT_MUTATED = "not mutated"
    NO_COVERAGE_DATA = "no coverage data"


@dataclass
class FileCoverage:
    lines: dict[int, int] = field(default_factory=dict)
    """Hits per coverable line."""
    branches: dict[tuple[int, str, str], int] = field(default_factory=dict)
    """Times taken, per (line, block, branch)."""

    def add(self, other: "FileCoverage") -> None:
        for line, hits in other.lines.items():
            self.lines[line] = self.lines.get(line, 0) + hits
        for branch, taken in other.branches.items():
            self.branches[branch] = self.branches.get(branch, 0) + taken

    def keep_most(self, other: "FileCoverage") -> None:
        """For two descriptions of the same run: a line counts once."""
        for line, hits in other.lines.items():
            self.lines[line] = max(self.lines.get(line, 0), hits)
        self._join_branches(other, max)

    def add_run(self, other: "FileCoverage") -> None:
        """For another run of the tests, perhaps from a report in another format."""
        for line, hits in other.lines.items():
            self.lines[line] = self.lines.get(line, 0) + hits
        self._join_branches(other, int.__add__)

    def _join_branches(
        self, other: "FileCoverage", join: Callable[[int, int], int]
    ) -> None:
        mine, theirs = _by_line(self.branches), _by_line(other.branches)
        for line, new in theirs.items():
            old = mine.get(line, {})
            if old.keys() != new.keys():
                # The formats name branches differently, so joining them would count some twice.
                # If neither has more taken ones, the one with more branches hides nothing.
                better = max(
                    old, new, key=lambda found: (sum(1 for taken in found.values() if taken), len(found))
                )
                for branch in old:
                    del self.branches[branch]
                self.branches.update(better)
            else:
                self.branches.update({branch: join(old[branch], new[branch]) for branch in new})


Branches = dict[tuple[int, str, str], int]


def _by_line(branches: Branches) -> dict[int, Branches]:
    lines: dict[int, Branches] = {}
    for branch, taken in branches.items():
        lines.setdefault(branch[0], {})[branch] = taken
    return lines


@dataclass(frozen=True)
class Mutant:
    id: str
    file: str
    start_line: int
    end_line: int
    mutator: str
    replacement: str | None
    status: Status
    description: str | None
    start_column: int = 1
    end_column: int = 1
    """Not part of the mutant, as in the report format."""
    is_whole_lines: bool = False
    """The location covers whole lines, and the replacement can be only those that changed."""
    has_stable_id: bool = False
    """The id is the same in each run of the tool. Stryker, for example, counts from 0."""
    has_utf16_columns: bool = False
    """Columns count UTF-16 units, as in JavaScript and .NET, not characters."""


@dataclass
class FileMutation:
    mutants: list[Mutant] = field(default_factory=list)
    source: str | None = None
    fits: list[Callable[[str], bool]] = field(default_factory=list)
    """For each report with evidence: whether it can have been made from a given source."""
    is_comparable: bool = False
    """The evidence is the code itself, so an edit does not stay hidden."""


@dataclass
class CoverageReport:
    files: dict[str, FileCoverage] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    folders: list[str] = field(default_factory=list)
    """Where the report says that relative paths start. Cobertura has these."""
    modules: dict[str, tuple[str, str]] = field(default_factory=dict)
    """For paths that start with the package of a Java class: each with its form without anything
    before it, and the module that the report names, or nothing."""


@dataclass
class MutationReport:
    files: dict[str, FileMutation] = field(default_factory=dict)
    modules: dict[str, tuple[str, str]] = field(default_factory=dict)
    """As in CoverageReport."""
    warnings: list[str] = field(default_factory=list)
    folder: str | None = None
    """Where the report says that relative paths start."""
