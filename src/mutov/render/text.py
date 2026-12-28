"""One "path:line: message" row per finding. Editors and terminals make these rows clickable."""

from mutov.findings import Finding
from mutov.merge import Result
from mutov.paths import Matches
from mutov.render.plain import log_line, plain


def render(result: Result, matches: Matches, found: list[Finding]) -> str:
    return "".join(
        f"{log_line(f'{f.path}:{f.line}: {f.sentence}')} [{plain(f.mutator)}]".replace("##[", "## [")
        + "\n"
        for f in found
    )
