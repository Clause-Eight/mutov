"""Two different files or mutants must never become one without a word."""

import json
from pathlib import Path

import pytest

from conftest import lcov, stryker
from mutov.cli import main


@pytest.fixture
def project(tmp_path, capsys, monkeypatch):
    """Writes files, runs mutov in their folder, and returns (exit code, files, errors)."""
    monkeypatch.chdir(tmp_path)

    def go(files, *arguments):
        for name, text in files.items():
            Path(name).parent.mkdir(parents=True, exist_ok=True)
            Path(name).write_text(text)
        kinds = {"c": "--coverage", "m": "--mutation"}
        reports = [
            part for name in files if (kind := kinds.get(Path(name).name[0])) and "/src/" not in name
            and Path(name).suffix in (".info", ".json", ".xml") for part in (kind, name)
        ]
        code = main([*reports, "--format", "json", *arguments])
        report = Path("mutov-report/mutov.json")
        found = json.loads(report.read_text())["files"] if report.exists() else None
        return code, found and {file["path"]: file for file in found}, capsys.readouterr().err

    return go


def pit(*mutants, name="F.java", package="x"):
    """mutants: (method, index, status)"""
    return "<mutations>" + "".join(
        f"<mutation status='{status}'><sourceFile>{name}</sourceFile>"
        f"<mutatedClass>{package}.F</mutatedClass><mutatedMethod>{method}</mutatedMethod>"
        "<methodDescription>()V</methodDescription><lineNumber>1</lineNumber>"
        "<mutator>org.x.NegateConditionalsMutator</mutator><index>" f"{index}</index>"
        "<description>negated conditional</description></mutation>"
        for method, index, status in mutants
    ) + "</mutations>"


def states(file):
    return [line["state"] for line in file["lines"]]


PACKAGES = {"packages/a/src/index.js": "a\na\n", "packages/b/src/index.js": "b\nb\n"}


def two_packages(folder_a, folder_b, path="src/index.js"):
    return {
        f"{folder_a}/c.info": lcov({path: {1: 1, 2: 0}}),
        f"{folder_b}/c.info": lcov({path: {1: 0, 2: 1}}),
        f"{folder_a}/m.json": stryker({path: [(1, "Survived")]}),
        f"{folder_b}/m.json": stryker({path: [(1, "Killed")]}),
    }


@pytest.mark.parametrize("path", ["src/index.js", "/app/src/index.js"])
def test_a_report_in_each_package(project, path):
    code, files, _ = project(
        PACKAGES | two_packages("packages/a", "packages/b/reports", path), "--max-weak-lines", "0"
    )
    assert code == 1
    assert {name: states(file) for name, file in files.items()} == {
        "packages/a/src/index.js": ["weak", "uncovered"],
        "packages/b/src/index.js": ["uncovered", "unjudged"],
    }


def test_files_without_source_stay_in_their_package(project):
    reports = {
        f"packages/{name}/c.info": lcov({"src/index.js": {1: 1}, "src/made.js": {1: hits}})
        for name, hits in (("a", 1), ("b", 0))
    }
    _, files, _ = project(PACKAGES | reports | {"m.json": stryker({})})
    assert states(files["packages/a/src/made.js"]) == ["unjudged"]
    assert states(files["packages/b/src/made.js"]) == ["uncovered"]


@pytest.mark.parametrize("path", ["src/index.js", "/app/src/index.js"])
def test_reports_away_from_their_packages(project, path):
    code, files, errors = project(PACKAGES | two_packages("in/a", "in/b", path))
    assert code == 2 and files is None
    assert "'packages/a/src/index.js'" in errors and "'packages/b/src/index.js'" in errors
    assert "--root packages/a" in errors


