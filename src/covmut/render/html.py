"""One self-contained HTML page to browse folder by folder, laid out like PHPUnit's coverage report.

Folders and files open with :target, so only sorting needs a script.
"""

import base64
import hashlib
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from html import escape

from covmut.merge import Counts, Line, MergedFile, Result
from covmut.model import FileStatus, LineState, Mutant, Status
from covmut.paths import Matches
from covmut.render import percent
from covmut.render.change import Change, describe
from covmut.render.markdown import most_weak

STATES = (LineState.VERIFIED, LineState.WEAK, LineState.UNJUDGED, LineState.UNCOVERED)

LOW, HIGH = 0.5, 0.9

CSS = """
:root{color-scheme:light dark;--bg:light-dark(#fff,#212529);--ink:light-dark(#212529,#dee2e6);--soft:light-dark(#5c636a,#a9b0b7);
--line:light-dark(#dee2e6,#495057);--link:light-dark(#0a58ca,#6ea8fe);--grey:light-dark(#e9ecef,#343a40);
--high:light-dark(#dff0d8,#2d4431);--medium:light-dark(#fcf8e3,#3e3408);--low:light-dark(#f2dede,#42221e);--none:light-dark(#f1f3f5,#2b3035);
--high-bar:light-dark(#28a745,#1f8135);--medium-bar:light-dark(#ffc107,#c19406);--low-bar:light-dark(#dc3545,#a62633);--none-bar:light-dark(#adb5bd,#6c757d)}
*{box-sizing:border-box}
body{margin:0;padding:10px 12px 30px;background:var(--bg);color:var(--ink);font:16px/1.5 "Helvetica Neue",Arial,sans-serif}
a{color:var(--link)}
nav{background:var(--grey);border-radius:6px;padding:12px 16px;margin:0 0 16px;overflow-wrap:anywhere}nav i{font-style:normal;color:var(--soft);padding:0 8px}
svg{width:13px;height:13px;fill:currentColor;vertical-align:-1px}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%}
.files td,.files th{border:1px solid var(--line);padding:3px 8px;white-space:nowrap}
.files td{text-align:right;font-size:14px;font-variant-numeric:tabular-nums}.files td:first-child{text-align:left;font-size:16px}
.files td:first-child svg{margin-right:5px}.files .big{width:117px}
.files button{font:inherit;color:inherit;background:none;border:0;padding:0;cursor:pointer}
.files [aria-sort=ascending] button::after{content:" \\2191"}.files [aria-sort=descending] button::after{content:" \\2193"}
.bar{display:flex;width:100px;height:16px;border-radius:6px;overflow:hidden;background:var(--grey)}
.high{background:var(--high)}.medium{background:var(--medium)}.low{background:var(--low)}
.bar .high{background:var(--high-bar)}.bar .medium{background:var(--medium-bar)}.bar .low{background:var(--low-bar)}.bar .none{background:var(--none-bar)}
.warn{margin:0 0 16px;padding:8px 16px;background:var(--medium)}.warn ul{margin:0;padding-left:18px}
footer{border-top:1px solid var(--line);margin-top:32px;padding-top:14px}footer span{display:inline-block;padding:0 10px;margin:0 4px 4px 0}
.view{display:none}.view:target,.view:has(:target){display:block}body:has(.view:target,.view :target) main{display:none}
.code{margin-top:14px;font:14px/1.6 ui-monospace,Menlo,Consolas,monospace}.code td{padding:0 6px;vertical-align:top}
.code td:first-child{text-align:right;width:1%;padding-left:12px;user-select:none}.code td:first-child a{text-decoration:none}
.code td:nth-child(2){width:1%;font-size:12px}.code pre{margin:0;font:inherit;white-space:pre-wrap;overflow-wrap:anywhere;tab-size:4}
.code tr{scroll-margin-top:40px}.code tr:target{outline:2px solid var(--link);outline-offset:-2px}
tr.v{background:var(--high)}tr.w{background:var(--medium)}tr.u{background:var(--low)}tr.n{background:var(--none)}
.v svg{color:var(--high-bar)}.w svg{color:light-dark(#b98900,#f0b90b)}.u svg{color:var(--low-bar)}.n svg{color:var(--soft)}
summary{list-style:none;cursor:pointer;display:flex;gap:16px;justify-content:space-between}summary::-webkit-details-marker{display:none}
summary b{font:12px/1.9 "Helvetica Neue",Arial,sans-serif;white-space:nowrap;color:var(--soft)}summary b::before{content:"\\25B8  "}[open]>summary b::before{content:"\\25BE  "}
.mutant{display:flex;gap:10px;align-items:baseline;margin:0 0 4px;padding:3px 10px;background:var(--bg);border-left:3px solid var(--medium-bar)}
.mutant.caught{border-color:var(--high-bar)}.mutant span,.mutant small{font:13px/1.5 "Helvetica Neue",Arial,sans-serif;white-space:nowrap}
.mutant small{font-size:12px;color:var(--soft);margin-left:auto}.mutant .text{white-space:normal}.mutant code{font:inherit;font-size:13px;white-space:pre-wrap;overflow-wrap:anywhere;min-width:0}
.mutant del{background:var(--low)}.mutant ins{background:var(--high);text-decoration:none;font-weight:600}.mutant del+ins{margin-left:3px}
.about{margin:14px 0 0;font-size:14px}.about button{font:inherit;color:var(--link);background:none;border:0;padding:0;cursor:pointer;text-decoration:underline}
@media(max-width:700px){.mutant{flex-wrap:wrap}.mutant code{flex-basis:100%}}
"""

