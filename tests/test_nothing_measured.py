"""A branch that changes no measured line passes the thresholds. Nothing else may use that way."""

import json

import pytest

from conftest import lcov, stryker
from test_diff import first_commit, repo  # noqa: F401  (fixtures)
from test_integrations import action, server  # noqa: F401  (fixtures)

SAID = "No changed line is in the reports, so the thresholds were not applied."
PERCENT = ["--min-coverage=90", "--min-mutation=90", "--min-covered-mutation=90"]
ALL = [*PERCENT, "--max-weak-lines=0"]
SINCE = "--diff-base=main"
# Line 1 is measured and weak. The other lines are, for example, comments.
COVERAGE, MUTATION = lcov({"same.js": {1: 1}}), stryker({"same.js": [(1, "Survived")]})


@pytest.fixture
def docs(repo):  # noqa: F811
    repo.write("README.md", ["new"])
    repo.commit()
    return repo


@pytest.mark.parametrize("limits", [*([limit] for limit in ALL), ALL])
def test_only_documentation(docs, run, limits):
    result = run(COVERAGE, MUTATION, SINCE, *limits)
    assert result.code == 0 and SAID in result.err
    assert SAID in result.report["warnings"] and "look like source" not in result.err
    assert "Threshold failed" not in result.err


def test_every_output_agrees(docs, run, tmp_path):
    result = run(
        COVERAGE, MUTATION, SINCE, *ALL,
        "--format", "html,json,md,sarif,gitlab,sonar,tasks,github,text",
    )
    assert result.code == 0 and SAID in result.err
    out = tmp_path / "out"
    for name in ("mutov.html", "mutov.json", "mutov.md", "mutov.sarif"):
        assert "thresholds were not applied" in (out / name).read_text(), name
    assert "No changed line is in the reports" in (out / "mutov-tasks.md").read_text()
    assert "No changed line is in the reports" in result.out  # github; text has only findings
    for text in (result.out, result.err, result.md, result.html):
        assert "No weak lines" not in text and "tests noticed" not in text


def test_without_thresholds_nothing_is_said_about_them(docs, run):
    result = run(COVERAGE, MUTATION, SINCE)
    assert result.code == 0 and "thresholds" not in result.err


def test_a_changed_line_that_is_not_measured(repo, run):  # noqa: F811
    text = (repo.path / "same.js").read_text().split("\n")[:-1]
    repo.write("same.js", [*text[:4], "// a comment", *text[5:]])
    document = json.loads(MUTATION)
    document["files"]["same.js"]["source"] = (repo.path / "same.js").read_text()
    result = run(COVERAGE, json.dumps(document), SINCE, *ALL)
    assert result.code == 0 and SAID not in result.err
    assert "not on a measured line: 'same.js'. The thresholds were not applied." in result.err
    assert "Otherwise the reports are old: run your tests and the mutation tool again." in result.err


def test_without_a_base_nothing_changes(docs, run):
    result = run(lcov({"same.js": {}}), stryker({"same.js": []}), *PERCENT)
    assert result.code == 1 and result.err.count("is n/a") == 3 and SAID not in result.err


@pytest.mark.parametrize("coverage, mutation, code", [
    ("", MUTATION, 1),
    (lcov({"same.js": {}}), MUTATION, 1),
    (COVERAGE, "", 2),
    (COVERAGE, "{", 2),
    ("hello", MUTATION, 2),
    (COVERAGE, stryker({"modified.js": [(1, "Killed")]}), 2),
])
def test_a_broken_report_still_fails(docs, run, coverage, mutation, code):
    result = run(coverage, mutation, SINCE, *PERCENT)
    assert result.code == code and "not applied" not in result.err


EACH = pytest.mark.parametrize("limit", ALL)


@EACH
@pytest.mark.parametrize("base", [[], [SINCE]])
@pytest.mark.parametrize("coverage", ["", lcov({"same.js": {}})])
def test_an_empty_coverage_report_fails(docs, run, limit, base, coverage):
    result = run(coverage, MUTATION, *base, limit)
    assert result.code == 1 and "The coverage report '" in result.err and "c.lcov" in result.err
    assert "has no measured lines" in result.err and "not applied" not in result.err


@EACH
@pytest.mark.parametrize("mutation", [stryker({}), stryker({"same.js": []})])
def test_a_mutation_report_without_mutants_fails(docs, run, limit, mutation):
    result = run(COVERAGE, mutation, limit)
    assert result.code == 1 and "m.json' has no mutants" in result.err


@EACH
def test_without_mutants_only_documentation_passes(docs, run, limit):
    result = run(COVERAGE, stryker({}), SINCE, limit)
    assert result.code == 0 and f"{SAID} The mutation report held no mutants." in result.err


