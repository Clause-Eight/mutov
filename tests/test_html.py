import base64
import hashlib
import re
from dataclasses import replace
from pathlib import Path

import pytest

from mutov.findings import findings
from mutov.merge import merge
from mutov.model import FileCoverage, FileMutation, Mutant, Status
from mutov.paths import match
from mutov.render import brand, html
from mutov.render.listed import listed

ASSETS = Path(__file__).parent.parent / "assets"


def mutant(line, status=Status.SURVIVED, **more):
    about = {"replacement": None, "description": None, **more}
    return Mutant(f"{line}{status}{more}", "a.js", line, line, "Any", status=status, **about)


def result_of(files, **options):
    """files: {path: (hits per line, mutants)}"""
    coverage = {path: FileCoverage(hits) for path, (hits, _) in files.items()}
    mutation = {path: FileMutation(mutants) for path, (_, mutants) in files.items()}
    matches = match(coverage, mutation)
    return merge(coverage, mutation, matches, **options), matches


def page_of(files, sources=None, with_source=True, **options):
    return html.render(*result_of(files, **options), sources or {}, with_source)


def view(page, name):
    return re.search(rf'<section class="view" id="{name}">.*?</section>', page, re.S)[0]


def row(page, name):
    return re.search(rf'<tr[^>]* id="{name}".*?\n', page)[0]


def test_missed_changes_are_in_the_order_of_the_findings():
    files = {
        "b.js": ({1: 1, 2: 1, 3: 0}, [mutant(1), mutant(2), mutant(2, description="x"), mutant(3)]),
        "a.js": ({5: 1, 9: 1}, [mutant(9), mutant(5), mutant(5, Status.KILLED), mutant(7)]),
    }
    page = view(page_of(files), "missed")
    listed = re.findall(r'<a href="#f\d-\d">([^<]+)</a>', page)
    expected = [f"{f.path}:{f.line}" for f in findings(result_of(files)[0], {})]
    assert listed == list(dict.fromkeys(expected)) == ["b.js:2", "a.js:5", "a.js:9", "b.js:1", "a.js:7"]
    assert "Tests missed 5 changes on 4 lines that they run. Lines with most missed" in page
    assert "Not listed: 1 missed change on lines that no test runs." in page


def test_missed_changes_without_coverage_data_are_apart_from_the_weak_lines():
    files = {
        "b.js": ({1: 1, 4: 1}, [mutant(2), mutant(1), mutant(3, Status.KILLED)]),
        "a.js": ({1: 1}, [mutant(8), mutant(7), mutant(7), mutant(0)]),
    }
    whole = page_of(files, {"b.js": "f(\n  a,\n  b)\ng()"})
    page = view(whole, "missed")
    weak, others = page.split("<h2")
    links = r'<a href="#f\d-\d">([^<]+)</a>'
    assert re.findall(links, weak) == ["b.js:1"]
    assert re.findall(links, others) == ["a.js:7", "a.js:8", "b.js:2"]
    assert "No coverage data for these lines" in others and "Tests missed 4 changes on 3" in others
    assert "Tests missed 1 change on 1 line that they run." in weak
    assert "no coverage data for this line" in row(whole, "f2-2").lower()
    for name in ("f2-1", "f2-3", "f2-4"):
        assert "no coverage data" not in row(whole, name).lower()
    assert "Tests missed 2 changes, 1 of them on lines without coverage data." in view(whole, "f2")
    start = whole.split('<section class="view"')[0]
    assert '<a href="#no-data">4 missed changes</a> on lines without coverage data' in start


def test_only_missed_changes_without_coverage_data():
    whole = page_of({"a.js": ({1: 1}, [mutant(2)])})
    page = view(whole, "missed")
    assert "Still passes" in page and "Tests missed no changes" not in page
    assert "no-data" not in page_of({"a.js": ({1: 1}, [mutant(1)])})


