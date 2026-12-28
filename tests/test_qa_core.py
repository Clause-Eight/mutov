"""Cases that mutation testing of mutov itself showed to be unchecked, and that could give a wrong
number, a wrong line or a wrong green result."""

import json
import re

import pytest

from conftest import lcov, stryker
from test_diff import first_commit, repo  # noqa: F401  (fixtures)
from mutov.model import Status
from mutov.parsers import clover, mutmut, pit

SINCE = "--diff-base=main"


def stryker_with(*mutants, path="same.js", source=""):
    """mutants: (first line, last line, status)"""
    return json.dumps({"schemaVersion": "2", "files": {path: {"language": "js", "source": source, "mutants": [
        {"id": str(number), "mutatorName": f"M{number}", "status": status, "replacement": "x",
         "location": {"start": {"line": start, "column": 1}, "end": {"line": end, "column": 2}}}
        for number, (start, end, status) in enumerate(mutants)
    ]}}})


def change(repo, name, *lines):  # noqa: F811
    text = (repo.path / name).read_text().split("\n")
    for line in lines:
        text[line - 1] = f"changed {line}"
    (repo.path / name).write_text("\n".join(text))


def test_branches_of_two_parts_of_one_report_are_added(run):
    part = "SF:a.js\nDA:1,1\nBRDA:1,0,0,{}\nBRDA:1,0,1,{}\nend_of_record\n"
    report = run(part.format(1, 0) + part.format(1, 2), stryker({"a.js": [(1, "Killed")]})).report
    assert (report["totals"]["covered_branches"], report["totals"]["branches"]) == (2, 2)


def test_only_branches_on_changed_lines_count(repo, run):  # noqa: F811
    change(repo, "same.js", 2)
    coverage = "SF:same.js\nDA:1,1\nDA:2,1\nBRDA:1,0,0,1\nBRDA:1,0,1,1\nBRDA:2,0,0,1\nBRDA:2,0,1,-\nend_of_record\n"
    totals = run(coverage, stryker({"same.js": [(2, "Killed")]}), SINCE).report["totals"]
    assert (totals["covered_branches"], totals["branches"]) == (1, 2)


def test_status_of_each_file(run):
    report = run(lcov({"z.js": {1: 1}, "b.js": {1: 1}}), stryker({"c.js": [(1, "Killed")], "z.js": []})).report
    assert [(file["path"], file["status"]) for file in report["files"]] == [
        ("b.js", "not mutated"), ("c.js", "no coverage data"), ("z.js", "matched"),
    ]


@pytest.mark.parametrize("end", ["", "\n"])
def test_first_and_last_line_of_a_new_file(repo, run, end):  # noqa: F811
    (repo.path / "new.js").write_text("one\ntwo\nthree" + end)
    result = run(lcov({"new.js": {1: 1, 2: 1, 3: 1}}),
                 stryker({"new.js": [(1, "Survived"), (3, "Survived")]}), SINCE, "--max-weak-lines=1")
    assert result.code == 1
    assert result.report["totals"]["line_states"] == {"uncovered": 0, "weak": 2, "verified": 0, "unjudged": 1}


@pytest.mark.parametrize("changed", [[5], [5, 11, 12, 13, 14, 15, 16]])
@pytest.mark.parametrize("start, end, missed", [(2, 4, 0), (2, 5, 1), (4, 9, 1), (6, 10, 0), (1, 1, 0)])
def test_which_changes_reach_into_a_changed_line(repo, run, changed, start, end, missed):  # noqa: F811
    repo.write("long.js", [f"line {n}" for n in range(1, 21)])
    repo.commit()
    repo.git("branch", "-f", "main", "HEAD")
    change(repo, "long.js", *changed)
    mutation = stryker_with((start, end, "Survived"), (5, 5, "Killed"), path="long.js",
                            source=(repo.path / "long.js").read_text())
    result = run(lcov({"long.js": {5: 1}}), mutation, SINCE)
    assert result.report["diff"]["missed_changes_starting_on_unchanged_lines"] == missed
    result = run(lcov({"long.js": {5: 1}}), mutation, SINCE, f"--ignore=^line {start}$")
    assert result.report["diff"]["missed_changes_starting_on_unchanged_lines"] == 0