@EACH
@pytest.mark.parametrize("change", ["new", "comment", "delete", "rename"])
def test_without_mutants_a_change_of_code_fails(docs, run, limit, change):
    if change == "new":
        docs.write("new.js", ["x"])
    elif change == "comment":
        docs.write("same.js", [*(docs.path / "same.js").read_text().split("\n")[:-1], "// comment"])
    elif change == "delete":
        docs.git("rm", "-q", "deleted.js")
    else:
        docs.git("mv", "renamed.js", "moved.js")
    result = run(COVERAGE, stryker({}), SINCE, limit)
    assert result.code == 1 and "has no mutants" in result.err and "not applied" not in result.err


def test_empty_reports_without_a_threshold_are_no_failure(run):
    assert run("", stryker({})).code == 0


@EACH
@pytest.mark.parametrize("base", [[], [SINCE]])
def test_an_empty_coverage_report_does_not_hide_behind_a_good_one(docs, run, tmp_path, limit, base):
    (tmp_path / "empty.info").write_text(lcov({"other.js": {}}))
    good = lcov({"same.js": {1: 1}}), stryker({"same.js": [(1, "Killed")]})
    result = run(*good, "--coverage", str(tmp_path / "empty.info"), *base, limit)
    assert result.code == 1 and "empty.info' has no measured lines" in result.err


@EACH
def test_one_mutation_report_without_mutants_gets_a_warning(run, tmp_path, limit):
    (tmp_path / "types.json").write_text(stryker({}))
    good = lcov({"same.js": {1: 1}}), stryker({"same.js": [(1, "Killed")]})
    result = run(*good, "--mutation", str(tmp_path / "types.json"), limit)
    assert result.code == 0 and "1 of the 2 mutation reports has no mutants" in result.err
    assert "types.json" in result.err


def test_a_missing_report_still_fails(docs, run, tmp_path):
    result = run(COVERAGE, MUTATION, SINCE, *ALL, "--coverage", str(tmp_path / "none.info"))
    assert result.code == 2 and "There is no such file" in result.err


@pytest.mark.parametrize("line, mutants, failing", [
    (1, [], ["mutation score", "covered mutation score"]),  # an import, for example
    (1, [(1, "Ignored")], ["mutation score", "covered mutation score"]),
    (2, [(2, "Killed")], ["Line coverage"]),  # mutated, but not coverable
])
def test_a_measured_line_with_one_metric_missing_still_fails(repo, run, line, mutants, failing):  # noqa: F811
    text = (repo.path / "same.js").read_text().split("\n")[:-1]
    text[line - 1] = "changed"
    repo.write("same.js", text)
    report = stryker({"same.js": [*mutants, (9, "Killed")]})
    result = run(COVERAGE, report, SINCE, *PERCENT)
    assert result.code == 1 and "not applied" not in result.err
    assert result.err.count("is n/a") == len(failing)
    assert all(f"{name} is n/a" in result.err for name in failing)


def test_source_files_that_no_report_has(docs, run):
    for name in ("new1.js", "new2.JS", "new3.js", "new4.js", "new5.js", "style.css"):
        docs.write(name, ["x"])
    result = run(COVERAGE, MUTATION, SINCE, *ALL)
    assert result.code == 0 and SAID in result.err
    assert "5 changed files look like source code but are in neither report" in result.err
    assert "'new1.js', 'new2.JS', 'new3.js' and 2 more" in result.err and "style.css" not in result.err
    assert any("in neither report" in warning for warning in result.report["warnings"])


def test_a_source_file_that_only_lost_lines_has_nothing_to_measure(docs, run):
    docs.write("modified.js", ["modified.js line 1"])
    assert "in neither report" not in run(COVERAGE, MUTATION, SINCE, *ALL).err


def test_reports_that_are_older_than_the_change(repo, run):  # noqa: F811
    """New code at the end of a file is on no measured line of an old report."""
    old = (repo.path / "same.js").read_text()
    document = json.loads(MUTATION)
    document["files"]["same.js"]["source"] = old
    (repo.path / "same.js").write_text(old + "new code\n")
    result = run(COVERAGE, json.dumps(document), SINCE, *PERCENT)
    assert result.code == 1 and "out of date" in result.err and "not applied" not in result.err


def test_a_missed_change_that_reaches_into_a_changed_line(repo, run):  # noqa: F811
    text = (repo.path / "same.js").read_text().split("\n")[:-1]
    repo.write("same.js", [text[0], "changed", *text[2:]])
    document = json.loads(MUTATION)
    document["files"]["same.js"]["mutants"][0]["location"]["end"]["line"] = 3
    result = run(COVERAGE, json.dumps(document), SINCE, *PERCENT)
    assert result.code == 1 and "not applied" not in result.err