def test_weak_lines_that_no_test_reaches_are_listed():
    unrun = Status.NO_COVERAGE
    files = {
        "b.js": ({1: 1, 2: 1, 3: 0}, [mutant(1), mutant(1, unrun), mutant(3, unrun)]),
        "a.js": ({4: 1, 5: 1}, [mutant(5, unrun), mutant(5, unrun, description="x"), mutant(4, unrun), mutant(9)]),
    }
    result, matches = result_of(files)
    page = view(html.render(result, matches, {"a.js": "\n" * 3 + "four\nfive <b>\n"}), "missed")
    wanted = listed(result, findings(result, {}))
    places = re.findall(r'<a href="#f\d-\d">([^<]+)</a>', page)
    assert places == [f"{f.path}:{f.line}" for f in wanted] == ["b.js:1", "a.js:4", "a.js:5", "a.js:9"]
    for entry in wanted[1:3]:
        assert f'<span class="text">{entry.sentence}</span><small>Any</small>' in page
    assert "reaches 2 changes on this line" in page and "<pre>five &lt;b&gt;</pre>" in page
    assert "Tests missed 1 change on 1 line that they run." in page
    assert "No test reaches the changes on 2 more lines that tests run." in page


def test_only_weak_lines_that_no_test_reaches():
    files = {"a.js": ({1: 1, 2: 1}, [mutant(1, Status.NO_COVERAGE), mutant(2)])}
    page = view(page_of(files, is_ignored=lambda path, one: one.start_line == 2), "missed")
    assert "No test reaches the changes on 1 line that tests run." in page
    assert "no finding to show" not in page and page.count("left out by --ignore") == 1
    assert page.count("<tr>") == 2 and "Filter files" in page


def test_nothing_missed():
    page = view(page_of({"a.js": ({1: 1}, [mutant(1, Status.KILLED)])}), "missed")
    assert "No weak lines: the tests noticed every change that counts" in page
    assert "<table" not in page


def test_nothing_missed_because_nothing_was_tried():
    page = view(page_of({"a.js": ({1: 1}, [])}), "missed")
    assert "Nothing is known about these tests" in page and "missed no" not in page
    one = {"a.js": ({1: 1}, [mutant(1)])}
    page = view(page_of(one, is_ignored=lambda path, mutant: True), "missed")
    assert page.count("1 missed change left out by --ignore.") == 1


def test_a_change_that_cannot_be_shown_is_not_blamed_on_the_report():
    odd = mutant(1, replacement="b", start_column=50, end_column=60)
    page = page_of({"a.js": ({1: 1}, [odd])}, {"a.js": "a"})
    assert "Still passes with a change that is not shown here" in page


def test_ignored_changes_are_counted_and_not_shown():
    files = {"a.js": ({1: 1, 2: 1}, [mutant(1), mutant(2)])}
    page = page_of(files, is_ignored=lambda path, one: one.start_line == 2)
    for name in ("all", "missed", "f1"):
        assert "1 missed change left out by --ignore." in view(page, name)
    assert "Tests missed 1 change." in view(page, "f1")
    assert "Not listed" not in page and "Still passes" not in row(page, "f1-2")


def changed_page(lines, last=30, **more):
    files = {"a.js": (dict.fromkeys(range(1, last + 1), 1), [mutant(line) for line in more.get("missed", ())])}
    result, matches = result_of(files, base="origin/<main>", changed={"a.js": lines})
    source = "".join(f"line{n}\n" for n in range(1, last + 1))
    return html.render(result, matches, {"a.js": source})


def test_changed_lines_with_the_lines_around_them():
    page = changed_page({10, 11}, missed=[10, 20])
    assert page.count("Only lines changed since <b>origin/&lt;main&gt;</b>.") == 4
    assert 'class="w c"' in row(page, "f1-10") and 'class="n c"' in row(page, "f1-11")
    assert 'class="far"' in row(page, "f1-6") and "class=" not in row(page, "f1-7").split(">")[0]
    assert "class=" not in row(page, "f1-14").split(">")[0] and 'class="far"' in row(page, "f1-15")
    assert re.findall(r'class="gap"><td colspan="3">([^\n]+)', page) == [
        "6 unchanged lines", "16 unchanged lines"]
    assert 'class="whole"' in page and "Still passes" not in row(page, "f1-20")


