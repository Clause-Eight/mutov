"""What to do about a mutant status that mutov does not know."""

from collections import Counter

MOST_NAMES = 5


def unknown_statuses(counts: Counter[str]) -> list[str]:
    """One new status should not make a whole report useless, but it must not be left out of the
    scores in silence either."""
    if not counts:
        return []
    names = ", ".join(f"{name[:40]!r} ({count})" for name, count in counts.most_common(MOST_NAMES))
    more = ", ..." if len(counts) > MOST_NAMES else ""
    return [
        f"{counts.total()} mutants have a status that mutov does not know, and are left out: "
        f"{names}{more}."
    ]
