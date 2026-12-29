"""One self-contained HTML page to browse folder by folder, laid out like PHPUnit's coverage report.

Folders and files open with :target, so reading and browsing work without the script. It adds
sorting, filtering and stepping from one missed change to the next.
"""

import base64
import hashlib
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from html import escape

from mutov.findings import Finding
from mutov.merge import Counts, Line, MergedFile, Result
from mutov.model import FileStatus, LineState, Mutant, Status
from mutov.parsers.mutmut import MUTATOR as MUTMUT
from mutov.paths import Matches, is_too_long
from mutov.render import percent
from mutov.render.brand import ICON_LINK, WORDMARK
from mutov.render.change import Change, describe, in_words
from mutov.render.listed import listed
from mutov.render.verdict import verdict

STATES = (LineState.VERIFIED, LineState.WEAK, LineState.UNJUDGED, LineState.UNCOVERED)

LOW, HIGH = 0.5, 0.9

CONTEXT = 3
"""Unchanged lines shown around a changed one."""

UNKNOWN = "with a change that the report does not describe"
NOT_SHOWN = "with a change that is not shown here"

Missed = tuple[str, int, list[Mutant]]
"""Path, line, and the changes that the tests missed there."""

DIRECTION = re.compile("[\u202a-\u202e\u2066-\u2069]")

