"""What the outputs for people and other programs share."""

from collections.abc import Iterable

from mutov.findings import Finding
from mutov.safe import safe_line

LONGEST = 300


def plain(text: str, longest: int = LONGEST) -> str:
    """One short line that is safe to show anywhere, also in the log of a CI job."""
    text = " ".join(text.split())
    text = text if len(text) <= longest else text[: longest - 1].rstrip() + "…"
    return safe_line(text)


def by_line(found: Iterable[Finding]) -> list[tuple[str, int, list[Finding]]]:
    """Findings of one line together, in the order in which the lines first appear."""
    lines: dict[tuple[str, int], list[Finding]] = {}
    for finding in found:
        lines.setdefault((finding.path, finding.line), []).append(finding)
    return [(path, line, on_line) for (path, line), on_line in lines.items()]
