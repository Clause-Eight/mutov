"""The shared model. Parsers convert their format to these types and know nothing else."""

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


@dataclass
class FileMutation:
    mutants: list[Mutant] = field(default_factory=list)
    source: str | None = None


@dataclass
class CoverageReport:
    files: dict[str, FileCoverage] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


@dataclass
class MutationReport:
    files: dict[str, FileMutation] = field(default_factory=dict)