CSS = """
:root{color-scheme:light dark;--bg:light-dark(#fff,#212529);--ink:light-dark(#212529,#dee2e6);--soft:light-dark(#565d64,#adb5bd);
--line:light-dark(#dee2e6,#495057);--link:light-dark(#0a58ca,#8bb9fe);--grey:light-dark(#e9ecef,#343a40);
--high:light-dark(#dff0d8,#2d4431);--medium:light-dark(#fcf8e3,#3e3408);--low:light-dark(#f2dede,#42221e);--none:light-dark(#dfe8f4,#29384c);
--high-bar:light-dark(#28a745,#2f9e48);--medium-bar:light-dark(#ffc107,#c19406);--low-bar:light-dark(#dc3545,#d9505c);--none-bar:light-dark(#6f8fbb,#6484b0);
--high-icon:light-dark(#1b7a32,#6fcf86);--medium-icon:light-dark(#8a6500,#f0b90b);--low-icon:light-dark(#b52a37,#f1929a);--none-icon:light-dark(#355a8c,#a3c1ea);--brand:light-dark(#2340b0,#a3b4ff)}
*{box-sizing:border-box}[hidden]{display:none!important}
body{margin:0;padding:10px 12px 30px;background:var(--bg);color:var(--ink);font:16px/1.5 "Helvetica Neue",Arial,sans-serif}
a,.plain{color:var(--link);text-underline-offset:3px}:focus-visible{outline:2px solid var(--link);outline-offset:2px}
.plain{font:inherit;background:none;border:0;padding:0;cursor:pointer;text-decoration:underline}
nav{display:flex;flex-wrap:wrap;gap:0 24px;background:var(--grey);border-radius:6px;padding:12px 16px;margin:0 0 16px}
nav div{flex:1 1 auto;min-width:0;overflow-wrap:anywhere}nav i{font-style:normal;color:var(--soft);padding:0 8px}
nav h1{display:inline;font:inherit;margin:0}nav span a{margin-left:16px}nav span a:first-child{margin-left:0}nav [aria-current]{color:inherit;text-decoration:none}
svg{width:13px;height:13px;fill:currentColor;vertical-align:-1px}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%}
.files td,.files th,.found td,.found th{border:1px solid var(--line);padding:3px 8px}.files td,.files th{white-space:nowrap}
.files td{text-align:right;font-size:14px;font-variant-numeric:tabular-nums}.files td:first-child{text-align:left;font-size:16px}
.files td:first-child svg{margin-right:5px}.files .big{width:1%}
th button{font:inherit;color:inherit;background:none;border:0;padding:0;cursor:pointer}
[aria-sort=ascending] button::after{content:" \\2191";content:" \\2191" / ""}[aria-sort=descending] button::after{content:" \\2193";content:" \\2193" / ""}
svg.bar{display:block;width:100px;height:16px;border-radius:6px;background:var(--grey)}
.high{background:var(--high)}.medium{background:var(--medium)}.low{background:var(--low)}
rect.high{fill:var(--high-bar)}rect.medium{fill:var(--medium-bar)}rect.low{fill:var(--low-bar)}rect.none{fill:var(--none-bar)}
.warn{margin:0 0 16px;padding:8px 16px;background:var(--medium)}.warn ul{margin:0;padding-left:18px}
.mark{width:auto;height:15px;margin:6px 0;color:var(--brand)}
footer{display:flex;flex-wrap:wrap;gap:8px 24px;justify-content:space-between;border-top:1px solid var(--line);margin-top:32px;padding-top:14px}footer span{display:inline-block;padding:0 10px;margin:0 4px 4px 0}
.view{display:none}.view:target,.view:has(:target){display:block}body:has(.view:target,.view :target) .start{display:none}
h2{font-size:18px;margin:24px 0 4px}.note{margin:0 0 14px;font-size:14px}.note input{font:inherit;color:inherit;background:var(--bg);border:1px solid var(--soft);border-radius:4px;padding:3px 8px;margin:0 8px 0 4px;width:16em;max-width:100%}
.tools{display:flex;flex-wrap:wrap;gap:2px 16px;align-items:center;position:sticky;top:0;z-index:1;margin:8px 0;padding:6px 0;font-size:14px;background:var(--bg)}
.tools output{margin-left:auto;color:var(--soft)}
.tools .step{font:inherit;color:inherit;background:var(--grey);border:1px solid var(--soft);border-radius:4px;padding:2px 10px;cursor:pointer}.tools .step+.step{margin-left:-8px}
.code{font:14px/1.6 ui-monospace,Menlo,Consolas,monospace}.code td{padding:0 6px;vertical-align:top}
.code td:first-child{text-align:right;width:1%;padding-left:12px;white-space:nowrap;user-select:none;color:var(--soft)}.code td:first-child a{text-decoration:none}
.code td:nth-child(2){width:1%;font-size:12px}pre{margin:0;font:14px/1.6 ui-monospace,Menlo,Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere;tab-size:4}
.code tr{scroll-margin-top:30vh}.code tr:target{outline:2px solid var(--link);outline-offset:-2px}
.code .c td:first-child{box-shadow:inset 3px 0 var(--link)}.code .c td:first-child::before{content:"+ ";content:"+ " / "changed ";color:var(--link)}
.code .far{display:none}.code .far:target,.view:has(.whole:checked) .far{display:table-row}.view:has(.whole:checked) .gap{display:none}
.gap td{color:var(--soft);font-size:12px}.code .gap td:first-child{text-align:left;user-select:auto}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
tr.v{background:var(--high)}tr.w{background:var(--medium)}tr.u{background:var(--low)}tr.n{background:var(--none)}
.v svg{color:var(--high-icon)}.w svg{color:var(--medium-icon)}.u svg{color:var(--low-icon)}.n svg{color:var(--none-icon)}
.found td{vertical-align:top}.found td:first-child{width:28%;overflow-wrap:anywhere}.found .mutant{background:none}
summary{list-style:none;cursor:pointer;min-height:24px;display:flex;gap:16px;justify-content:space-between}summary::-webkit-details-marker{display:none}
summary b{font:12px/1.9 "Helvetica Neue",Arial,sans-serif;white-space:nowrap;color:var(--soft)}summary b::before{content:"\\25B8  ";content:"\\25B8  " / ""}[open]>summary b::before{content:"\\25BE  ";content:"\\25BE  " / ""}
.mutant{display:flex;gap:10px;align-items:baseline;margin:0 0 4px;padding:3px 10px;background:var(--bg);border-left:3px solid var(--medium-bar)}
.mutant.caught{border-color:var(--high-bar)}.mutant.unrun{border-color:var(--none-bar)}.mutant span,.mutant small{font:13px/1.5 "Helvetica Neue",Arial,sans-serif;white-space:nowrap}
.mutant small{font-size:12px;color:var(--soft);margin-left:auto}.mutant .text{white-space:normal}.mutant code{font:13px/1.6 ui-monospace,Menlo,Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere;min-width:0}
.mutant del{background:var(--low)}.mutant ins{background:var(--high);text-decoration:none;font-weight:600}.mutant del+ins{margin-left:3px}
@media(max-width:1450px){svg.bar{width:48px}.files td,.files th{padding:3px 5px}}
@media(max-width:1000px){.files .big{padding:0;border-width:1px 0;font-size:0}.files .big *{display:none}.files th{white-space:normal}}
@media(max-width:700px){.mutant{flex-wrap:wrap;gap:0 10px}.mutant code{flex-basis:100%}.files .of{padding:0;border-width:1px 0;font-size:0}
.files td,.files th{padding:3px;font-size:13px}.files th{font-size:11px}.files td:first-child svg{display:none}.files td:first-child{white-space:normal;overflow-wrap:anywhere;font-size:14px}
.found,.found tbody,.found tr,.found td{display:block}.found thead{display:none}.found td:first-child{width:auto;border-bottom:0}.found td+td{border-top:0;margin-bottom:8px}}
@media print{.tools .step,.tools label,.tools button,.tools output,.note label,.note output{display:none}.tools{position:static}.scroll{overflow:visible}*{print-color-adjust:exact}tr{break-inside:avoid}}
@media(forced-colors:active){.mutant ins{text-decoration:underline}}
"""

