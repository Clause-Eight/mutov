"""One sentence for a result without findings. It must never read as "all good" when nothing was
checked: no changed lines, no mutants, or only mutants that were left out."""

from mutov.merge import Result
from mutov.model import Status


def has_judged_lines(result: Result) -> bool:
    return bool(result.totals.weak or result.totals.verified)


def verdict(result: Result) -> str:
    totals = result.totals
    line = "changed line" if result.base else "line"
    if totals.weak:
        text = (
            f"The mutation tool did not test its changes on {_count(totals.weak, 'covered line')}, "
            "so there is no finding to show."
        )
    elif totals.verified:
        text = f"No weak lines: the tests noticed every change that counts on {_count(totals.verified, line)}."
    elif totals.coverable_lines or totals.detected or totals.undetected:
        text = f"Nothing is known about these tests: no covered {line} has a mutation result that counts."
    else:
        text = f"No {line} is in the reports, so there is nothing to check."
    return " ".join([text, *left_out(result)])


def left_out(result: Result) -> list[str]:
    """What the weak lines do not include. Never silent."""
    notes = []
    if ignored := result.totals.ignored_mutants:
        notes.append(f"{_count(ignored, 'missed change')} left out by --ignore.")
    if lost := _survivors_off_the_map(result):
        notes.append(
            f"{_count(lost, 'missed change')} on lines without coverage data, "
            "counted in the scores only."
        )
    return notes


def _survivors_off_the_map(result: Result) -> int:
    count = 0
    for file in result.files:
        measured = {line.number for line in file.lines}
        count += sum(
            1 for mutant in file.mutants
            if mutant.status is Status.SURVIVED and mutant.start_line not in measured
        )
    return count


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"
