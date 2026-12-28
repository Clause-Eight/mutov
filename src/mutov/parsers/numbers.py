"""Whole numbers from reports. Security: a report must not make later steps loop or print
numbers without end, so each kind of number has a limit."""

LAST_LINE = 10_000_000
MOST_HITS = 10**15
MOST_BRANCHES = 10_000


def whole(text: str, minimum: int, maximum: int) -> int:
    number = int(text)
    if number < minimum:
        raise ValueError(f"{number} is less than {minimum}")
    if number > maximum:
        raise ValueError(f"{number} is more than {maximum}")
    return number


def line_number(text: str) -> int:
    return whole(text, 1, LAST_LINE)


def hit_count(text: str) -> int:
    """Counters can overflow to huge values. All that matters is that the line ran."""
    return min(whole(text, 0, 10**30), MOST_HITS)


def branches(line: int, covered: int, total: int) -> dict[tuple[int, str, str], int]:
    """For formats that count the branches of a line but do not say which ones were taken."""
    if not 0 <= covered <= total <= MOST_BRANCHES:
        raise ValueError(f"{covered} of {total} branches is not possible")
    return {(line, "", str(index)): int(index < covered) for index in range(total)}
