"""Details that a first-time user stumbles over."""

import os
import shutil
import unicodedata
from pathlib import Path

import pytest

from conftest import lcov, stryker
from mutov.cli import main
from mutov.diff import changed_lines, folder_in_git
from mutov.words import quoted
from test_added_files import LONG, project, results  # noqa: F401
from test_examples import EXAMPLES


def test_the_run_ends_with_the_place_of_the_report(tmp_path, capsys, monkeypatch):
    shutil.copytree(EXAMPLES / "javascript", tmp_path / "x")
    monkeypatch.chdir(tmp_path / "x")
    main([])
    last = capsys.readouterr().out.splitlines()[-1]
    assert last == f"Report: {Path('mutov-report/mutov.html')}" and Path(last[8:]).exists()
    monkeypatch.chdir(tmp_path)
    main(["--root=x", f"--out-dir={tmp_path / 'other'}", "--max-weak-lines=0"])
    assert capsys.readouterr().out.splitlines()[-1] == f"Report: {Path('other/mutov.html')}"
    main(["--root=x", "--format=json"])
    assert "Report:" not in capsys.readouterr().out


def test_missed_changes_without_coverage_data_have_one_number_each(run):
    result = run(
        lcov({"a": {1: 1}}), stryker({"a": [(4, "Survived")] * 2 + [(5, "Killed")], "b": [(1, "Survived")]}),
        "--max-weak-lines=0",
    )
    assert "Lines without coverage data: 2 with missed changes (3 changes in total)" in result.out
    assert "(0 weak, 2 without coverage data)" in result.err and "coverable" not in result.out


@pytest.mark.parametrize("text, wanted", [
    ("a/b.js=c", "a/b.js=c"), ("a b", '"a b"'), ("C:\\x\\y", '"C:\\x\\y"'), ("é", '"é"'),
    ("$(id)", "'$(id)'"), ("`id`", "'`id`'"), ('a"b', "'a\"b'"), ("a'b", '"a\'b"'), ("a&b", '"a&b"'),
    ("x\\", "'x\\'"), ("", '""'), ("%A%", "%A%"), ("a!b", "'a!b'"), ("a\nb", "'a\nb'"),
])
def test_quotes(text, wanted):
    assert quoted(text) == wanted


@pytest.mark.skipif(os.name == "nt", reason="needs sh")
@pytest.mark.parametrize("text", ["a b", "$HOME", "`id`", "a'b", 'a"b', "\\", "a\\\\b", "x\\y", "$(id)", "*", "a;b", "~", "!!"])
def test_quotes_in_sh(text):
    import subprocess

    done = subprocess.run(["sh", "-c", f"printf %s {quoted(text)}"], capture_output=True, text=True)
    assert done.stdout == text


@pytest.mark.parametrize("on_disk", ["NFC", "NFD"])
@pytest.mark.parametrize("in_report", ["NFC", "NFD"])
@pytest.mark.parametrize("style", ["", "/app/"])
def test_two_ways_to_write_a_letter(project, on_disk, in_report, style):  # noqa: F811
    name = unicodedata.normalize(on_disk, "src/café.js")
    said = style + unicodedata.normalize(in_report, "src/café.js")
    lines, mutants = results([said], said)
    project.start({name: LONG}, {"c.info": lcov(lines), "m.json": stryker(mutants)}, name)
    code, files, errors = project.run("--max-weak-lines=0")
    assert code == 1 and "(1 weak, 0 without" in errors and "git" not in errors
    assert [unicodedata.normalize("NFC", path) for path in files] == ["src/café.js"]


def test_an_untracked_name_in_two_characters(project):  # noqa: F811
    project.start({"a.js": LONG}, {}, "a.js")
    project.write({unicodedata.normalize("NFD", "é.js"): "x\n"})
    assert changed_lines(project.root, "main")["é.js"] == {1, 2}


@pytest.mark.parametrize("limit, said", [
    ("--min-mutation=0.95", "min-mutation 0.95 means 0.95%, did you mean 95?"),
    ("--min-coverage=0.8", "min-coverage 0.8 means 0.8%, did you mean 80?"),
    ("--min-covered-mutation=0.5", "did you mean 50?"),
    ("--min-mutation=0", None), ("--min-mutation=1", None), ("--min-mutation=95", None),
])
def test_a_ratio_is_not_a_percentage(run, limit, said):
    result = run(lcov({"a": {1: 1}}), stryker({"a": [(1, "Killed")]}), limit)
    assert (said in result.err) if said else "did you mean" not in result.err


def test_the_folder_in_the_repository(project, tmp_path):  # noqa: F811
    project.start({"a b/é/x.js": LONG}, {}, "a b/é/x.js")
    assert folder_in_git(project.root) == ""
    assert folder_in_git(project.root / "a b" / "é") == "a b/é/"
    assert folder_in_git(tmp_path) == ""


def test_paths_from_the_top_of_the_repository(project, capsys):  # noqa: F811
    lines, mutants = results(["src/x.js"], "src/x.js")
    project.start({"web/src/x.js": LONG}, {"web/c.info": lcov(lines), "web/m.json": stryker(mutants)}, "web/src/x.js")
    out = project.root.parent / "out"
    for more in ([], ["--diff-base=main"]):
        main([f"--root={project.root / 'web'}", f"--out-dir={out}", "--format=github,sarif,gitlab,json",
              *project.reports, *more])
        assert "file=web/src/x.js,line=2" in capsys.readouterr().out
        assert '"web/src/x.js"' in (out / "mutov.sarif").read_text()
        assert '"web/src/x.js"' in (out / "mutov-codequality.json").read_text()
        assert '"path": "src/x.js"' in (out / "mutov.json").read_text()