def test_a_report_of_all_lines_folds_nothing():
    page = page_of({"a.js": ({1: 1}, [])}, {"a.js": "x\n" * 30})
    body = page.split("<main>")[1].split("<script>")[0]
    assert 'class="gap"' not in body and "far" not in body and "Only lines" not in body
    assert 'class="whole"' not in body


def test_unjudged_lines_are_named_and_counted():
    page = page_of({"a.js": ({1: 1, 2: 1, 3: 0}, [mutant(1, Status.KILLED)]), "b.js": ({1: 1}, [])})
    assert "1 covered line is unjudged." in view(page, "f1")
    assert 'aria-label="Unjudged"' in row(page, "f1-2")
    assert ">Unjudged</th>" in page
    total = re.search(r"<tr><td[^>]*>Total</td>.*?</tr>", page)[0]
    assert total.endswith('<td data-v="2">2</td></tr>')


def test_a_weak_line_says_why_when_no_test_ran_the_mutant():
    page = page_of({"a.js": ({1: 1}, [mutant(1, Status.NO_COVERAGE, replacement="b")])}, {"a.js": "a"})
    assert "No test was run with</span><code>" in row(page, "f1-1")
    assert " data-missed" not in row(page, "f1-1")


def test_the_name_of_a_tool_is_not_a_label():
    named = replace(mutant(1), mutator="LessThan")
    page = page_of({"a.py": ({1: 1, 2: 1}, [named, replace(mutant(2), mutator="mutmut")])})
    assert "<small>LessThan</small>" in row(page, "f1-1") and "<small" not in row(page, "f1-2")


def test_the_page_does_not_guess():
    page = page_of({"a.js": ({1: 1}, [mutant(1)])}, {"a.js": "a"})
    assert "Still passes with a change that the report does not describe" in page
    hidden = page_of({"a.js": ({1: 1}, [mutant(1, description="secret")])}, {}, with_source=False)
    assert "Still passes with this change<" in hidden and "secret" not in hidden


def test_a_mutant_on_line_zero_is_not_shown_on_the_last_line():
    page = page_of({"A.java": ({1: 1}, [mutant(0)])}, {"A.java": "first\nlast\n"})
    assert "On no line of the source" in row(page, "f1-0") and "last" not in row(page, "f1-0")


def test_characters_that_reorder_text_are_spelled_out():
    page = page_of({"a.js": ({1: 1}, [])}, {"a.js": "x = '\u202e' // ok\u2066"})
    assert "[U+202E]" in page and "[U+2066]" in page
    assert not re.search("[\u202a-\u202e\u2066-\u2069]", page)


def test_characters_that_reorder_text_in_names():
    name = "src/\u202egnp.js"
    odd = replace(mutant(1, description="x\u202ey"), mutator="Any\u2066")
    files = {name: ({1: 1}, [odd]), "src/b.js": ({1: 1}, [])}
    page = page_of(files, base="\u202eniam", changed={path: {1} for path in files})
    assert not re.search("[\u202a-\u202e\u2066-\u2069]", page)
    assert "[U+202E]gnp.js:1</a>" in page and "Any[U+2066]" in page


def test_only_lines_with_a_missed_change_are_tab_stops():
    page = page_of({"a.js": ({1: 1, 2: 1}, [mutant(1)])}, {"a.js": "a\nb\n"})
    assert 'aria-label="Line 1"' in row(page, "f1-1") and "tabindex" not in row(page, "f1-1")
    assert 'tabindex="-1"' in row(page, "f1-2")


