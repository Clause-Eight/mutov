import json

import pytest

from conftest import lcov, stryker
from covmut.merge import merge_file
from covmut.model import FileCoverage, FileMutation
from covmut.parsers import lcov as lcov_parser
from covmut.parsers import stryker as stryker_parser

ONE = {"src/a.js": {1: 1}}


def test_empty_reports(run):
    result = run("", stryker({}))
    assert result.code == 0
    totals = result.report["totals"]
    assert totals["line_coverage"] is totals["mutation_score"] is None
    assert totals["covered_mutation_score"] is None
    assert "n/a" in result.out and "0.00%" not in result.out


@pytest.mark.parametrize(
    "mutation",
    [
        "", "{", "[]", "{}", '{"files": []}', '{"files": {"a": {}}}', "[" * 100_000,
        '{"files": {"a": {"mutants": [{}]}}}',
        stryker({"a": [(1, "Exploded")]}), stryker({"a": [(0, "Killed")]}),
        stryker({"a": [(True, "Killed")]}),
    ],
)
def test_malformed_mutation_report(run, mutation):
    result = run(lcov(ONE), mutation)
    assert result.code == 2
    assert result.err.startswith("covmut: ")
    assert result.report is None


@pytest.mark.parametrize(
    "coverage", ["hello", "SF:a\nDA:x,1\n", "SF:a\nDA:1\n", "TN:\nDA:1,1\n", "SF:a\nDA:1,-4\n"]
)
def test_malformed_coverage_report(run, coverage):
    assert run(coverage, stryker({"a": []})).code == 2


def test_cut_off_lcov_warns(run):
    result = run("SF:src/a.js\nDA:1,1\n", stryker({"src/a.js": []}))
    assert result.code == 0 and "cut off" in result.err


def test_pending_mutants_do_not_count(run):
    result = run(lcov(ONE), stryker({"src/a.js": [(1, "Pending")]}))
    assert result.report["totals"]["mutation_score"] is None
    assert result.report["files"][0]["lines"][0]["state"] == "unjudged"
    assert "1 mutants are still Pending" in result.err


def test_conflicting_reports_keep_both_facts(run):
    result = run(
        lcov({"a.js": {1: 0, 2: 5}}), stryker({"a.js": [(1, "Killed"), (2, "NoCoverage")]})
    )
    assert [line["state"] for line in result.report["files"][0]["lines"]] == ["uncovered", "weak"]
    assert result.report["totals"]["mutation_score"] == 0.5
    assert "different commits or test sets" in result.err


def test_file_only_in_mutation(run):
    result = run(lcov(ONE), stryker({"src/a.js": [], "src/b.js": [(1, "Killed")]}))
    extra = result.report["files"][1]
    assert extra["status"] == "no coverage data"
    assert extra["metrics"]["line_coverage"] is None
    assert extra["metrics"]["mutation_score"] == 1
    assert extra["metrics"]["unmapped_mutants"] == 0


def test_mutant_on_a_line_that_is_not_coverable(run):
    result = run(lcov(ONE), stryker({"src/a.js": [(9, "Survived"), (9, "Ignored")]}))
    totals = result.report["totals"]
    assert totals["unmapped_mutants"] == 1
    assert totals["mutation_score"] == 0
    assert totals["line_states"]["weak"] == 0


def test_lcov_merges_records_and_branches():
    report = lcov_parser.parse(
        "SF:a\r\nDA:1,1,checksum\r\nBRDA:1,0,0,-\r\nBRDA:1,0,1,2\r\nFN:1,x\r\nend_of_record\r\n"
        "SF:a\r\nDA:1,2\r\nDA:2,0\r\nBRDA:1,0,0,1\r\nend_of_record\r\n"
    )
    assert report.files["a"].lines == {1: 3, 2: 0}
    counts = merge_file("a", report.files["a"], None).counts
    assert (counts.covered_branches, counts.branches) == (2, 2)


def test_optional_mutant_fields_may_be_missing():
    mutant = stryker_parser.parse(stryker({"a": [(3, "Killed")]})).files["a"].mutants[0]
    assert (mutant.replacement, mutant.description) == (None, None)


def test_totals_are_not_averages(run):
    result = run(
        lcov({"a": {1: 1}, "b": {n: 0 for n in range(1, 10)}}), stryker({"a": [], "b": []})
    )
    assert result.report["totals"]["line_coverage"] == 0.1


def test_control_characters_do_not_reach_the_terminal(run):
    document = json.loads(stryker({"a": []}))
    document["files"]["evil\x1b[31m\r"] = {}
    result = run(lcov(ONE), json.dumps(document))
    assert result.code == 2 and "\x1b" not in result.err and "\r" not in result.err


def test_empty_file_objects():
    counts = merge_file("a", FileCoverage(), FileMutation()).counts
    assert counts.line_coverage is None and counts.mutation_score is None
