"""One sentence for a result without findings. It must never read as "all good" when nothing was
checked: no changed lines, no mutants, or only mutants that were left out."""

from mutov.merge import Result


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
    elif totals.verified and totals.unmeasured_survivors:
        text = "There are no weak lines among those with coverage data."
    elif totals.verified:
        text = f"No weak lines: the tests noticed every change that counts on {_count(totals.verified, line)}."
    elif totals.coverable_lines or totals.detected or totals.undetected:
        text = f"Nothing is known about these tests: no covered {line} has a mutation result that counts."
    else:
        text = f"No {line} is in the reports, so there is nothing to check."
    return " ".join([text, *left_out(result)])


def left_out(result: Result) -> list[str]:
    """What the number of weak lines does not include. Never silent."""
    notes = []
    if ignored := result.totals.ignored_mutants:
        notes.append(f"{_count(ignored, 'missed change')} left out by --ignore.")
    if apart := result.totals.unmeasured_survivors:
        notes.append(f"{_count(apart, 'missed change')} on lines without coverage data.")
    if across := result.missed_on_unchanged:
        notes.append(
            f"{_count(across, 'missed change')} not shown: the code reaches into changed lines, "
            "but starts on an unchanged line."
        )
    return notes


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"
