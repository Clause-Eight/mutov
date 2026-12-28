"""GitHub Actions annotations: one warning per line with a missed change.

https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands
"""

from mutov.findings import Finding
from mutov.merge import Result
from mutov.paths import Matches
from mutov.render.listed import listed
from mutov.render.plain import by_line, sentence
from mutov.render.verdict import has_judged_lines, verdict
from mutov.safe import safe_line

MOST = 10
"""GitHub shows 10 warnings per step and drops the rest without a word."""
SENTENCES = 5


def render(
    result: Result, matches: Matches, found: list[Finding], folder: str = ""
) -> str:
    """folder: goes in front of the paths, and ends with "/"."""
    found = listed(result, found, folder)
    if not found and not has_judged_lines(result):
        return f"::notice title=mutov::{_data(verdict(result))}\n"
    lines = by_line(found)
    rows = [_warning(path, line, on_line) for path, line, on_line in lines[:MOST]]
    if len(lines) > MOST:
        rows.append(
            f"mutov: {len(lines) - MOST} more lines have no annotation, because GitHub shows "
            f"{MOST} per step. The other reports list them all."
        )
    return "".join(row + "\n" for row in rows)


def _warning(path: str, line: int, on_line: list[Finding]) -> str:
    sentences = [sentence(finding) for finding in on_line[:SENTENCES]]
    if len(on_line) > SENTENCES:
        sentences.append(f"{len(on_line) - SENTENCES} more changes are not noticed either.")
    # The path must stay as it is, or GitHub finds no file: it is escaped, not shortened.
    return (
        f"::warning file={_property(path)},line={line},title=Not checked by tests::"
        + _data("\n".join(sentences))
    )


def _data(text: str) -> str:
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _property(text: str) -> str:
    return _data(safe_line(text)).replace(":", "%3A").replace(",", "%2C")
