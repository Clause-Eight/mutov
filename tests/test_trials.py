"""Faults that showed up in reports of public projects."""

import json
from pathlib import Path

import pytest

from conftest import lcov, stryker
from mutov.cli import main
from mutov.findings import findings
from mutov.model import FileCoverage

MARK = "no coverage data for this line"
NONE_TAKEN = {(5, "0", "0"): 0, (5, "0", "1"): 0}


@pytest.mark.parametrize("join", ["add", "add_run", "keep_most"])
@pytest.mark.parametrize("first, second", [({}, NONE_TAKEN), (NONE_TAKEN, {}), (NONE_TAKEN, NONE_TAKEN)])
def test_branches_that_no_test_took_stay(join, first, second):
    coverage = FileCoverage({5: 0}, dict(first))
    getattr(coverage, join)(FileCoverage({5: 0}, dict(second)))
    assert coverage.branches == NONE_TAKEN


def test_untaken_branches_that_two_formats_name_differently():
    coverage = FileCoverage({5: 0}, {(5, "", "0"): 0})
    coverage.add_run(FileCoverage({5: 0}, NONE_TAKEN))
    assert coverage.branches == NONE_TAKEN


def test_untaken_branches_reach_the_report(run):
    text = "SF:a\nDA:1,0\nBRDA:1,0,0,-\nBRDA:1,0,1,-\nend_of_record\n"
    totals = run(text, stryker({"a": []})).report["totals"]
    assert (totals["covered_branches"], totals["branches"]) == (0, 2)


@pytest.mark.parametrize("out", ["../o", "sub/../../o", "sub/../inside", "./o"])
def test_an_output_folder_beside_the_project(tmp_path, monkeypatch, out):
    folder = tmp_path / "project"
    (folder / "sub").mkdir(parents=True)
    monkeypatch.chdir(folder)
    Path("c").write_text(lcov({"a": {1: 1}}))
    Path("m").write_text(stryker({"a": []}))
    assert main(["--coverage", "c", "--mutation", "m", "--out-dir", out]) == 0
    assert Path(out, "mutov.json").exists()


@pytest.fixture
def long_statement(run):
    """Line 1 is weak. Line 2 belongs to it, so it has no coverage data of its own."""
    def go(*extra, mutants=((1, "Survived"), (2, "Survived"), (2, "Survived"), (2, "Killed"))):
        return run(lcov({"a.js": {1: 1, 3: 1}}), stryker({"a.js": list(mutants)}), *extra)

    return go


def test_survivors_without_coverage_data_are_findings(long_statement, monkeypatch):
    seen = []
    monkeypatch.setattr("mutov.cli.findings", lambda *a, **k: seen.append(findings(*a, **k)) or seen[-1])
    result = long_statement()
    assert [(f.line, f.has_coverage_data) for f in seen[0]] == [(1, True), (2, False), (2, False)]
    assert [MARK in f.sentence for f in seen[0]] == [False, True, True]
    assert len({f.id for f in seen[0]}) == 3
    totals = result.report["totals"]
    assert totals["survived_without_coverage_data"] == 2 and totals["line_states"]["weak"] == 1
    mutants = result.report["files"][0]["mutants"]
    assert [m["line_has_coverage_data"] for m in mutants] == [True, False, False, False]


@pytest.mark.parametrize("name, file", [
    ("text", None), ("sarif", "mutov.sarif"), ("gitlab", "mutov-codequality.json"),
    ("sonar", "mutov-sonar.json"), ("tasks", "mutov-tasks.md"), ("github", None),
    ("md", "mutov.md"),
    ("html", "mutov.html"),
])
def test_every_output_lists_them(long_statement, tmp_path, name, file):
    result = long_statement("--format", name)
    text = (tmp_path / "out" / file).read_text() if file else result.out
    assert MARK in text.lower()


def test_a_file_without_any_coverage_data(run):
    result = run(lcov({"a": {1: 1}}), stryker({"a": [], "b": [(4, "Survived")]}), "--format", "json,text")
    assert "b:4:" in result.out and MARK in result.out
    assert result.report["totals"]["survived_without_coverage_data"] == 1


def test_the_limit_counts_lines_without_coverage_data(long_statement):
    result = long_statement("--max-weak-lines", "1")
    said = "lines with missed changes (1 weak, "
    assert result.code == 1 and said in result.err
    assert long_statement("--max-weak-lines", "9").code == 0
    assert long_statement("--max-weak-lines", "1", mutants=[(1, "Survived")]).code == 0


def test_no_output_says_that_all_changes_were_noticed(run):
    result = run(
        lcov({"a": {1: 1}}), stryker({"a": [(1, "Killed"), (4, "Survived")]}), "--format", "html,md,json",
    )
    for text in (result.html, result.md):
        assert "noticed every change" not in text


def test_lines_count_once(run):
    result = run(lcov({"a": {1: 1}}), stryker({"a": [(4, "Survived")] * 3}), "--max-weak-lines", "0")
    assert "1 line with missed changes (0 weak, 1 without coverage data), the limit is 0." in result.err
    assert run(lcov({"a": {1: 1}}), stryker({"a": [(4, "Survived")] * 3}), "--max-weak-lines", "1").code == 0


def test_ignored_survivors_are_not_listed(run, tmp_path):
    document = json.loads(stryker({"a.js": [(2, "Survived")]}))
    document["files"]["a.js"]["source"] = "a\nlog(1)\n"
    result = run(lcov({"a.js": {1: 1}}), json.dumps(document), "--ignore", "log", "--max-weak-lines", "0")
    assert result.report["totals"]["survived_without_coverage_data"] == 0
    assert "without coverage data" not in result.err


def test_timeouts_have_a_number(long_statement):
    result = long_statement(mutants=[(1, "Timeout"), (1, "Timeout"), (3, "Killed")])
    assert "Timeouts: 2" in result.out and result.report["totals"]["timeouts"] == 2
    result = long_statement()
    assert "Timeouts" not in result.out and result.report["totals"]["timeouts"] == 0


def test_files_that_were_not_mutated_yet(run):
    result = run(
        lcov({"a": {1: 1}, "b": {1: 1}, "c": {1: 1}}),
        stryker({"a": [(1, "Killed")], "b": [(1, "Pending"), (1, "Pending")], "c": []}),
    )
    assert "3 matched, 1 of them with only Pending mutants," in result.out
    assert result.report["matching"]["only_pending"] == 1
    assert "did not finish, or you chose only a part" in result.err
    assert "Pending" not in run(lcov({"a": {1: 1}}), stryker({"a": [(1, "Killed")]})).out


@pytest.mark.parametrize("coverage, mutation", [
    ("build/coverage/clover.xml", "build/infection/infection.html"),
])
def test_more_usual_places(tmp_path, monkeypatch, capsys, coverage, mutation):
    monkeypatch.chdir(tmp_path)
    for name, text in ((coverage, lcov({"a": {1: 1}})), (mutation, stryker({"a": []}))):
        Path(name).parent.mkdir(parents=True)
        Path(name).write_text(text)
    assert main(["--format", "json"]) == 0
    assert f"report: {mutation}" in capsys.readouterr().out