def test_one_report_of_each_kind_with_an_unclear_path(project):
    code, files, errors = project(PACKAGES | {
        "in/c.info": lcov({"src/index.js": {1: 1}}),
        "in/m.json": stryker({"src/index.js": [(1, "Survived")]}),
    })
    assert code == 0 and list(files) == [
        "src/index.js (coverage, unclear place)", "src/index.js (mutation, unclear place)"
    ]
    assert "warning" in errors and "'packages/b/src/index.js'" in errors


def test_an_unclear_path_is_not_joined_with_a_known_one(project):
    code, files, errors = project(PACKAGES | {
        "packages/a/c.info": lcov({"src/index.js": {1: 1}}),
        "in/m.json": stryker({"src/index.js": [(1, "Killed")]}),
    })
    assert code == 0 and "'packages/b/src/index.js'" in errors
    assert files["packages/a/src/index.js"]["status"] == "not mutated"


def test_equal_names_without_any_source_get_a_warning(project):
    code, files, errors = project(two_packages("one", "two"))
    assert code == 0 and list(files) == ["src/index.js"]
    assert "None of the files in the reports exists below --root ('.')" in errors


def test_two_reports_without_any_source_get_a_warning(project, tmp_path):
    reports = {"c.info": lcov({"a.js": {1: 1}}), "m.json": stryker({"a.js": [(1, "Killed")]})}
    code, files, errors = project(reports)
    assert code == 0 and list(files) == ["a.js"]
    assert "None of the files in the reports exists below --root" in errors
    stored = json.loads((tmp_path / "mutov-report/mutov.json").read_text())["warnings"]
    assert any("None of the files" in warning for warning in stored)
    assert "None of the files" not in project(reports | {"a.js": "x\n"})[2]


def test_most_files_are_missing(project):
    reports = {"c.info": lcov({f"{n}.js": {1: 1} for n in "abc"}), "m.json": stryker({"a.js": []})}
    assert "2 of the 3 files in the reports do not exist" in project(reports | {"a.js": "x\n"})[2]
    assert "do not exist" not in project({"b.js": "x\n"} | reports)[2]


def test_the_project_root_in_the_report_decides(project, tmp_path):
    report = json.loads(stryker({"src/index.js": [(1, "Killed")]}))
    report["projectRoot"] = str(tmp_path / "packages/b")
    _, files, _ = project(PACKAGES | {
        "packages/b/c.info": lcov({"src/index.js": {1: 1}}), "in/m.json": json.dumps(report),
    })
    assert states(files["packages/b/src/index.js"]) == ["verified"]


def test_two_files_that_exist_are_two_files(project):
    sources = {"index.js": "x\n", "src/index.js": "y\ny\n"}
    code, files, errors = project(sources | {
        "c.info": lcov({"src/index.js": {1: 1, 2: 1}, "z": {1: 1}}),
        "m.json": stryker({"index.js": [(1, "Survived")], "z": []}),
    })
    assert code == 0
    assert files["index.js"]["status"] == "no coverage data"
    assert files["src/index.js"]["status"] == "not mutated"


def test_two_files_that_exist_in_two_coverage_reports(project):
    _, files, _ = project({
        "index.js": "x\n", "src/index.js": "y\n", "c1.info": lcov({"index.js": {1: 0, 2: 0}}),
        "c2.info": lcov({"src/index.js": {1: 5, 2: 5}}), "m.json": stryker({}),
    })
    assert files["index.js"]["metrics"]["line_coverage"] == 0
    assert files["src/index.js"]["metrics"]["line_coverage"] == 1


def test_a_folder_that_explains_the_most_is_not_certain(project):
    paths = ["src/index.js", "src/only.js"]
    _, files, errors = project({
        "src/index.js": "root\n", "packages/a/src/index.js": "a\n", "packages/a/src/only.js": "a\n",
        "in/c.info": lcov({path: {1: 1} for path in paths}), "in/m.json": stryker({p: [] for p in paths}),
    })
    assert not {"src/index.js", "packages/a/src/index.js"} & set(files)
    assert "could be one of several files" in errors


