import json
import re
from html.parser import HTMLParser

import pytest

from conftest import lcov, stryker
from mutov.render import percent
from test_golden import golden

EVIL = "<script>alert(1)</script>"


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.tags, self.ids, self.links, self.outside = [], [], [], []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        for name, value in attrs:
            assert not name.startswith("on")
            if name == "id":
                self.ids.append(value)
            if name in ("href", "src"):
                (self.links if value.startswith("#") else self.outside).append(value)


def evil_report():
    document = json.loads(stryker({f"src/{EVIL}.js": [(1, "Survived")]}))
    file = document["files"][f"src/{EVIL}.js"]
    file["source"] = f"let a = '{EVIL}';\n"
    file["mutants"][0] |= {"mutatorName": EVIL, "replacement": EVIL, "description": EVIL}
    return lcov({f"src/{EVIL}.js": {1: 1}}), json.dumps(document)


def test_golden_numbers_in_both(run):
    result = golden(run)
    for text in (result.html, result.md):
        assert all(score in text for score in ("90.00%", "60.00%", "75.00%"))
    assert "2 verified, **1 weak**, 6 unjudged, 1 uncovered" in result.md
    assert 'aria-label="2 verified, 1 weak, 6 unjudged, 1 uncovered"' in result.html
    assert "9 / 10" in result.html


def test_golden_file_view(run):
    page = golden(run).html
    row = re.search(r'<tr class="w"[^>]* id="f1-2"[^>]*>.*?\n', page)[0]
    assert 'aria-label="Weak"' in row and "const b = a + 1;" in row and "Still passes" in row
    assert row.count('class="mutant"') == 1
    assert "not mutated" in page and "n/a" in page


def test_report_values_are_escaped(run):
    result = run(*evil_report())
    assert result.code == 0
    assert EVIL not in result.html and result.html.count("&lt;script&gt;") >= 5
    assert Page(result.html).tags.count("script") == 1
    assert "<script" not in result.md and "script" in result.md


def test_markdown_paths_cannot_break_out(run):
    path = "a|b`@team[x](http://y)\n# *.js"
    document = stryker({path: [(1, "Survived")], "ok": []})
    result = run(lcov({"ok": {1: 1}}), document)
    assert result.code == 0  # only weak files are listed, and this one has no coverage data
    from mutov.render.markdown import _escape

    assert not set(_escape(path)) & set("|`@[]()\n*:")


def test_html_is_self_contained_and_links_work(run):
    page = Page(golden(run).html)
    assert [link[:19] for link in page.outside] == ["data:image/svg+xml,"]  # the icon
    assert len(page.ids) == len(set(page.ids))
    assert {link[1:] for link in page.links} - {""} <= set(page.ids)


def test_no_source_leaves_out_code(run):
    document = json.loads(stryker({"a.js": [(1, "Survived"), (1, "Killed")]}))
    file = document["files"]["a.js"]
    file["source"] = "secretsource\n"
    for mutant in file["mutants"]:
        mutant |= {"replacement": "secretreplacement", "description": "secretdescription"}
    coverage, mutation = lcov({"a.js": {1: 1}}), json.dumps(document)
    for secret in ("secretsource", "secretreplacement", "secretdescription"):
        mutation_only = mutation if secret != "secretdescription" else mutation.replace(
            '"replacement": "secretreplacement", ', "")
        assert secret in run(coverage, mutation_only).html
        assert secret not in run(coverage, mutation_only, "--no-source").html


def test_change_is_shown_as_a_diff(run):
    document = json.loads(stryker({"a": [(1, "Survived"), (2, "Survived")]}))
    file = document["files"]["a"]
    file["source"] = "if (a < b) {\n  go();\n}\n"
    file["mutants"][0] |= {"replacement": "a <= b", "location": {
        "start": {"line": 1, "column": 5}, "end": {"line": 1, "column": 10}}}
    file["mutants"][1] |= {"replacement": "", "location": {
        "start": {"line": 1, "column": 12}, "end": {"line": 3, "column": 2}}}
    page = run(lcov({"a": {1: 1}}), json.dumps(document)).html
    assert "Still passes with</span><code>a <del>&lt;</del><ins>&lt;=</ins> b</code>" in page
    assert "Still passes without</span><code>{ go(); }</code>" in page


def test_description_is_hover_text(run):
    document = json.loads(stryker({"a": [(1, "Survived")]}))
    document["files"]["a"]["mutants"][0]["description"] = 'Removes "it".'
    page = run(lcov({"a": {1: 1}}), json.dumps(document)).html
    assert '<small title="Removes &quot;it&quot;.">Any</small>' in page


def test_hidden_files_are_not_shown(run, tmp_path):
    (tmp_path / "root" / ".git").mkdir(parents=True)
    (tmp_path / "root" / ".git" / "config").write_text("token")
    (tmp_path / "root" / "seen.js").write_text("visible")
    result = run(lcov({".git/config": {1: 1}, "seen.js": {1: 1}, "a": {1: 1}}), stryker({"a": []}))
    assert "visible" in result.html and "token" not in result.html


def test_most_weak_first_and_ten_at_most(run):
    files = {f"f{n:02}.js": n for n in range(1, 13)}
    result = run(
        lcov({path: {line: 1 for line in range(1, n + 1)} for path, n in files.items()}),
        stryker({p: [(line, "Survived") for line in range(1, n + 1)] for p, n in files.items()}),
    )
    assert re.findall(r"^\| (f\d\d)", result.md, re.M) == [f"f{n:02}" for n in range(12, 2, -1)]
    assert re.findall(
        r'<td [^>]*data-v="(f\d\d)', result.html.split('id="all"')[1]
    )[:2] == ["f12", "f11"]


def test_browse_by_folder(run):
    page = run(
        lcov({"src/a/x.js": {1: 1, 2: 0}, "src/a/deep/y.js": {1: 1}, "src/z.js": {1: 1}}),
        stryker({"src/a/x.js": [(1, "Killed"), (1, "Survived")], "src/z.js": [(1, "Killed")]}),
    ).html
    start, a, deep = (
        re.search(pattern, page, re.S)[0]
        for pattern in ('<div class="start">.*?</div><section', *(f'<section class="view" id="d{n}">.*?</section>' for n in (1, 2)))
    )
    assert '<a href="#all">All files</a><a href="#missed">Missed changes</a></span></nav>' in start
    assert re.findall(r'<svg.*?<a href="[^"]*">([^<]+)</a>', start) == ["a", "z.js"]
    assert re.findall(r'<svg.*?<a href="[^"]*">([^<]+)</a>', a) == ["deep", "x.js"]
    assert "66.67%" in start and "2 / 3" in start  # folder a: summed, not averaged
    assert '<a href="#">src</a><i>/</i><a href="#d1">a</a><i>/</i><h1>deep</h1></div>' in deep
    assert '<a href="#d2">deep</a><i>/</i><h1>y.js</h1></div>' in page


def test_formats_can_be_chosen(run, tmp_path):
    run(lcov({"a": {1: 1}}), stryker({"a": []}), "--format", "md")
    assert [file.name for file in (tmp_path / "out").iterdir()] == ["mutov.md"]
    with pytest.raises(SystemExit) as stop:
        run(lcov({"a": {1: 1}}), stryker({"a": []}), "--format", "pdf")
    assert stop.value.code == 2


def test_percent_does_not_round_to_the_ends():
    shown = [percent(x) for x in (None, 0, 0.00001, 0.99999, 1)]
    assert shown == ["n/a", "0.00%", "0.01%", "99.99%", "100.00%"]
