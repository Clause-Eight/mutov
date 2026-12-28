"""A short summary for a pull request comment."""

import re

from covmut.merge import MergedFile, Result
from covmut.paths import Matches
from covmut.render import percent

FILES = 10
WARNINGS = 10
LONGEST = 300


def render(result: Result, matches: Matches) -> str:
    totals = result.totals
    lines = [
        "## Coverage and mutation results",
        "",
        "| Line coverage | Mutation score | Covered mutation score |",
        "|---|---|---|",
        f"| {percent(totals.line_coverage)} | {percent(totals.mutation_score)} "
        f"| {percent(totals.covered_mutation_score)} |",
        "",
        f"Lines: {totals.verified} verified, **{totals.weak} weak**, "
        f"{totals.unjudged} unjudged, {totals.uncovered} uncovered.",
        "",
        f"Files: {len(matches.pairs)} matched, {len(matches.coverage_only)} only in coverage, "
        f"{len(matches.mutation_only)} only in mutation.",
    ]
    weakest = most_weak(result)[:FILES]
    if weakest:
        lines += [
            "",
            "### Files with most weak lines",
            "",
            "| File | Weak lines | Line coverage | Mutation score |",
            "|---|---|---|---|",
        ]
        lines += [
            f"| {_escape(file.path)} | {file.counts.weak} "
            f"| {percent(file.counts.line_coverage)} | {percent(file.counts.mutation_score)} |"
            for file in weakest
        ]
    if result.warnings:
        lines += ["", "### Warnings", ""]
        lines += [f"- {_escape(warning)}" for warning in result.warnings[:WARNINGS]]
    return "\n".join(lines) + "\n"


def most_weak(result: Result) -> list[MergedFile]:
    weak = [file for file in result.files if file.counts.weak]
    return sorted(weak, key=lambda file: (-file.counts.weak, file.path))


def _escape(text: str) -> str:
    """Security: paths come from a report. As character codes, they cannot become HTML,
    table cells, links or @mentions."""
    text = text if len(text) <= LONGEST else text[:LONGEST] + "..."
    text = "".join(c if c.isprintable() else "?" for c in text)
    return re.sub(r"[^\w\s./,;'-]|_", lambda found: f"&#{ord(found[0])};", text)
