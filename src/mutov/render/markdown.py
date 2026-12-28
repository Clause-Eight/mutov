"""A short summary for a pull request comment."""

import re
from collections.abc import Sequence

from mutov.findings import Finding
from mutov.merge import MergedFile, Result
from mutov.paths import Matches
from mutov.render import percent
from mutov.render.listed import listed
from mutov.render.plain import by_line, plain, sentence
from mutov.render.verdict import left_out, verdict

LINES = 10
FILES = 10
WARNINGS = 10
MOST_CHARACTERS = 30_000
"""GitHub takes 65,536 in a comment and Bitbucket 32,768."""


def render(
    result: Result, matches: Matches, found: Sequence[Finding], folder: str = ""
) -> str:
    """folder: goes in front of the paths, and ends with "/"."""
    found = listed(result, found, folder)
    totals = result.totals
    parts = [
        [
            "## Coverage and mutation results",
            "",
            *_scope(result),
            _headline(result),
            "",
            "| Line coverage | Mutation score | Covered mutation score |",
            "|---|---|---|",
            f"| {percent(totals.line_coverage)} | {percent(totals.mutation_score)} "
            f"| {percent(totals.covered_mutation_score)} |",
            "",
            f"Lines: {totals.verified} verified, **{totals.weak} weak**, "
            f"{totals.unjudged} unjudged, {totals.uncovered} uncovered.",
            *([] if not totals.weak else left_out(result)),
        ],
        _changes(found),
        _files(result, folder, has_changes=bool(found)),
        _warnings(result),
        [
            "",
            f"Files: {len(matches.pairs)} matched, {len(matches.coverage_only)} only in coverage, "
            f"{len(matches.mutation_only)} only in mutation.",
        ],
    ]
    return _fit(parts)


def _scope(result: Result) -> list[str]:
    if result.base is None:
        return []
    base = result.base[:12] if re.fullmatch(r"[0-9a-f]{40}", result.base) else result.base
    return [f"Only lines changed since {_escape(base)}.", ""]


def _headline(result: Result) -> str:
    weak = result.totals.weak
    if not weak:
        return verdict(result)
    kind = "changed line" if result.base else "line"
    lines = f"1 {kind} runs" if weak == 1 else f"{weak} {kind}s run"
    return f"**{lines} in tests but can change without a test failing.**"


def _changes(found: Sequence[Finding]) -> list[str]:
    lines = by_line(found)
    if not lines:
        return []
    rows = ["", "### What the tests did not notice", ""]
    for path, line, on_line in lines[:LINES]:
        more = f" (and {len(on_line) - 1} more on this line)" if len(on_line) > 1 else ""
        rows.append(f"- **{_escape(path)}:{line}** {_escape(sentence(on_line[0]))}{more}")
    if len(lines) > LINES:
        rows.append(f"- and {len(lines) - LINES} more lines")
    order = "Most missed changes on one line first, then path and line."
    if not all(finding.has_coverage_data for finding in found):
        order += " Lines without coverage data come last."
    return [*rows, "", order]


def _files(result: Result, folder: str, has_changes: bool) -> list[str]:
    weakest = most_weak(result)
    if not weakest or (len(weakest) == 1 and has_changes):
        return []
    rows = [
        "",
        "### Files with most weak lines",
        "",
        "| File | Weak lines | Line coverage | Mutation score |",
        "|---|---|---|---|",
    ]
    return rows + [
        f"| {_escape(folder + file.path)} | {file.counts.weak} "
        f"| {percent(file.counts.line_coverage)} | {percent(file.counts.mutation_score)} |"
        for file in weakest[:FILES]
    ]


def _warnings(result: Result) -> list[str]:
    if not result.warnings:
        return []
    rows = [f"- {_escape(warning)}" for warning in result.warnings[:WARNINGS]]
    if len(result.warnings) > WARNINGS:
        rows.append(f"- and {len(result.warnings) - WARNINGS} more warnings")
    return ["", "### Warnings", "", *rows]


def _fit(parts: list[list[str]]) -> str:
    """Leaves out whole sections, as half a table is no use."""
    text, left_out = "", False
    for part in parts:
        section = "".join(row + "\n" for row in part)
        if len(text) + len(section) > MOST_CHARACTERS:
            left_out = True
        else:
            text += section
    if left_out:
        text += "\nThis summary was too long, so a part is left out. The other reports have it.\n"
    return text


def most_weak(result: Result) -> list[MergedFile]:
    weak = [file for file in result.files if file.counts.weak]
    return sorted(weak, key=lambda file: (-file.counts.weak, file.path))


def _escape(text: str) -> str:
    """Security: paths and code come from a report. As character codes, they cannot become HTML,
    table cells, links or @mentions."""
    return re.sub(
        r"[^\w\s./,;'-]|_|(?<=www)\.", lambda found: f"&#{ord(found[0])};", plain(text), flags=re.I
    )