ICONS = {
    "folder": '<path d="M1 3h5l1.5 2H15v9H1z"/>',
    "file": '<path fill-rule="evenodd" d="M3 1h7l4 4v10H3zM4.5 2.5v11h8V6L9.5 2.5z"/>',
    LineState.VERIFIED.value: '<path d="M6.3 13L1.5 8.2 3.1 6.6l3.2 3.2 6.6-6.6 1.6 1.6z"/>',
    LineState.WEAK.value: '<path fill-rule="evenodd" d="M8 1l7.5 14H.5zM7.2 6v4.5h1.6V6zM7.2 11.8v1.6h1.6v-1.6z"/>',
    LineState.UNJUDGED.value: '<path d="M4 5.6C4 3.3 5.7 2 8 2s4 1.3 4 3.4c0 1.500-.9 2.300-1.900 3-.8.6-1.100.9-1.100 1.900H7c0-1.800.7-2.500 1.700-3.200.7-.5 1.200-.9 1.200-1.700 0-.9-.7-1.500-1.900-1.500S6.100 4.600 6.100 5.600zM6.900 11.700h2.200v2.300H6.900z"/>',
    LineState.UNCOVERED.value: '<path d="M3.6 2L8 6.4 12.4 2 14 3.6 9.6 8l4.4 4.4-1.6 1.6L8 9.6 3.6 14 2 12.4 6.4 8 2 3.6z"/>',
}

COLOURS = {
    LineState.VERIFIED: "high", LineState.WEAK: "medium",
    LineState.UNJUDGED: "none", LineState.UNCOVERED: "low",
}