ICONS = {
    "folder": '<path d="M1 3h5l1.5 2H15v9H1z"/>',
    "file": '<path fill-rule="evenodd" d="M3 1h7l4 4v10H3zM4.5 2.5v11h8V6L9.5 2.5z"/>',
    LineState.VERIFIED.value: '<path d="M6.3 13L1.5 8.2 3.1 6.6l3.2 3.2 6.6-6.6 1.6 1.6z"/>',
    LineState.WEAK.value: '<path fill-rule="evenodd" d="M8 1l7.5 14H.5zM7.2 6v4.5h1.6V6zM7.2 11.8v1.6h1.6v-1.6z"/>',
    LineState.UNJUDGED.value: '<circle cx="8" cy="8" r="2.5"/>',
    LineState.UNCOVERED.value: '<path d="M3.6 2L8 6.4 12.4 2 14 3.6 9.6 8l4.4 4.4-1.6 1.6L8 9.6 3.6 14 2 12.4 6.4 8 2 3.6z"/>',
}

COLOURS = {
    LineState.VERIFIED: "high", LineState.WEAK: "medium",
    LineState.UNJUDGED: "none", LineState.UNCOVERED: "low",
}

SCRIPT = """
for (const button of document.querySelectorAll('.files th button')) {
  button.addEventListener('click', () => {
    const head = button.closest('th');
    const body = head.closest('table').tBodies[0];
    const column = Number(head.dataset.column);
    const isNumber = column > 0;
    const next = head.getAttribute('aria-sort') || (isNumber ? 'ascending' : 'descending');
    const down = next === 'ascending';
    for (const other of head.parentNode.cells) other.removeAttribute('aria-sort');
    head.setAttribute('aria-sort', down ? 'descending' : 'ascending');
    const value = (row) => row.cells[column].dataset.v;
    const rows = [...body.rows].sort((one, other) => {
      const a = value(one), b = value(other);
      if (a === '' || b === '') return (a === '') - (b === '');
      const order = isNumber ? a - b : a < b ? -1 : a > b ? 1 : 0;
      return down ? -order : order;
    });
    body.append(...rows);
  });
}
for (const button of document.querySelectorAll('.about button')) {
  button.addEventListener('click', () => {
    const show = button.getAttribute('aria-expanded') !== 'true';
    button.setAttribute('aria-expanded', show);
    button.textContent = button.textContent.replace(/^\\w+/, show ? 'Hide' : 'Show');
    for (const one of button.closest('section').querySelectorAll('details')) one.open = show;
  });
}
"""


