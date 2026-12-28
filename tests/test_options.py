"""Exit codes, thresholds, the settings file, the usual places, --ignore and repeated reports."""

import json
import re
import subprocess
import sys

import pytest

from conftest import lcov, stryker
from mutov import __version__, cli
from mutov.cli import main

HALF = lcov({"a.js": {1: 1, 2: 0}})
MUTATION = stryker({"a.js": [(1, "Killed"), (1, "Survived"), (2, "NoCoverage")]})


@pytest.fixture
def project(tmp_path, monkeypatch, capsys):
    """A folder with files, in which the command runs."""
    monkeypatch.chdir(tmp_path)

    def go(files, *arguments):
        for name, text in files.items():
            (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / name).write_text(text)
        code = main(list(arguments))
        return code, *capsys.readouterr()

    return go


@pytest.mark.parametrize("option, code, words", [
    ("--min-coverage=50", 0, ""),
    ("--min-coverage=50.01", 1, "Line coverage is 50.00% (1 of 2 lines), but at least 50.01%"),
    ("--min-mutation=33.33", 0, ""),
    ("--min-mutation=33.34", 1, "The mutation score is 33.33% (1 of 3 mutants)"),
    ("--min-covered-mutation=50%", 0, ""),
    ("--min-covered-mutation=51", 1, "The covered mutation score is 50.00% (1 of 2 mutants)"),
    ("--max-weak-lines=1", 0, ""),
    ("--max-weak-lines=0", 1, "1 line with missed changes (1 weak, 0 without coverage data), the limit is 0."),
])
def test_thresholds(run, option, code, words):
    result = run(HALF, MUTATION, option)
    assert result.code == code and words in result.err
    assert result.report  # written in any case


def test_a_threshold_does_not_suffer_from_rounding(run):
    lines = {line: int(line <= 29) for line in range(1, 101)}
    assert run(lcov({"a": lines}), stryker({"a": [(1, "Killed")]}), "--min-coverage", "29").code == 0
    lines = {line: int(line > 1) for line in range(1, 20_001)}
    result = run(lcov({"a": lines}), stryker({"a": [(1, "Killed")]}), "--min-coverage", "100")
    assert result.code == 1 and "99.99%" in result.err


@pytest.mark.parametrize("option", ["--min-coverage", "--min-mutation", "--min-covered-mutation"])
def test_a_threshold_on_nothing_fails(run, option):
    result = run("", stryker({}), option, "0")
    assert result.code == 1 and "is n/a" in result.err


@pytest.mark.parametrize("arguments", [
    ["--min-coverage", "101"], ["--min-coverage", "nan"], ["--min-coverage", "1/3"],
    ["--min-coverage", "1e-99999999999"], ["--min-coverage", "1_0"],
    ["--max-weak-lines", "-1"], ["--max-weak-lines", "1.5"], ["--ignore", "("], ["--ignore", ""],
    ["--format", "pdf"], ["--path-map", "x"], ["--min-cov", "5"], ["extra"],
])
def test_wrong_usage_exits_with_2(arguments, capsys):
    with pytest.raises(SystemExit) as stop:
        main(arguments)
    assert stop.value.code == 2 and "mutov: error:" in capsys.readouterr().err


def test_version(capsys):
    with pytest.raises(SystemExit) as stop:
        main(["--version"])
    assert stop.value.code == 0 and capsys.readouterr().out == f"mutov {__version__}\n"


def test_module_can_be_run():
    done = subprocess.run([sys.executable, "-m", "mutov", "--version"], capture_output=True, text=True)
    assert done.stdout == f"mutov {__version__}\n"


def test_a_bug_does_not_look_like_a_failed_threshold(run, monkeypatch):
    monkeypatch.setattr(cli, "merge", lambda *_, **__: 1 / 0)
    result = run(HALF, MUTATION)
    assert result.code == 2 and "This is a bug in mutov" in result.err


def test_reports_in_the_usual_places(project):
    code, out, err = project(
        {"coverage/lcov.info": HALF, "coverage/clover.xml": "not read",
         "reports/mutation/mutation.json": MUTATION}
    )
    assert code == 0, err
    assert "Found the coverage report: coverage/lcov.info" in out
    assert "Found the mutation report: reports/mutation/mutation.json" in out