def test_security_policy_fits_the_page():
    page = page_of({"a.js": ({1: 1}, [mutant(1)])}, {"a.js": "a"})
    policy = re.search(r'Content-Security-Policy" content="([^"]+)"', page)[1]
    for tag in ("style", "script"):
        inside = re.findall(rf"<{tag}>(.*?)</{tag}>", page, re.S)
        digest = base64.b64encode(hashlib.sha256(inside[0].encode()).digest()).decode()
        assert len(inside) == 1 and f"{tag}-src 'sha256-{digest}'" in policy
    assert "unsafe" not in policy and "default-src 'none'" in policy
    assert not re.search(r"<[^>]* style=", page)


def test_the_mark_is_the_one_in_assets():
    word, icon = ((ASSETS / name).read_text() for name in ("mutov.svg", "mutov-icon.svg"))
    assert f'd="{brand.M}{brand.UTOV}"' in word
    for part in (r'viewBox="[^"]*"', r'transform="[^"]*"'):
        assert re.search(part, brand.WORDMARK)[0] in word
    for shape in re.findall(r"<(?:rect|path)[^>]*>", brand.ICON):
        assert shape in icon


def test_the_logo_has_the_colours_of_the_files_in_assets():
    light, dark = _colours()["brand"]
    for name, colour in (("mutov", light), ("mutov-dark", dark), ("mutov-clause-eight", light),
                         ("mutov-clause-eight-dark", dark)):
        assert set(re.findall(r'fill="([^"]*)"', (ASSETS / f"{name}.svg").read_text().lower())) == {colour}


@pytest.mark.parametrize("file", sorted(ASSETS.glob("*.svg")), ids=lambda file: file.name)
def test_the_images_hold_only_shapes(file):
    text = file.read_text()
    assert set(re.findall(r"<([^\s/>]+)", text)) <= {"svg", "path", "rect"}
    names = set(re.findall(r'\s([\w:-]+)="', text))
    assert names <= {"xmlns", "viewBox", "width", "height", "role", "aria-label", "fill", "transform", "d", "rx"}


def _colours():
    found = {}
    for name, light, dark in re.findall(r"--([\w-]+):light-dark\((#\w+),(#\w+)\)", html.CSS):
        found[name] = (light, dark)
    return found


def _light(colour):
    digits = colour[1:] if len(colour) == 7 else "".join(c * 2 for c in colour[1:])
    parts = [int(digits[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    r, g, b = (p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(one, other):
    light, dark = sorted((_light(one), _light(other)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def test_every_view_is_in_the_one_main_landmark():
    page = page_of({"src/a.js": ({1: 1}, [mutant(1)]), "lib/b.js": ({1: 1}, [])})
    assert page.count("<main>") == page.count("</main>") == 1
    inside = page.split("<main>")[1].split("</main>")[0]
    assert inside.count('<section class="view"') == page.count('<section class="view"') == 6
    assert "<nav" not in page.split("<main>")[0] and "<footer" in page.split("</main>")[1]


def test_no_table_header_is_empty():
    page = page_of({"src/a.js": ({1: 1}, [mutant(1), mutant(2)])}, {"src/a.js": "a\nb"})
    assert "<th" in view(page, "f1") and not re.search(r"<th\b[^>]*></th>", page)


ROWS = ("bg", "high", "medium", "low", "none")


@pytest.mark.parametrize("front, backs, least", [
    ("ink", (*ROWS, "grey"), 4.5),
    ("soft", (*ROWS, "grey"), 4.5),
    ("link", (*ROWS, "grey"), 4.5),
    ("high-icon", ("high", "bg"), 3),
    ("medium-icon", ("medium", "bg"), 3),
    ("low-icon", ("low", "bg"), 3),
    ("none-icon", ("none", "bg"), 3),
    ("brand", ("bg",), 4.5),
])
def test_contrast_in_light_and_dark(front, backs, least):
    colours = _colours()
    for back in backs:
        for theme in (0, 1):
            ratio = _contrast(colours[front][theme], colours[back][theme])
            assert ratio >= least, f"{front} on {back}: {ratio:.2f}"