SCRIPT = """
'use strict';
const all = (selector, inside = document) => [...inside.querySelectorAll(selector)];
for (const one of all('[data-script]')) one.hidden = false;

for (const head of all('th[data-column]')) {
  const button = document.createElement('button');
  button.type = 'button';
  button.append(...head.childNodes);
  head.append(button);
  button.addEventListener('click', () => {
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

for (const button of all('button.caught')) {
  button.addEventListener('click', () => {
    const show = button.getAttribute('aria-expanded') !== 'true';
    button.setAttribute('aria-expanded', show);
    button.textContent = button.textContent.replace(/^\\w+/, show ? 'Hide' : 'Show');
    for (const one of all('details', button.closest('section'))) one.open = show;
  });
}

for (const field of all('input[type=search]')) {
  const section = field.closest('section');
  const rows = [...section.querySelectorAll('tbody tr')];
  field.addEventListener('input', () => {
    const wanted = field.value.trim().toLowerCase();
    let shown = 0;
    for (const row of rows) {
      row.hidden = !row.cells[0].dataset.v.toLowerCase().includes(wanted);
      shown += !row.hidden;
    }
    section.querySelector('output').textContent = wanted ? `${shown} of ${rows.length} shown` : '';
  });
}

const missed = all('tr[data-missed]');
const target = () => document.getElementById(location.hash.slice(1));
const section = (element) => element && element.closest('section.view');

function step(forward) {
  const here = target();
  if (here && here.id === 'missed') return stepInList(here, forward);
  const side = forward ? Node.DOCUMENT_POSITION_FOLLOWING : Node.DOCUMENT_POSITION_PRECEDING;
  const beyond = missed.filter((row) => !here || (here.compareDocumentPosition(row) & side));
  const next = forward ? beyond[0] : beyond.at(-1);
  if (!next) return say(section(here), forward ? 'No more missed changes' : 'This is the first one');
  // Steps inside a file do not fill the browser's history.
  if (section(next) === section(here)) location.replace('#' + next.id);
  else location.hash = next.id;
  next.querySelector('a').focus({preventScroll: true});
}

function stepInList(list, forward) {
  const links = all('tbody tr:not([hidden]) a', list);
  const at = links.indexOf(document.activeElement);
  const next = links[at < 0 ? (forward ? 0 : -1) : at + (forward ? 1 : -1)];
  if (next) next.focus();
}

function say(inside, text) {
  const output = inside && inside.querySelector('.tools output');
  if (output) output.textContent = text;
}

for (const button of all('.step')) {
  button.addEventListener('click', () => step(button.dataset.step === 'next'));
}
// Some browsers refuse storage to a page opened from a file.
const stored = (use) => { try { return use(localStorage); } catch { return null; } };
let keysOn = stored((storage) => storage.getItem('mutov-keys')) !== 'off';
const switches = all('input.keys');
for (const one of switches) {
  one.checked = keysOn;
  one.addEventListener('change', () => {
    keysOn = one.checked;
    for (const other of switches) other.checked = keysOn;
    stored((storage) => storage.setItem('mutov-keys', keysOn ? 'on' : 'off'));
  });
}
document.addEventListener('keydown', (event) => {
  if (!keysOn || event.ctrlKey || event.metaKey || event.altKey) return;
  if (event.target.closest('input[type=search]')) return;
  if (event.key === 'n' || event.key === 'p') step(event.key === 'n');
});

const title = document.title;
function arrived() {
  const here = target(), inside = section(here);
  const name = inside && inside.querySelector('h1').textContent;
  document.title = name ? `${name} - ${title}` : title;
  const rows = missed.filter((row) => section(row) === inside);
  const at = rows.indexOf(here);
  say(inside, at < 0 ? '' : `Line ${at + 1} of ${rows.length} with missed changes`);
}
addEventListener('hashchange', arrived);
arrived();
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

    def inside(self, path: str) -> str:
        """The path without this folder, for the starting folder, whose name is a path."""
        return path.removeprefix(f"{self.name}/")

    @property
    def link(self) -> str:
        return f"#d{self.number}" if self.number else "#"


def _folders(files: Iterable[MergedFile]) -> list[Folder]:
    """All folders, the starting one first. It is the deepest one that holds every file."""
    split = [
        # Such a path cannot exist, and each of its many folders would get a page.
        ([file.path] if is_too_long(file.path) else file.path.split("/"), file) for file in files
    ]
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
    in_order = sorted(result.files, key=lambda file: (-file.counts.weak, file.path))
    folders = _folders(result.files)
    home = {file.path: folder for folder in folders for file in folder.files}
    scope = _scope(result)
    return "".join(
        [
            '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">',
            # Security: even if something from a report got through as HTML, it could not run.
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; '
            f"style-src {_hash(CSS)}; script-src {_hash(SCRIPT)}; "
            "base-uri 'none'; form-action 'none'\">",
            '<meta name="viewport" content="width=device-width,initial-scale=1">',
            f'<link rel="icon" href="{ICON_LINK}">'
            f"<title>Coverage and mutation results</title><style>{CSS}</style></head><body>",
            _icon_shapes(),
            '<main><div class="start">',
            _crumbs([], folders[0].name, "/"),
            scope,
            _unmeasured(result),
            _warnings(result.warnings),
            _folder_table(folders[0], numbered),
            '</div><section class="view" id="all">',
            _crumbs([folders[0]], "All files"),
            scope,
            _filter() if len(in_order) > 1 else "",
            _table(
                result.totals,
                [_file_row(f, numbered[f.path], folders[0].inside(f.path)) for f in in_order],
                "Weak lines",
            ),
            "</section>",
            _missed_view(result, folders[0], numbered, sources, with_source, scope),
            *(_folder_view(folder, numbered, scope) for folder in folders[1:]),
            *(
                _file_view(
                    file, numbered[file.path], home[file.path], sources.get(file.path), with_source,
                    scope, None if result.changed is None else result.changed.get(file.path, set()),
                )
                for file in result.files
            ),
            "</main>",
            _legend(),
            f"<script>{SCRIPT}</script></body></html>\n",
        ]
    )


def _scope(result: Result) -> str:
    """What the numbers on a page leave out."""
    ignored = result.totals.ignored_mutants
    return _base(result, f"{_count(ignored, 'missed change')} left out by --ignore." if ignored else "")


def _base(result: Result, more: str = "") -> str:
    base = f"Only lines changed since <b>{_code(result.base)}</b>." if result.base else ""
    text = " ".join(part for part in (base, more) if part)
    return f'<p class="note">{text}</p>' if text else ""


def _unmeasured(result: Result) -> str:
    number = result.totals.unmeasured_survivors
    if not number:
        return ""
    return (
        f'<p class="note"><a href="#no-data">{_count(number, "missed change")}</a> '
        "on lines without coverage data.</p>"
    )


def _hash(text: str) -> str:
    return f"'sha256-{base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()}'"


def _icon_shapes() -> str:
    """Each drawing once; the rows point to it."""
    return '<svg hidden>' + "".join(
        f'<symbol id="i-{name}" viewBox="0 0 16 16">{shape}</symbol>'
        for name, shape in ICONS.items()
    ) + "</svg>"


def _icon(name: str, label: str = "") -> str:
    meaning = f'role="img" aria-label="{label}"' if label else 'aria-hidden="true"'
    return f'<svg {meaning}><use href="#i-{name}"/></svg>'


def _state_bar(counts: Counts) -> str:
    states = [(state, getattr(counts, state.value)) for state in STATES]
    states = [(state, number) for state, number in states if number]
    label = ", ".join(f"{number} {state.value}" for state, number in states) or "no lines"
    whole = sum(number for _, number in states)
    return _bar([(COLOURS[state], number / whole) for state, number in states], label)


def _bar(parts: list[tuple[str, float]], label: str = "") -> str:
    """Drawn as SVG, as the security policy allows no style attributes."""
    shapes, start = [], 0.0
    for css, share in parts:
        shapes.append(f'<rect class="{css}" x="{start:.4g}" width="{share * 100:.4g}" height="16"/>')
        start += share * 100
    meaning = f'role="img" aria-label="{label}"' if label else 'aria-hidden="true"'
    hover = f"<title>{label}</title>" if label else ""
    return f'<svg class="bar" viewBox="0 0 100 16" preserveAspectRatio="none" {meaning}>{hover}{"".join(shapes)}</svg>'


def _legend() -> str:
    levels = (("low", "Low", f"0% to {LOW:.0%}"), ("medium", "Medium", f"{LOW:.0%} to {HIGH:.0%}"),
              ("high", "High", f"{HIGH:.0%} to 100%"))
    return "<footer><div>" + "".join(
        f'<span class="{css}"><b>{name}</b>: {span}</span>' for css, name, span in levels
    ) + "<br>" + "".join(
        f'<span class="{state.value[0] if state is not LineState.UNJUDGED else "n"}">'
        f"{_icon(state.value)} {state.value.capitalize()}</span>"
        for state in STATES
    ) + f"</div>{WORDMARK}</footer>"


def _warnings(warnings: list[str]) -> str:
    if not warnings:
        return ""
    items = "".join(f"<li>{_code(warning)}</li>" for warning in warnings)
    return f'<div class="warn"><ul>{items}</ul></div>'


def _crumbs(parents: list[Folder], name: str, view: str = "") -> str:
    links = "".join(f'<a href="{f.link}">{_code(f.name)}</a><i>/</i>' for f in parents)
    lists = "".join(
        f'<a href="{link}"{" aria-current=page" if name == title and not view else ""}>{title}</a>'
        for link, title in (("#all", "All files"), ("#missed", "Missed changes"))
    )
    return (
        f'<nav aria-label="Folders"><div>{links}<h1>{_code(name)}</h1></div>'
        f"<span>{lists}</span></nav>"
    )


def _filter() -> str:
    return (
        '<p class="note" data-script hidden><label>Filter files '
        '<input type="search" autocomplete="off" spellcheck="false"></label>'
        '<output></output></p>'
    )


def _missed_view(
    result: Result, top: Folder, numbered: dict[str, int], sources: Mapping[str, str],
    with_source: bool, scope: str,
) -> str:
    """The changes missed on lines that tests run, then lines with changes that no test reaches, and
    then those on lines without coverage data. The order is that of mutov.render.listed."""
    weak: list[Missed] = []
    unmeasured: list[Missed] = []
    not_run = 0
    for file in result.files:
        hits = {line.number: line.hits for line in file.lines}
        on_line: dict[int, list[Mutant]] = {}
        for mutant in file.mutants:
            if mutant.status is Status.SURVIVED and mutant.start_line:
                on_line.setdefault(mutant.start_line, []).append(mutant)
        for line, mutants in on_line.items():
            if line not in hits:
                unmeasured.append((file.path, line, mutants))
            elif hits[line]:
                weak.append((file.path, line, mutants))
            else:
                not_run += len(mutants)

    survived = {(path, line) for path, line, _ in weak}
    unreached = [one for one in listed(result, []) if (one.path, one.line) not in survived]

    def table(found: list[Missed], unreached: Sequence[Finding] = ()) -> str:
        found.sort(key=lambda one: (-len(one[2]), one[0], one[1]))
        paths = {path for path, _, _ in found} | {one.path for one in unreached}
        texts = {path: _text(sources.get(path), with_source) for path in paths}
        return (
            '<table class="found"><thead><tr><th scope="col">Line</th>'
            '<th scope="col">Change</th></tr></thead><tbody>'
            + "".join(
                _missed_row(
                    path, top.inside(path), numbered[path], line, texts[path],
                    "".join(_mutant(mutant, texts[path], with_source) for mutant in mutants),
                )
                for path, line, mutants in found
            )
            + "".join(
                _missed_row(
                    one.path, top.inside(one.path), numbered[one.path], one.line, texts[one.path],
                    f'<div class="mutant unrun"><span class="text">{_code(one.sentence)}</span>'
                    f"{_label(one.mutator)}</div>",
                )
                for one in unreached
            )
            + "</tbody></table>"
        )

    notes = [f"{_tally(weak)} that they run. Lines with most missed changes first."] if weak else []
    if unreached:
        where = f"{len(unreached)} more" if weak else str(len(unreached))
        notes.append(
            f"No test reaches the changes on {where} {'line' if len(unreached) == 1 else 'lines'} "
            "that tests run."
        )
    has_weak = bool(notes)
    note = " ".join(notes) or _code(verdict(result))
    if not_run:
        note += f" Not listed: {_count(not_run, 'missed change')} on lines that no test runs."
    return (
        f'<section class="view" id="missed">{_crumbs([top], "Missed changes")}'
        f'{scope if has_weak else _base(result)}<p class="note">{note}</p>'
        + (_filter() if has_weak or unmeasured else "")
        + (table(weak, unreached) if has_weak else "")
        + (
            f'<h2 id="no-data">No coverage data for these lines</h2><p class="note">'
            f"{_tally(unmeasured)}.</p>{table(unmeasured)}"
            if unmeasured else ""
        )
        + "</section>\n"
    )


def _tally(found: list[Missed]) -> str:
    changes = sum(len(mutants) for _, _, mutants in found)
    return f"Tests missed {_count(changes, 'change')} on {_count(len(found), 'line')}"


def _missed_row(
    path: str, name: str, file: int, line: int, text: list[str], changes: str
) -> str:
    code = f"<pre>{_code(text[line - 1].strip())}</pre>" if line <= len(text) else ""
    shown = _code(name).replace("/", "/<wbr>")
    return (
        f'<tr><td data-v="{_code(path)}"><a href="#f{file}-{line}">{shown}:{line}</a></td>'
        f"<td>{code}{changes}</td></tr>"
    )


def _survived(file: MergedFile) -> int:
    """Not counts.survived, which has the ignored ones too."""
    return sum(1 for mutant in file.mutants if mutant.status is Status.SURVIVED)


def _count(number: int, thing: str) -> str:
    return f"{number} {thing}{'' if number == 1 else 's'}"


def _folder_view(folder: Folder, numbered: dict[str, int], scope: str) -> str:
    return (
        f'<section class="view" id="d{folder.number}">{_crumbs(folder.parents, folder.name)}'
        f"{scope}{_folder_table(folder, numbered)}</section>\n"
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
              ("Mutations in covered code", 3, 8), ("Weak lines", 2, 11),
              ("Unjudged", 1, 12))
    # A table with only a total has no names to head, and an empty header would be read out.
    heads = "" if rows else "<td></td>"
    heads += "".join(
        f'<th scope="col" colspan="{span}"'
        + (f' data-column="{column}"' if rows else "")
        + f'{" aria-sort=descending" if name == sorted_by else ""}>'
        + f"{name}</th>"
        for name, span, column in (groups if rows else groups[1:])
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
    name = _code(name)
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
        f'<td data-v="{counts.weak}">{counts.weak}</td>'
        f'<td data-v="{counts.unjudged}">{counts.unjudged}</td></tr>'
    )


def _ratio_cells(ratio: float | None, part: int, whole: int) -> str:
    level = _level(ratio)
    bar = "" if ratio is None else _bar([(level, ratio)])
    return (
        f'<td class="{level} big">{bar}</td>'
        f'<td class="{level}" data-v="{"" if ratio is None else ratio}">{percent(ratio)}</td>'
        f'<td class="{level} of">{part} / {whole}</td>'
    )


def _level(ratio: float | None) -> str:
    if ratio is None:
        return ""
    return "low" if ratio <= LOW else "medium" if ratio < HIGH else "high"


def _text(source: str | None, with_source: bool) -> list[str]:
    text = source.split("\n") if with_source and source is not None else []
    if text and not text[-1]:
        text.pop()
    return text


def _file_view(
    file: MergedFile, number: int, folder: Folder, source: str | None, with_source: bool,
    scope: str, changed: set[int] | None,
) -> str:
    states = {line.number: line for line in file.lines}
    shown_mutants: dict[int, list[Mutant]] = {}
    for mutant in file.mutants:
        line = states.get(mutant.start_line)
        # NoCoverage on a line with hits makes it weak, so the line has to say why.
        unrun = mutant.status is Status.NO_COVERAGE and line is not None and line.hits > 0
        if mutant.status is Status.SURVIVED or mutant.status.is_detected or unrun:
            shown_mutants.setdefault(mutant.start_line, []).append(mutant)
    text = _text(source, with_source)
    shown = sorted(set(range(1, len(text) + 1)) | states.keys() | shown_mutants.keys())
    missing = (
        "" if text
        else '<p class="note">The source is left out of this report.</p>' if not with_source
        else '<p class="note">The source was not found, so only the lines from the reports are '
        "listed.</p>"
    )
    name = file.path.rsplit("/", 1)[-1]
    return (
        f'<section class="view" id="f{number}">{_crumbs([*folder.parents, folder], name)}'
        f"{scope}{_table(file.counts, [])}{_tools(file, bool(changed and text))}{missing}"
        f'<table class="code" aria-label="{_code(name)}"><thead class="sr"><tr><th>Line</th>'
        "<th>State</th><th>Code</th></tr></thead><tbody>"
        + "".join(
            gap + _line_row(
                number, line, states.get(line), text, shown_mutants.get(line, []), with_source, css
            )
            for line, css, gap in _near(shown, changed if text else None)
        )
        + "</tbody></table></section>\n"
    )


def _near(shown: list[int], changed: set[int] | None) -> Iterator[tuple[int, str, str]]:
    """Each line with its class, and a row for the unchanged lines that are folded before it."""
    if not changed:
        yield from ((line, "", "") for line in shown)
        return
    near = {line + by for line in changed for by in range(-CONTEXT, CONTEXT + 1)}
    folded = 0
    for index, line in enumerate(shown):
        if line in near:
            yield line, " c" if line in changed else "", ""
            continue
        gap = ""
        if index == 0 or shown[index - 1] in near:
            folded = next((n for n, l in enumerate(shown[index:]) if l in near), len(shown) - index)
            gap = f'<tr class="gap"><td colspan="3">{_count(folded, "unchanged line")}\n'
        yield line, " far", gap


def _tools(file: MergedFile, is_folded: bool) -> str:
    counts, survived = file.counts, _survived(file)
    said = []
    if survived + counts.detected:
        apart = counts.unmeasured_survivors
        said.append(
            f"Tests missed {_count(survived, 'change')}"
            + (f", {apart} of them on lines without coverage data." if apart else ".")
        )
    if counts.unjudged:
        be = "is" if counts.unjudged == 1 else "are"
        said.append(f"{_count(counts.unjudged, 'covered line')} {be} unjudged.")
    if not said:
        return ""
    caught = (
        '<button type="button" class="plain caught" data-script hidden aria-expanded="false">'
        f"Show the {counts.detected} they caught</button>" if counts.detected else ""
    )
    whole = '<label><input type="checkbox" class="whole"> Whole file</label>' if is_folded else ""
    steps = "".join(
        f'<button type="button" class="step" data-step="{name.lower()}" data-script hidden '
        f'aria-label="{name} missed change" aria-keyshortcuts="{name[0].lower()}" '
        f'title="{name} missed change ({name[0].lower()})">{name}</button>'
        for name in ("Previous", "Next")
    ) if survived else ""
    # WCAG 2.1.4: it must be possible to turn single-letter keys off.
    keys = (
        '<label data-script hidden><input type="checkbox" class="keys" checked> Keys n, p</label>'
        if survived else ""
    )
    return (
        f'<div class="tools"><span>{" ".join(said)}</span>{caught}{whole}'
        f'<output></output>{steps}{keys}</div>'
    )


def _line_row(
    file: int, number: int, line: Line | None, text: list[str], mutants: list[Mutant],
    with_source: bool, place: str = "",
) -> str:
    """Leaves out the end tags that HTML does not need: a long file has thousands of these."""
    css = {LineState.VERIFIED: "v", LineState.WEAK: "w", LineState.UNCOVERED: "u",
           LineState.UNJUDGED: "n"}
    state = line.state.value.capitalize() if line else ""
    names = f"{css[line.state] if line else ''}{place}".strip()
    row = f' class="{names}"' if names else ""
    row += f' title="{state}, run {line.hits}×"' if line else ""
    code = f"<pre>{_code(text[number - 1]) if 0 < number <= len(text) else ''}</pre>"
    if not number:
        code = '<span class="note">On no line of the source</span>'
    caught = [mutant for mutant in mutants if mutant.status.is_detected]
    others = [mutant for mutant in mutants if not mutant.status.is_detected]
    missed = any(mutant.status is Status.SURVIVED for mutant in others)
    if caught:
        code = (
            f"<details><summary>{code}<b>{len(caught)} caught</b></summary>"
            + "".join(_mutant(mutant, text, with_source) for mutant in caught)
            + "</details>"
        )
    if missed and not line and number:
        code += '<span class="note">No coverage data for this line</span>'
    code += "".join(_mutant(mutant, text, with_source) for mutant in others)
    # Tab stops only at lines with a missed change, or a long file would be a keyboard trap.
    link = f' aria-label="Line {number}"' if missed else ' tabindex="-1"'
    return (
        f'<tr{row} id="f{file}-{number}"{" data-missed" if missed else ""}>'
        f'<td><a href="#f{file}-{number}"{link}>{number}</a>'
        f"<td>{_icon(line.state.value, state) if line else ''}<td>{code}\n"
    )


def _code(code: str) -> str:
    """Security: characters that reorder text could make code read as something else."""
    return DIRECTION.sub(lambda found: f"[U+{ord(found[0]):04X}]", escape(code))


def _mutant(mutant: Mutant, text: list[str], with_source: bool) -> str:
    # A replacement is code, and a description can quote it.
    about = mutant.description if with_source and mutant.description else ""
    hint = f' title="{_code(about)}"' if about else ""
    change = describe(mutant, text) if with_source else None
    result = {
        Status.SURVIVED: "Still passes", Status.TIMEOUT: "Times out",
        Status.NO_COVERAGE: "No test was run",
    }.get(mutant.status, "Fails")
    css = {Status.SURVIVED: "mutant", Status.NO_COVERAGE: "mutant unrun"}.get(
        mutant.status, "mutant caught"
    )
    shown = _change(result, change, about, with_source, mutant.replacement is not None)
    return f'<div class="{css}">{shown}{_label(mutant.mutator, hint)}</div>'


def _label(mutator: str, hint: str = "") -> str:
    # mutmut does not name its mutators, and its own name says nothing about the change.
    return "" if mutator == MUTMUT else f"<small{hint}>{_code(mutator)}</small>"


def _change(
    result: str, change: Change | None, about: str, with_source: bool, is_told: bool
) -> str:
    if change is None:
        # Without a source, the report may say more than this page does.
        words = NOT_SHOWN if is_told else UNKNOWN
        if about or not with_source:
            words = in_words(about)
        return f'<span class="text">{result} {_code(words)}</span>'
    if change.unknown_part:
        return f"<span>{result} without {change.unknown_part} (the report does not say which)</span>"
    tags = {"same": "{}", "del": "<del>{}</del>", "ins": "<ins>{}</ins>"}
    if change.is_removal:
        tags["del"] = "{}"
    code = "".join(tags[kind].format(_code(part)) for kind, part in change.parts)
    return f"<span>{result} {'without' if change.is_removal else 'with'}</span><code>{code}</code>"