@dataclass
class Folder:
    name: str
    number: int = 0
    """0 is the folder the report starts in."""
    parents: list["Folder"] = field(default_factory=list)
    folders: dict[str, "Folder"] = field(default_factory=dict)
    files: list[MergedFile] = field(default_factory=list)
    counts: Counts = Counts()

    @property
    def link(self) -> str:
        return f"#d{self.number}" if self.number else "#"


def _folders(files: Iterable[MergedFile]) -> list[Folder]:
    """All folders, the starting one first. It is the deepest one that holds every file."""
    split = [(file.path.split("/"), file) for file in files]
    shared: list[str] = []
    for parts in zip(*(path[:-1] for path, _ in split)):
        if len(set(parts)) > 1:
            break
        shared.append(parts[0])
    top = Folder("/".join(shared) or "All files")
    found = [top]
    for path, file in split:
        folder = top
        folder.counts += file.counts
        for name in path[len(shared):-1]:
            if name not in folder.folders:
                child = Folder(name, len(found), [*folder.parents, folder])
                folder.folders[name] = child
                found.append(child)
            folder = folder.folders[name]
            folder.counts += file.counts
        folder.files.append(file)
    return found


def render(
    result: Result, matches: Matches, sources: Mapping[str, str], with_source: bool = True
) -> str:
    """`sources` has the source of each file by its path in the result."""
    numbered = {file.path: number for number, file in enumerate(result.files, start=1)}
    in_order = most_weak(result) + [file for file in result.files if not file.counts.weak]
    folders = _folders(result.files)
    home = {file.path: folder for folder in folders for file in folder.files}
    script_hash = base64.b64encode(hashlib.sha256(SCRIPT.encode()).digest()).decode()
    return "".join(
        [
            '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">',
            # Security: even if something from a report got through as HTML, it could not run.
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
            f"style-src 'unsafe-inline'; script-src 'sha256-{script_hash}'\">",
            '<meta name="viewport" content="width=device-width,initial-scale=1">',
            f"<title>Coverage and mutation results</title><style>{CSS}</style></head><body>",
            _icon_shapes(),
            "<main>",
            _crumbs([], folders[0].name, '<i>/</i>(<a href="#all">All files</a>)'),
            _warnings(result.warnings),
            _folder_table(folders[0], numbered),
            '</main><section class="view" id="all">',
            _crumbs([folders[0]], "All files"),
            _table(
                result.totals,
                [_file_row(f, numbered[f.path], f.path) for f in in_order], "Weak lines",
            ),
            "</section>",
            *(_folder_view(folder, numbered) for folder in folders[1:]),
            *(
                _file_view(
                    file, numbered[file.path], home[file.path], sources.get(file.path), with_source
                )
                for file in result.files
            ),
            _legend(),
            f"<script>{SCRIPT}</script></body></html>\n",
        ]
    )


def _icon_shapes() -> str:
    """Each drawing once; the rows point to it."""
    return '<svg hidden style="display:none">' + "".join(
        f'<symbol id="i-{name}" viewBox="0 0 16 16">{shape}</symbol>'
        for name, shape in ICONS.items()
    ) + "</svg>"


def _icon(name: str, label: str = "") -> str:
    meaning = f'role="img" aria-label="{label}"' if label else 'aria-hidden="true"'
    return f'<svg class="i-{name}" {meaning}><use href="#i-{name}"/></svg>'


def _state_bar(counts: Counts) -> str:
    states = [(state, getattr(counts, state.value)) for state in STATES]
    states = [(state, number) for state, number in states if number]
    label = ", ".join(f"{number} {state.value}" for state, number in states) or "no lines"
    parts = "".join(
        f'<i class="{COLOURS[state]}" style="flex:{number}"></i>' for state, number in states
    )
    return f'<div class="bar" role="img" aria-label="{label}" title="{label}">{parts}</div>'


def _legend() -> str:
    levels = (("low", "Low", f"0% to {LOW:.0%}"), ("medium", "Medium", f"{LOW:.0%} to {HIGH:.0%}"),
              ("high", "High", f"{HIGH:.0%} to 100%"))
    return "<footer>" + "".join(
        f'<span class="{css}"><b>{name}</b>: {span}</span>' for css, name, span in levels
    ) + "<br>" + "".join(
        f'<span class="{state.value[0] if state is not LineState.UNJUDGED else "n"}">'
        f"{_icon(state.value)} {state.value.capitalize()}</span>"
        for state in STATES
    ) + "</footer>"