def test_the_last_run_of_stryker_net_counts(project):
    code, out, _ = project({
        "coverage.lcov": HALF, "StrykerOutput/2026-01-01/reports/mutation-report.json": "old",
        "StrykerOutput/2026-01-02/reports/mutation-report.json": MUTATION,
    })
    assert code == 0 and "2026-01-02" in out


def test_no_report_or_several(project):
    code, _, err = project({})
    assert code == 2 and "name the report with --coverage FILE" in err and "coverage/lcov.info" in err
    code, _, err = project({"coverage/lcov.info": HALF, "clover.xml": "x"})
    assert code == 2 and "--coverage coverage/lcov.info\n  --coverage clover.xml" in err


@pytest.mark.parametrize("name, head", [("mutov.toml", ""), ("pyproject.toml", "[tool.mutov]\n")])
def test_settings_file(project, tmp_path, name, head):
    settings = head + """
coverage = ["one.lcov", "two.lcov"]
mutation = "m.json"
out-dir = "out"
format = ["json", "md"]
min-coverage = 99.5
max-weak-lines = 5
no-source = true
path-map = ["x=y"]
"""
    files = {name: settings, "one.lcov": HALF, "two.lcov": HALF, "m.json": MUTATION}
    code, out, err = project(files)
    assert code == 1 and "at least 99.5%" in err and f"Settings: {name}" in out
    assert {file.name for file in (tmp_path / "out").iterdir()} == {"mutov.json", "mutov.md"}
    assert json.loads((tmp_path / "out/mutov.json").read_text())["files"][0]["lines"][0]["hits"] == 2
    code, _, _ = project({}, "--min-coverage", "50", "--format", "json", "--coverage", "one.lcov")
    assert code == 0
    assert json.loads((tmp_path / "out/mutov.json").read_text())["files"][0]["lines"][0]["hits"] == 1


def test_settings_apply_from_another_folder(project, tmp_path):
    code, _, err = project(
        {"p/mutov.toml": 'coverage = "c.lcov"\nmutation = "m.json"\nout-dir = "out"\n',
         "p/c.lcov": HALF, "p/m.json": MUTATION},
        "--root", "p",
    )
    assert code == 0, err
    assert (tmp_path / "p/out/mutov.json").exists()


@pytest.mark.parametrize("settings, words", [
    ("min-covrage = 3", "'min-covrage' is not a setting"),
    ("version = true", "'version' is not a setting"),
    ("min-coverage = true", "wrong type"),
    ("min-coverage = 300", "not a percentage"),
    ("no-source = 'yes'", "true or false"),
    ("coverage = {a = 1}", "wrong type"),
    ("coverage = ", "Cannot read"),
    ("coverage-format = 'word'", "invalid choice"),
])
def test_wrong_settings(project, settings, words):
    code, _, err = project({"mutov.toml": settings})
    assert code == 2 and words in err and "mutov.toml" in err


def test_two_settings_files(project):
    code, _, err = project({"mutov.toml": "", "pyproject.toml": "[tool.mutov]\n"})
    assert code == 2 and "both" in err


def test_ignore(run, tmp_path):
    (tmp_path / "root").mkdir()
    (tmp_path / "root" / "a.js").write_text("log(1)\nlog(2)\nwork()\nlog(3)\n")
    mutation = json.loads(stryker({"a.js": [
        (1, "Survived"), (1, "Killed"), (2, "Survived"), (3, "Survived"), (4, "NoCoverage"),
    ], "gone.js": [(1, "Survived")]}))
    for file in mutation["files"].values():
        del file["source"]
    coverage = lcov({"a.js": {1: 1, 2: 1, 3: 1, 4: 0}, "gone.js": {1: 1}})
    before = run(coverage, json.dumps(mutation), "--format", "json,text")
    after = run(coverage, json.dumps(mutation), "--format", "json,text", "--ignore", r"^log\(")
    states = [line["state"] for line in after.report["files"][0]["lines"]]
    assert states == ["verified", "unjudged", "weak", "uncovered"]
    assert "a.js:1" in before.out and "a.js:1" not in after.out and "a.js:3" in after.out
    assert after.report["totals"]["ignored_mutants"] == 3
    assert "left out by --ignore: 3" in after.err
    assert "--ignore had no effect on 1 file," in after.err
    assert after.report["totals"]["mutation_score"] == before.report["totals"]["mutation_score"]


