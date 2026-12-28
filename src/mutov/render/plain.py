"""Security: report text is untrusted. These helpers make it safe for one line of plain output."""

from collections.abc import Iterable

from mutov.findings import Finding

LONGEST = 300


def plain(text: str, longest: int = LONGEST) -> str:
    """One line, without control, direction or other invisible characters."""
    text = " ".join(text.split())
    text = text if len(text) <= longest else text[: longest - 1].rstrip() + "…"
    return "".join(c if c.isprintable() else "?" for c in text)


def log_line(text: str) -> str:
    """The GitHub runner obeys "::command::" at the start of a line and "##[command]" anywhere."""
    text = plain(text).replace("##[", "## [")
    return "./" + text if text.startswith("::") else text


def by_line(found: Iterable[Finding]) -> list[tuple[str, int, list[Finding]]]:
    """Findings of one line together, in the order in which the lines first appear."""
    lines: dict[tuple[str, int], list[Finding]] = {}
    for finding in found:
        lines.setdefault((finding.path, finding.line), []).append(finding)
    return [(path, line, on_line) for (path, line), on_line in lines.items()]