def _warnings(warnings: list[str]) -> str:
    if not warnings:
        return ""
    items = "".join(f"<li>{escape(warning)}</li>" for warning in warnings)
    return f'<div class="warn"><ul>{items}</ul></div>'


def _crumbs(parents: list[Folder], name: str, extra: str = "") -> str:
    links = "".join(f'<a href="{f.link}">{escape(f.name)}</a><i>/</i>' for f in parents)
    return f'<nav aria-label="Folders">{links}{escape(name)}{extra}</nav>'


def _folder_view(folder: Folder, numbered: dict[str, int]) -> str:
    return (
        f'<section class="view" id="d{folder.number}">{_crumbs(folder.parents, folder.name)}'
        f"{_folder_table(folder, numbered)}</section>\n"
    )


def _folder_table(folder: Folder, numbered: dict[str, int]) -> str:
    rows = [
        _row(name, child.counts, "folder", child.link)
        for name, child in sorted(folder.folders.items())
    ]
    rows += [_file_row(f, numbered[f.path], f.path.rsplit("/", 1)[-1]) for f in folder.files]
    return _table(folder.counts, rows)


def _table(total: Counts, rows: list[str], sorted_by: str = "") -> str:
    # Name, cells it spans, and which of the row's cells it sorts by.
    groups = (("Name", 1, 0), ("Lines", 3, 2), ("Mutations", 3, 5),
              ("Mutations in covered code", 3, 8), ("Weak lines", 2, 11))
    heads = "".join(
        f'<th scope="col" colspan="{span}" data-column="{column}"'
        f'{" aria-sort=descending" if name == sorted_by else ""}>'
        + (f'<button type="button">{name}</button>' if rows else name if column else "")
        + "</th>"
        for name, span, column in groups
    )
    return (
        f'<div class="scroll"><table class="files"><thead><tr>{heads}</tr>'
        f"{_row('Total', total)}</thead><tbody>{''.join(rows)}</tbody></table></div>"
    )


def _file_row(file: MergedFile, number: int, name: str) -> str:
    return _row(name, file.counts, "file", f"#f{number}", file.status)


def _row(
    name: str, counts: Counts, icon: str = "", link: str = "",
    status: FileStatus = FileStatus.MATCHED,
) -> str:
    name = escape(name)
    ratios = (
        (counts.line_coverage, counts.covered_lines, counts.coverable_lines),
        (counts.mutation_score, counts.detected, counts.detected + counts.undetected),
        (counts.covered_mutation_score, counts.detected, counts.detected + counts.survived),
    )
    # Without mutants or coverage, "n/a" alone does not say which report lacks the file.
    hint = "" if status is FileStatus.MATCHED else f' title="{status.value}"'
    return (
        f'<tr><td class="{_level(counts.line_coverage)}" data-v="{name}"{hint}>'
        + (f'{_icon(icon)}<a href="{link}">{name}</a></td>' if link else f"{name}</td>")
        + "".join(_ratio_cells(*ratio) for ratio in ratios)
        + f'<td class="big">{_state_bar(counts)}</td>'
        f'<td data-v="{counts.weak}">{counts.weak}</td></tr>'
    )


def _ratio_cells(ratio: float | None, part: int, whole: int) -> str:
    level = _level(ratio)
    bar = (
        "" if ratio is None
        else f'<div class="bar"><i class="{level}" style="width:{ratio * 100:.2f}%"></i></div>'
    )
    return (
        f'<td class="{level} big">{bar}</td>'
        f'<td class="{level}" data-v="{"" if ratio is None else ratio}">{percent(ratio)}</td>'
        f'<td class="{level}">{part} / {whole}</td>'
    )


def _level(ratio: float | None) -> str:
    if ratio is None:
        return ""
    return "low" if ratio <= LOW else "medium" if ratio < HIGH else "high"


