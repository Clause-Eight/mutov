"""One "path:line: message" row per finding. Editors and terminals make these rows clickable."""

from mutov.findings import Finding
from mutov.merge import Result
from mutov.paths import Matches
from mutov.render.plain import plain, sentence
from mutov.safe import safe_line


def render(result: Result, matches: Matches, found: list[Finding]) -> str:
    return "".join(
        safe_line(f"{f.path}:{f.line}: {sentence(f)} [{plain(f.mutator)}]") + "\n"
        for f in found
    )
