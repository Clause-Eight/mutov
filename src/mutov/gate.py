"""Thresholds for CI."""

from collections.abc import Collection
from dataclasses import dataclass
from fractions import Fraction

from mutov.merge import Counts, Result
from mutov.words import count


@dataclass(frozen=True)
class Limits:
    min_coverage: Fraction | None = None
    min_mutation: Fraction | None = None
    min_covered_mutation: Fraction | None = None
    max_weak_lines: int | None = None

    @property
    def any(self) -> bool:
        return self != Limits()


def has_measured_lines(result: Result) -> bool:
    """Whether the reports say anything about the lines in the result. A missed change that
    reaches into a changed line counts, although it starts on another one."""
    totals = result.totals
    return bool(
        totals.coverable_lines or totals.detected or totals.undetected or result.missed_on_unchanged
        or any(file.mutants for file in result.files)
    )


def depends_on(result: Result, limits: Limits, paths: Collection[str]) -> bool:
    """Whether a percentage is reached only with the results of these files."""
    rest = Counts()
    for file in result.files:
        if file.path not in paths:
            rest += file.counts
    judged = rest.detected + rest.undetected
    return bool(failures(rest, Limits(
        limits.min_coverage if rest.coverable_lines else None,
        limits.min_mutation if judged else None,
        limits.min_covered_mutation if rest.detected + rest.survived else None,
    )))


def failures(totals: Counts, limits: Limits) -> list[str]:
    """One sentence for each threshold that is not met."""
    detected = totals.detected
    checks = [
        ("Line coverage", "lines", limits.min_coverage, totals.covered_lines, totals.coverable_lines),
        ("The mutation score", "mutants", limits.min_mutation, detected, detected + totals.undetected),
        (
            "The covered mutation score", "mutants",
            limits.min_covered_mutation, detected, detected + totals.survived,
        ),
    ]
    failed = [
        problem for name, unit, minimum, part, whole in checks
        if minimum is not None and (problem := _too_low(name, unit, minimum, part, whole))
    ]
    most = limits.max_weak_lines
    missed = totals.weak + totals.unmeasured_lines
    if most is not None and missed > most:
        failed.append(
            f"{count(missed, 'line', 'lines')} with missed changes ({totals.weak} weak, "
            f"{totals.unmeasured_lines} without coverage data), the limit is {most}."
        )
    return failed


def _too_low(name: str, unit: str, minimum: Fraction, part: int, whole: int) -> str | None:
    needed = f"{float(minimum):g}%"
    if not whole:
        return f"{name} is n/a, as there are no {unit} to count, but at least {needed} is required."
    # Fractions, because 29 of 100 as a float is less than 29%.
    ratio = Fraction(100 * part, whole)
    if ratio >= minimum:
        return None
    # Rounds down, so that 79.999% is not shown as "80.00%, but at least 80% is required".
    shown = f"{int(ratio * 100) / 100:.2f}%"
    return f"{name} is {shown} ({part} of {whole} {unit}), but at least {needed} is required."