def _file_view(
    file: MergedFile, number: int, folder: Folder, source: str | None, with_source: bool
) -> str:
    judged: dict[int, list[Mutant]] = {}
    for mutant in file.mutants:
        if mutant.status is Status.SURVIVED or mutant.status.is_detected:
            judged.setdefault(mutant.start_line, []).append(mutant)
    states = {line.number: line for line in file.lines}
    text = source.split("\n") if with_source and source is not None else []
    if text and not text[-1]:
        text.pop()
    shown = sorted(set(range(1, len(text) + 1)) | states.keys() | judged.keys())
    missing = (
        "" if text
        else "<p>The source is left out of this report.</p>" if not with_source
        else "<p>The source was not found, so only the lines from the reports are listed.</p>"
    )
    return (
        f'<section class="view" id="f{number}">'
        f"{_crumbs([*folder.parents, folder], file.path.rsplit('/', 1)[-1])}"
        f"{_table(file.counts, [])}{_about(file.counts)}"
        + missing
        + '<div class="scroll"><table class="code"><tbody>'
        + "".join(
            _line_row(number, line, states.get(line), text, judged.get(line, []), with_source)
            for line in shown
        )
        + "</tbody></table></div></section>\n"
    )


def _about(counts: Counts) -> str:
    if not counts.survived + counts.detected:
        return ""
    missed = f"Tests missed {counts.survived} change{'' if counts.survived == 1 else 's'}."
    caught = (
        f' <button type="button" aria-expanded="false">Show the {counts.detected} they caught'
        "</button>" if counts.detected else ""
    )
    return f'<p class="about">{missed}{caught}</p>'


def _line_row(
    file: int, number: int, line: Line | None, text: list[str], judged: list[Mutant],
    with_source: bool,
) -> str:
    css = {LineState.VERIFIED: "v", LineState.WEAK: "w", LineState.UNCOVERED: "u",
           LineState.UNJUDGED: "n"}
    state = line.state.value.capitalize() if line else ""
    row = f' class="{css[line.state]}" title="{state}, run {line.hits}×"' if line else ""
    code = f"<pre>{escape(text[number - 1]) if number <= len(text) else ''}</pre>"
    missed = [mutant for mutant in judged if not mutant.status.is_detected]
    caught = [mutant for mutant in judged if mutant.status.is_detected]
    if caught:
        code = (
            f"<details><summary>{code}<b>{len(caught)} caught</b></summary>"
            + "".join(_mutant(mutant, text, with_source) for mutant in caught)
            + "</details>"
        )
    code += "".join(_mutant(mutant, text, with_source) for mutant in missed)
    return (
        f'<tr{row} id="f{file}-{number}"><td><a href="#f{file}-{number}">{number}</a></td>'
        f"<td>{_icon(line.state.value, state) if line else ''}</td><td>{code}</td></tr>"
    )


def _mutant(mutant: Mutant, text: list[str], with_source: bool) -> str:
    # A replacement is code, and a description can quote it.
    hint = f' title="{escape(mutant.description)}"' if with_source and mutant.description else ""
    change = describe(mutant, text) if with_source else None
    result = {Status.SURVIVED: "Still passes", Status.TIMEOUT: "Times out"}.get(
        mutant.status, "Fails"
    )
    css = "mutant caught" if mutant.status.is_detected else "mutant"
    about = mutant.description if with_source and mutant.description else ""
    return (
        f'<div class="{css}">{_change(result, change, about)}'
        f"<small{hint}>{escape(mutant.mutator)}</small></div>"
    )


def _change(result: str, change: Change | None, about: str) -> str:
    if change is None:
        first = re.split(r"(?<=[.;:])\s(?=[A-Z])", " ".join(about.split("```")[0].split()), maxsplit=1)[0].rstrip(".;:")
        first = f": {escape(first)}" if first else ""
        return f'<span class="text">{result} with this change{first}</span>'
    if change.unknown_part:
        return f"<span>{result} without {change.unknown_part} (the report does not say which)</span>"
    tags = {"same": "{}", "del": "<del>{}</del>", "ins": "<ins>{}</ins>"}
    if change.is_removal:
        tags["del"] = "{}"
    code = "".join(tags[kind].format(escape(part)) for kind, part in change.parts)
    return f"<span>{result} {'without' if change.is_removal else 'with'}</span><code>{code}</code>"