def test_several_reports(run, tmp_path):
    (tmp_path / "more.lcov").write_text(lcov({"/app/a.js": {1: 2, 3: 0}, "/app/b.js": {1: 1}}))
    (tmp_path / "more.json").write_text(
        stryker({"a.js": [(1, "NoCoverage"), (1, "Killed"), (1, "Survived"), (2, "Survived")]})
    )
    result = run(
        HALF, MUTATION, "--coverage", str(tmp_path / "more.lcov"),
        "--mutation", str(tmp_path / "more.json"),
    )
    file = next(file for file in result.report["files"] if file["path"] == "a.js")
    assert {line["line"]: line["hits"] for line in file["lines"]} == {1: 3, 2: 0, 3: 0}
    # The best result of a mutant counts. Of three that look the same, only one was killed.
    assert sorted(mutant["status"] for mutant in file["mutants"]) == [
        "Killed", "NoCoverage", "Survived", "Survived"
    ]


def test_output_for_programs_is_clean(run, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # The root is the folder "root" in it.
    result = run(HALF, MUTATION, "--format", "text")
    assert result.out.splitlines() == ["root/a.js:1: Tests still pass with this change: Any [Any]"]
    assert "Line coverage" in result.err


def test_output_folder_that_cannot_be_written(run, tmp_path):
    (tmp_path / "file").write_text("")
    result = run(HALF, MUTATION, "--out-dir", str(tmp_path / "file"))
    assert result.code == 2 and "Cannot write" in result.err


@pytest.mark.parametrize("option", ["--coverage", "--mutation", "--out-dir", "--root"])
def test_a_nul_character_in_a_path(run, option):
    with pytest.raises(SystemExit) as stop:
        run(HALF, MUTATION, option, "a\0b")
    assert stop.value.code == 2


def test_a_closed_pipe_hides_nothing(tmp_path):
    lines = range(1, 5001)
    (tmp_path / "lcov.info").write_text(lcov({"a.js": {line: 1 for line in lines}}))
    (tmp_path / "m.json").write_text(stryker({"a.js": [(line, "Survived") for line in lines]}))
    command = subprocess.Popen(
        [sys.executable, "-m", "mutov", "--mutation", "m.json", "--format", "text,json",
         "--max-weak-lines", "0"],
        cwd=tmp_path, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    command.stdout.readline()
    command.stdout.close()
    errors = command.stderr.read()
    command.stderr.close()
    assert command.wait() == 1 and b"Threshold failed" in errors
    assert (tmp_path / "mutov-report/mutov.json").exists()


def test_reports_do_not_follow_links(run, tmp_path):
    victim = tmp_path / "victim"
    victim.write_text("safe")
    (tmp_path / "out").mkdir()
    (tmp_path / "out/mutov.json").symlink_to(victim)
    assert run(HALF, MUTATION).report["totals"]
    assert victim.read_text() == "safe" and not (tmp_path / "out/mutov.json").is_symlink()
    assert [f.name for f in (tmp_path / "out").iterdir() if f.name.startswith(".")] == []


def test_an_output_folder_that_is_a_link_out_of_the_project(run, tmp_path):
    (tmp_path / "root").mkdir()
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "root/report").symlink_to(tmp_path / "elsewhere")
    result = run(HALF, MUTATION, "--out-dir", str(tmp_path / "root/report"))
    assert result.code == 2 and "link" in result.err
    assert not list((tmp_path / "elsewhere").iterdir())


@pytest.mark.parametrize("bad", ["##[error]x", "##vso[task.complete]x", "\n::error::x", "\r::error::x"])
def test_log_commands_in_reports_do_not_run(run, bad):
    document = json.loads(MUTATION)
    document["files"][bad] = {"mutants": []}
    document["files"]["a.js"]["mutants"][0]["status"] = bad
    result = run(HALF, json.dumps(document))
    assert result.code == 0
    document["files"][bad] = {}
    for text in (result.err, result.out, run(HALF, json.dumps(document)).err):
        assert "##[" not in text and "##vso[" not in text
        assert not any(line.lstrip().startswith("::") for line in text.splitlines())


def test_log_commands_in_folder_names_do_not_run(project, tmp_path):
    folder = tmp_path / "StrykerOutput/z\n::error::forged\n/reports"
    folder.mkdir(parents=True)
    (folder / "mutation-report.json").write_text(MUTATION)
    (tmp_path / "lcov.info").write_text(HALF)
    code, out, errors = project({})
    assert code == 0 and not re.search(r"^::", out + errors, re.M)
