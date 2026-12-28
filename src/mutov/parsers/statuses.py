"""What to do about a mutant status that mutov does not know."""

from collections import Counter

from mutov.words import count

MOST_NAMES = 5


def unknown_statuses(counts: Counter[str]) -> list[str]:
    """One new status should not make a whole report useless, but it must not be left out of the
    scores in silence either."""
    if not counts:
        return []
    names = ", ".join(f"{name[:40]!r} ({number})" for name, number in counts.most_common(MOST_NAMES))
    more = ", ..." if len(counts) > MOST_NAMES else ""
    return [
        count(
            counts.total(), "mutant has a status that mutov does not know, and is left out: ",
            "mutants have a status that mutov does not know, and are left out: ",
        )
        + f"{names}{more}."
    ]