def reports(*names):
    return lcov({n: {1: 1} for n in names}), stryker({n: [(1, "Killed")] for n in names})


def test_files_that_git_ignores_keep_their_warning_and_code(docs, run):
    docs.write(".gitignore", ["gen/"])
    docs.write("gen/a.js", ["a"])
    result = run(*reports("same.js", "gen/a.js"), SINCE, *ALL)
    assert result.code == 0 and SAID in result.err and "'gen/a.js', so changed lines there" in result.err
    result = run(*reports("gen/a.js"), SINCE, *ALL)
    assert result.code == 2 and "not applied" not in result.err


def test_a_changed_submodule_is_not_a_change_without_code(docs, run, tmp_path):
    import subprocess

    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", str(docs.path), str(other)], check=True, capture_output=True)
    docs.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(other), "lib")
    docs.commit()
    result = run(*reports("same.js", "lib/same.js"), SINCE, *PERCENT)
    assert result.code == 1 and "not applied" not in result.err and "'lib/same.js'" in result.err
    docs.git("branch", "-f", "main")  # Now the submodule is as old as main.
    docs.write("README.md", ["newer"])
    result = run(*reports("same.js", "lib/same.js"), SINCE, *PERCENT)
    assert result.code == 0 and SAID in result.err


@pytest.fixture
def module(docs, tmp_path):
    """A repository whose main has a submodule lib, and a function for git in that submodule."""
    import subprocess

    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", str(docs.path), str(other)], check=True, capture_output=True)
    docs.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(other), "lib")
    docs.commit()

    def git(*arguments):
        subprocess.run(["git", *arguments], cwd=docs.path / "lib", check=True, capture_output=True)
    return git


@pytest.mark.parametrize("change", ["added", "moved", "edited", "new file", "removed", "not added"])
def test_without_mutants_a_changed_submodule_is_possible_code(docs, module, run, change):
    lib = docs.path / "lib"
    if change != "added":
        docs.git("branch", "-f", "main")
        docs.write("README.md", ["newer"])
        assert run(COVERAGE, stryker({}), SINCE, *ALL).code == 0
    if change == "moved":
        (lib / "same.js").write_text("other\n")
        module("commit", "-qam", "x")
        docs.commit()
    elif change == "edited":
        (lib / "same.js").write_text("other\n")
    elif change == "new file":
        (lib / "g.js").write_text("x\n")
    elif change == "removed":
        docs.git("rm", "-qf", "lib")
    elif change == "not added":
        module("clone", "-q", str(lib), str(docs.path / "nested"))
    name = "nested" if change == "not added" else "lib"
    for limit in ALL:
        result = run(COVERAGE, stryker({}), SINCE, limit)
        assert result.code == 1 and "not applied" not in result.err
        assert "submodule" in result.err and repr(name) in result.err


def test_files_marked_as_unchanged_are_not_proof(docs, run):
    docs.git("update-index", "--assume-unchanged", "modified.js")
    docs.write("modified.js", ["changed"])
    result = run(*reports("same.js", "modified.js"), SINCE, *PERCENT)
    assert result.code == 1 and "not applied" not in result.err


@pytest.mark.parametrize("mutation, code, words", [
    (MUTATION, 0, SAID),
    (stryker({}), 0, "The mutation report held no mutants."),
])
def test_the_github_action_agrees(docs, action, tmp_path, mutation, code, words):  # noqa: F811
    (tmp_path / "c.info").write_text(COVERAGE)
    (tmp_path / "m.json").write_text(mutation)
    done = action(
        ROOT=str(docs.path), COVERAGE="c.info", MUTATION="m.json", DIFF_BASE="main",
        MIN_COVERAGE="90", MIN_MUTATION="90", MIN_COVERED_MUTATION="90", MAX_WEAK_LINES="0",
    )
    assert done.returncode == code, done.stderr
    assert words in done.stderr and "thresholds were not applied" in done.summary
    assert "::error" not in done.stdout and "No changed line is in the reports" in done.stdout


def test_the_github_action_fails_on_an_empty_report(docs, action, tmp_path):  # noqa: F811
    (tmp_path / "c.info").write_text("")
    (tmp_path / "m.json").write_text(MUTATION)
    done = action(
        ROOT=str(docs.path), COVERAGE="c.info", MUTATION="m.json", DIFF_BASE="main", MAX_WEAK_LINES="0"
    )
    assert done.returncode == 1 and "has no measured lines" in done.stderr
    assert "threshold failed" in done.stdout
