"""Runs that say nothing about the tests, and settings that were not read."""

import json
import shutil
from pathlib import Path

import pytest

from conftest import lcov, stryker
from mutov.cli import main
from test_added_files import LONG, jacoco, pit, project, results  # noqa: F401
from test_examples import EXAMPLES

LIMITS = ["--max-weak-lines=0", "--min-coverage=1", "--min-mutation=1", "--min-covered-mutation=1"]


@pytest.mark.parametrize("limit", LIMITS)
@pytest.mark.parametrize("status", ["RuntimeError", "CompileError", "Pending", "Ignored"])
def test_no_mutant_has_a_result(tmp_path, capsys, limit, status):
    shutil.copytree(EXAMPLES / "javascript", tmp_path / "x")
    file = tmp_path / "x/reports/mutation/mutation.json"
    document = json.loads(file.read_text())
    mutants = [mutant for about in document["files"].values() for mutant in about["mutants"]]
    for mutant in mutants:
        mutant["status"] = status
    file.write_text(json.dumps(document))
    arguments = [f"--root={tmp_path / 'x'}", f"--out-dir={tmp_path / 'out'}"]
    assert main([*arguments, limit]) == 1
    assert f"all {len(mutants)} mutants ended with {status}" in capsys.readouterr().err
    assert main(arguments) == 0


@pytest.mark.parametrize("code, name", [(4, "RuntimeError"), (35, "RuntimeError"), (-11, "RuntimeError")])
def test_mutmut_with_only_suspicious_mutants(tmp_path, capsys, code, name):
    shutil.copytree(EXAMPLES / "python", tmp_path / "x")
    for meta in (tmp_path / "x/mutants").rglob("*.meta"):
        about = json.loads(meta.read_text())
        about["exit_code_by_key"] = dict.fromkeys(about["exit_code_by_key"], code)
        meta.write_text(json.dumps(about))
    assert main([f"--root={tmp_path / 'x'}", f"--out-dir={tmp_path / 'out'}", LIMITS[0]]) == 1
    assert f"mutants ended with {name}" in capsys.readouterr().err


@pytest.mark.parametrize("statuses, code", [
    (["RuntimeError", "Ignored"], 1), (["RuntimeError", "Pending"], 1), (["Ignored"], 0),
    (["Killed", "RuntimeError"], 0),
])
def test_with_a_base(project, statuses, code):  # noqa: F811
    project.start({"a.js": LONG}, {
        "c.info": lcov({"a.js": {2: 1}}), "m.json": stryker({"a.js": [(2, s) for s in statuses]}),
    }, "a.js")
    found, _, errors = project.run("--max-weak-lines=0")
    assert found == code and ("has a result that counts" in errors) == ("Killed" not in statuses)


def test_an_ignored_package_beside_another(run, tmp_path):
    (tmp_path / "m2.json").write_text(stryker({"b.js": [(1, "Ignored")]}))
    more = "--max-weak-lines", "0", "--mutation", str(tmp_path / "m2.json")
    assert run(lcov({"a.js": {1: 1}}), stryker({"a.js": [(1, "Killed")]}), *more).code == 0


@pytest.mark.parametrize("new", ["b.js", None])
def test_a_renamed_or_deleted_file_in_old_reports(project, new):  # noqa: F811
    lines, mutants = results(["src/a.js", "src/c.js"], "src/a.js")
    project.start({"src/a.js": LONG, "src/c.js": LONG},
                  {"c.info": lcov(lines), "m.json": stryker(mutants)}, "src/a.js")
    (project.root / "src/a.js").unlink()
    if new:
        project.write({f"src/{new}": LONG})
    for limit in LIMITS:
        code, _, errors = project.run(limit)
        assert code == 1 and "out of date for 'src/a.js'" in errors and "not applied" not in errors
    assert project.run()[0] == 0


@pytest.mark.parametrize("copy", [{}, {"docs/x/Foo.java": LONG}])
def test_a_renamed_java_class_in_old_reports(project, copy):  # noqa: F811
    lines, mutants = results(["x/Foo.java", "x/Bar.java"], "x/Foo.java")
    home = "src/main/java/x/"
    project.start({f"{home}Foo.java": LONG, f"{home}Bar.java": LONG} | copy,
                  {"c.xml": jacoco(lines), "m.xml": pit(mutants)}, f"{home}Foo.java")
    (project.root / home / "Foo.java").rename(project.root / home / "New.java")
    code, _, errors = project.run("--max-weak-lines=0")
    assert code == (2 if copy else 1) and f"'{home}Foo.java'" in errors


def test_a_class_that_moved_to_another_module_with_new_reports(project):  # noqa: F811
    lines, mutants = results(["x/Foo.java", "x/Bar.java"], "")
    one, two = "one/src/main/java/x/Foo.java", "two/src/main/java/x/Bar.java"
    project.start({one: LONG, two: LONG}, {"c.xml": jacoco(lines), "m.xml": pit(mutants)}, two)
    (project.root / one).rename(project.root / "two/src/main/java/x/Foo.java")
    code, _, errors = project.run("--max-weak-lines=0")
    assert code == 0 and "out of date" not in errors


@pytest.mark.parametrize("name, text", [
    ("mutov.toml", "max-weak-lines = 0\n"), ("pyproject.toml", "[tool.mutov]\nmax-weak-lines = 0\n"),
])
def test_settings_that_were_not_used(tmp_path, capsys, monkeypatch, name, text):
    package = tmp_path / "packages/web"
    shutil.copytree(EXAMPLES / "javascript", package)
    (tmp_path / name).write_text(text)
    monkeypatch.chdir(tmp_path)
    assert main(["--root", "packages/web"]) == 0
    errors = capsys.readouterr().err
    assert "were not used" in errors and name in errors
    monkeypatch.chdir(package)
    assert main([]) == 0 and "were not used" not in capsys.readouterr().err  # Not in a repository.
    (tmp_path / ".git").mkdir()
    assert main([]) == 0
    assert "were not used" in capsys.readouterr().err
    # What the message says helps.
    assert main(["--max-weak-lines=0"]) == 1
    (package / "mutov.toml").write_text("max-weak-lines = 0\n")
    capsys.readouterr()
    assert main([]) == 1 and "were not used" not in capsys.readouterr().err
    monkeypatch.chdir(tmp_path)
    (tmp_path / name).write_text("[tool.other]\n" if name != "mutov.toml" else "")
    Path(name).unlink()
    assert main(["--root", "packages/web"]) == 1 and "were not used" not in capsys.readouterr().err