def test_a_report_that_leaves_out_the_source_folder(project):
    """Found with a real Infection report: src/A.php and src/Contract/A.php are both in it."""
    names = ["A.php", "Contract/A.php", "B.php"]
    _, files, errors = project({f"src/{name}": "x\n" for name in names} | {
        "c.info": lcov({f"/app/src/{name}": {1: 1} for name in names}),
        "m.json": stryker({name: [(1, "Killed")] for name in names}),
    })
    assert set(files) == {f"src/{name}" for name in names} and "could" not in errors
    assert all(states(file) == ["verified"] for file in files.values())


def test_a_folder_with_most_of_the_paths(project):
    files = {f"{home}/{name}.js": "x\n" for home, names in (("a", "123"), ("b", "14")) for name in names}
    paths = [f"{name}.js" for name in "1234"]
    _, found, _ = project(files | {"c.info": lcov({p: {1: 1} for p in paths}), "m.json": stryker({})})
    assert set(found) == {"1.js (coverage, unclear place)", "a/2.js", "a/3.js", "b/4.js"}


def test_a_name_that_exists_is_better_than_a_longer_one(project):
    _, files, _ = project({
        "src/x.js": "x\n", "c.info": lcov({"src/x.js": {1: 1}}),
        "m.json": stryker({"proj/src/x.js": [(1, "Killed")]}),
    })
    assert list(files) == ["src/x.js"]


def test_cobertura_with_the_same_file_in_two_source_folders(project):
    cobertura = (
        "<coverage line-rate='1'><sources><source>one</source><source>two</source></sources><packages>"
        "<package name='p'><classes><class filename='a.py'><lines><line number='1' hits='1'/></lines>"
        "</class></classes></package></packages></coverage>"
    )
    _, files, errors = project({
        "one/a.py": "1\n", "two/a.py": "2\n", "c.xml": cobertura, "m.json": stryker({}),
    })
    assert list(files) == ["a.py (coverage, unclear place)"] and "'one/a.py'" in errors and "'two/a.py'" in errors


@pytest.mark.parametrize("first, second, score", [
    ([("f", 5, "KILLED"), ("f", 9, "SURVIVED")], [("f", 9, "SURVIVED"), ("f", 5, "KILLED")], 0.5),
    ([("f", 5, "SURVIVED")], [("g", 9, "KILLED")], 0.5),
    ([("f", 5, "SURVIVED")], [("f", 5, "KILLED")], 1),
])
def test_pit_mutants_keep_their_identity(project, first, second, score):
    _, files, _ = project({
        "x/F.java": "x\n", "c.info": lcov({"x/F.java": {1: 1}}),
        "m1.xml": pit(*first), "m2.xml": pit(*second),
    })
    assert files["x/F.java"]["metrics"]["mutation_score"] == score


def test_mutants_that_look_the_same_are_not_all_killed(project):
    _, files, _ = project({
        "a.js": "x\n", "c.info": lcov({"a.js": {1: 1}}),
        "m1.json": stryker({"a.js": [(1, "Killed"), (1, "Survived")]}),
        "m2.json": stryker({"a.js": [(1, "Survived"), (1, "Killed")]}),
    })
    assert files["a.js"]["metrics"]["mutation_score"] == 0.5


def test_mutmut_mutants_without_a_line_are_different(project):
    for folder, key, code in (("one", "x_1__mutmut_1", 0), ("two", "x_2__mutmut_1", 1)):
        Path(folder, "mutants").mkdir(parents=True)
        Path(folder, "mutants/a.py.meta").write_text(json.dumps({"exit_code_by_key": {key: code}}))
    _, files, _ = project(
        {"c.info": lcov({"a.py": {1: 1}})}, "--mutation", "one/mutants", "--mutation", "two/mutants"
    )
    assert files["a.py"]["metrics"]["mutation_score"] == 0.5