def test_the_warning_about_reports_that_disagree_counts_right(run):
    result = run(lcov({"a.js": {1: 0, 2: 5}}), stryker({"a.js": [
        (1, "Killed"), (1, "Killed"), (1, "NoCoverage"), (2, "NoCoverage"), (2, "NoCoverage"),
        (2, "NoCoverage"), (2, "Killed"),
    ]}))
    assert "2 Killed mutants are on lines with no hits, and 3 NoCoverage" in result.err
    assert "disagree" in run(lcov({"a.js": {1: 0}}), stryker({"a.js": [(1, "Killed")]})).err


def test_a_renamed_file_when_git_does_not_look_for_renames(repo, run):  # noqa: F811
    repo.git("config", "diff.renames", "false")
    lines = (repo.path / "renamed.js").read_text().split("\n")
    repo.git("mv", "renamed.js", "moved.js")
    repo.commit()
    count = len(lines) - 1
    result = run(lcov({"moved.js": dict.fromkeys(range(1, count + 1), 1)}),
                 stryker({"moved.js": [(1, "Killed")]}), SINCE)
    assert result.report["totals"]["coverable_lines"] == 0


@pytest.mark.parametrize("mark", ["--skip-worktree", "--assume-unchanged"])
def test_a_file_marked_as_unchanged_does_not_pass(repo, run, mark):  # noqa: F811
    repo.git("update-index", mark, "same.js")
    change(repo, "same.js", 1)
    coverage = lcov({"same.js": {1: 1}, "modified.js": {1: 1}})
    mutation = stryker({"same.js": [(1, "Survived")], "modified.js": [(1, "Killed")]})
    result = run(coverage, mutation, SINCE, "--min-mutation=1")
    assert result.code == 1 and "'same.js'" in result.err


def pit_report(*mutations):
    return "<mutations>" + "".join(
        f"<mutation status='{status}'><sourceFile>F.java</sourceFile><mutatedClass>x.F</mutatedClass>"
        f"<mutatedMethod>{method}</mutatedMethod><methodDescription>{signature}</methodDescription>"
        f"<lineNumber>1</lineNumber><mutator>a.b.M</mutator><indexes><index>5</index></indexes>"
        f"<description>{text}</description></mutation>"
        for method, signature, status, text in mutations
    ) + "</mutations>"


@pytest.mark.parametrize("other", [("g", "()V"), ("f", "(I)V")])
def test_equal_index_in_two_methods_is_two_changes(run, tmp_path, other):
    (tmp_path / "one.xml").write_text(pit_report(("f", "()V", "SURVIVED", "t")))
    (tmp_path / "two.xml").write_text(pit_report((*other, "KILLED", "t")))
    result = run(lcov({"x/F.java": {1: 1}}), pit_report(("h", "()V", "KILLED", "t")),
                 "--mutation", str(tmp_path / "one.xml"), "--mutation", str(tmp_path / "two.xml"))
    assert (result.report["totals"]["detected"], result.report["totals"]["undetected"]) == (2, 1)


def test_pit_changes_differ_by_their_description(run, tmp_path):
    both = [("f", "()V", "SURVIVED", "removed call to a"), ("f", "()V", "SURVIVED", "removed call to b")]
    ids = []
    for order in (both, both[::-1]):
        run(lcov({"x/F.java": {1: 1}}), pit_report(*order), "--format=gitlab")
        found = json.loads((tmp_path / "out/mutov-codequality.json").read_text())
        ids.append({one["description"]: one["fingerprint"] for one in found})
    assert ids[0] == ids[1] and len(set(ids[0].values())) == 2
    mutant, _ = pit.parse(pit_report(*both)).files["x/F.java"].mutants
    assert (mutant.start_line, mutant.end_line, mutant.mutator, mutant.description) == (1, 1, "M", "removed call to a")


def test_clover_adds_true_and_false_of_a_condition():
    file = clover.parse(
        "<coverage><project><package><file path='a.java'>"
        "<line num='1' type='cond' truecount='3' falsecount='3'/>"
        "<line num='1' type='cond' truecount='1' falsecount='0'/>"
        "<line num='2' type='cond' truecount='0' falsecount='0'/>"
        "<line num='3' type='cond' count='4' truecount='1' falsecount='1'/>"
        "</file></package></project></coverage>"
    ).files["a.java"]
    assert file.lines == {1: 6, 2: 0, 3: 4}
    taken = {line: sorted(int(n > 0) for (at, _, _), n in file.branches.items() if at == line) for line in (1, 2, 3)}
    assert taken == {1: [0, 1, 1, 1], 2: [0, 0], 3: [0, 1]}


OLD_MUTMUT = '''
class Cart:
    def xǁCartǁtotal__mutmut_orig(
        self, prices, tax
    ):
        """Adds up."""
        both = sum(prices)
        if both > 10:
            both = min(
                both,
                50,
            )
        return both + tax
'''


@pytest.mark.parametrize("old, new, line, last, replacement", [
    ("both > 10:", "both >= 10:", 10, 10, "if both >= 10:"),
    ("return both + tax", "return both - tax", 15, 15, "return both - tax"),
    ("                both,\n                50,\n", "                None,\n                50,\n", 12, 12, "None,"),
    ("                both,\n                50,\n", "                50,\n", 12, 12, ""),
    ("        self, prices, tax\n", "        self, prices, tax=0\n", 6, 6, "self, prices, tax=0"),
])
def test_lines_of_a_mutmut_that_does_not_say_them(tmp_path, old, new, line, last, replacement):
    """Versions before 3.9 write only copies of each function."""
    original = OLD_MUTMUT.split("class Cart:\n")[1]
    copy = original.replace("__mutmut_orig", "__mutmut_1").replace(old, new)
    assert copy.count(new) == 1
    (tmp_path / "cart.py").write_text(f"class Cart:\n{original}{copy}")
    (tmp_path / "cart.py.meta").write_text(json.dumps({"exit_code_by_key": {"cart.xǁCartǁtotal__mutmut_1": 0}}))
    source = "import os\n\n\nclass Cart:\n" + original.replace("xǁCartǁtotal__mutmut_orig", "total")
    report = mutmut.parse(tmp_path, lambda name: (tmp_path / name).read_text(), lambda name: source)
    mutant, = report.files["cart.py"].mutants
    assert source.split("\n")[mutant.start_line - 1].strip() == old.strip().split("\n")[0] or line == mutant.start_line
    assert (mutant.start_line, mutant.end_line, mutant.status) == (line, last, Status.SURVIVED)
    if replacement:
        assert mutant.replacement.strip() == replacement


def test_mutants_without_a_line_are_counted_in_all_files(run, tmp_path):
    folder = tmp_path / "mutants"
    folder.mkdir()
    for name, count in (("a", 2), ("b", 3)):
        (folder / f"{name}.py.meta").write_text(json.dumps(
            {"exit_code_by_key": {f"{name}.x_f__mutmut_{n}": 1 for n in range(count)}}
        ))
    result = run(lcov({"a.py": {1: 1}, "b.py": {1: 1}}), stryker({}), "--mutation", str(folder))
    assert "5 mutants of mutmut have no known line" in result.err


def test_scores_on_the_screen_are_those_of_the_report(run):
    result = run(lcov({"a.js": {1: 1, 2: 0, 3: 1}}),
                 stryker({"a.js": [(1, "Killed"), (2, "NoCoverage"), (3, "Survived"), (3, "Killed"), (1, "Killed")]}))
    assert re.findall(r"(?:coverage|score): +(\S+)", result.out) == ["66.67%", "60.00%", "75.00%"]


def test_a_chosen_format_is_used(run, tmp_path):
    """A small LCOV file without the lines that detection looks for first."""
    document = json.dumps({"files": {"a.js": {"mutants": []}}, "padding": " " * 2000}).replace('"mutants"', '"mutant\\u0073"')
    assert run(lcov({"a.js": {1: 1}}), document).code == 2
    assert run(lcov({"a.js": {1: 1}}), document, "--mutation-format=stryker").code == 0
    with_comment = "#" * 70_000 + "\n" + lcov({"a.js": {1: 1}})
    assert run(with_comment, stryker({"a.js": []})).code == 2
    assert run(with_comment, stryker({"a.js": []}), "--coverage-format=lcov").code == 0
