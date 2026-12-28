"""Whoever does what a message suggests must get rid of the problem. Each test causes a message,
follows it, and looks at the result."""

import gzip
import json
import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

from conftest import lcov, stryker
from mutov import locate
from mutov.cli import main

REAL = Path(__file__).parent / "fixtures" / "real"
SOURCES = {"packages/a/src/index.js": "a\n", "packages/b/src/index.js": "b\n"}
C_A, C_B = lcov({"src/index.js": {1: 1}}), lcov({"src/index.js": {1: 0}})
M_A, M_B = (stryker({"src/index.js": [(1, status)]}) for status in ("Survived", "Killed"))
JACOCO = (
    "<report name='x'><package name='p'><sourcefile name='A.java'><line nr='1' mi='0' ci='{}' mb='0' "
    "cb='0'/></sourcefile></package></report>"
)
PIT = (
    "<mutations><mutation status='{}'><sourceFile>A.java</sourceFile><mutatedClass>p.A</mutatedClass>"
    "<lineNumber>1</lineNumber><mutator>x.M</mutator></mutation></mutations>"
)


@pytest.fixture
def go(tmp_path, capsys, monkeypatch):
    """Runs a command line, and returns (exit code, states by path, everything printed)."""
    monkeypatch.chdir(tmp_path)

    def run(command, files=None):
        write(files or {})
        shutil.rmtree("mutov-report", ignore_errors=True)
        arguments = shlex.split(command)
        folder = Path(arguments[arguments.index("--out-dir") + 1] if "--out-dir" in arguments else "mutov-report")
        code = main([*arguments, "--format", "json"])
        printed = "".join(capsys.readouterr())
        if not (folder / "mutov.json").exists():
            return code, None, printed
        report = json.loads((folder / "mutov.json").read_text())
        return code, {f["path"]: [x["state"] for x in f["lines"]] for f in report["files"]}, printed

    return run


def write(files):
    for name, text in files.items():
        Path(name).parent.mkdir(parents=True, exist_ok=True)
        Path(name).write_text(text)


def options(printed, pattern):
    """The options in a message, as somebody would copy them."""
    found = re.search(pattern, printed)
    assert found, printed
    return found[0].rstrip(".,")


def collected(folder_a="in/a", folder_b="in/b"):
    return {
        f"{folder_a}/c.info": C_A, f"{folder_a}/m.json": M_A,
        f"{folder_b}/c.info": C_B, f"{folder_b}/m.json": M_B,
    }


def both(folder_a, folder_b):
    return " ".join(
        f"--coverage {folder}/c.info --mutation {folder}/m.json" for folder in (folder_a, folder_b)
    )


MAP = r"--path-map \S+"
MUTATION = r"--mutation \S+mutation.json"
ONE_ROOT = r"--root \S+ --out-dir \S+"


def test_packages_whose_reports_are_in_one_folder(go):
    code, _, printed = go(both("in/a", "in/b"), SOURCES | collected())
    assert code == 2 and "could be any of these files" in printed and "--path-map" not in printed
    advice = options(printed, ONE_ROOT)
    _, states, printed = go(f"--coverage in/a/c.info --mutation in/a/m.json {advice}")
    assert states == {"src/index.js": ["weak"]}
    assert "could be" not in printed and "None of the files" not in printed
    _, states, _ = go(both("packages/a", "packages/b"), collected("packages/a", "packages/b"))
    assert states == {"packages/a/src/index.js": ["weak"], "packages/b/src/index.js": ["uncovered"]}


def test_modules_of_a_java_project(go):
    def reports(one, two):
        return {
            f"{one}/c.xml": JACOCO.format(1), f"{one}/m.xml": PIT.format("SURVIVED"),
            f"{two}/c.xml": JACOCO.format(0), f"{two}/m.xml": PIT.format("KILLED"),
        }

    def command(*folders):
        return " ".join(f"--coverage {f}/c.xml --mutation {f}/m.xml" for f in folders)

    sources = {f"{name}/src/main/java/p/A.java": name for name in ("one", "two")}
    code, _, printed = go(command("in/1", "in/2"), sources | reports("in/1", "in/2"))
    assert code == 2
    _, states, _ = go(f"{command('in/1')} {options(printed, ONE_ROOT)}")
    assert states == {"src/main/java/p/A.java": ["weak"]}
    folders = "one/target/site", "two/target/site"
    code, states, _ = go(command(*folders), reports(*folders))
    assert code == 0 and states == {
        "one/src/main/java/p/A.java": ["weak"], "two/src/main/java/p/A.java": ["uncovered"],
    }


@pytest.mark.parametrize("extra", [{}, {"src/index.js": "root\n"}])
def test_one_package_with_an_unclear_path(go, extra):
    pair = "--coverage in/a/c.info --mutation in/a/m.json"
    code, _, printed = go(pair, SOURCES | collected() | extra)
    assert code == 0 and "warning" in printed and "None of the files" not in printed
    assert "do not exist" not in printed
    _, states, clean = go(f"{pair} {options(printed, ONE_ROOT)}")
    assert states == {"src/index.js": ["weak"]} and "could" not in clean and "wrong" not in clean
    _, states, clean = go(f"{pair} {options(printed, MAP)}")
    assert list(states.values()) == [["weak"]] and "could" not in clean
    _, states, printed = go(both("packages/a", "packages/a"), collected("packages/a"))
    assert list(states) == ["packages/a/src/index.js"] and "could" not in printed


def test_a_path_that_fits_another_file(go):
    """The folder of the report is known, and the file is not there but somewhere else."""
    files = {
        "x.js": "x\n", "lib/y.js": "y\n", "c.info": lcov({"x.js": {1: 1}, "y.js": {1: 1}}),
        "m.json": stryker({"x.js": [], "lib/y.js": [(1, "Survived")]}),
    }
    pair = "--coverage c.info --mutation m.json"
    code, states, printed = go(pair, files)
    assert code == 0 and states["lib/y.js"] == []
    assert go(f"{pair} --min-coverage 1")[0] == 2
    _, states, _ = go(f"{pair} {options(printed, MAP)}")
    assert states == {"lib/y.js": ["weak"], "x.js": ["unjudged"]}
    code, states, _ = go(f"{pair} --min-coverage 1", {"c.info": lcov({"x.js": {1: 1}})})  # It ran again.
    assert code == 0


def test_a_folder_that_has_all_files_and_the_root_that_lacks_some(go):
    files = {
        "src/index.js": "root\n", "a/src/index.js": "a\n", "a/src/only.js": "a\n",
        "c.info": lcov({"src/index.js": {1: 1}, "src/only.js": {1: 1}}), "m.json": M_A,
    }
    pair = "--coverage c.info --mutation m.json"
    _, _, printed = go(pair, files)
    assert "could be one of several files" in printed
    _, states, _ = go(f"{pair} {options(printed, ONE_ROOT)}")
    assert states == {"src/index.js": ["weak"], "src/only.js": ["unjudged"]}


def test_nothing_matches(go):
    files = {
        "c.info": lcov({"/ci/build/src/a.js": {1: 1}, "/ci/build/0.js": {1: 1}}),
        "m.json": stryker({"/app/src/a.js": [(1, "Survived")], "/app/9.js": []}),
    }
    pair = "--coverage c.info --mutation m.json"
    code, _, printed = go(pair, files)
    assert code == 2
    code, states, _ = go(f"{pair} {options(printed, MAP)}")
    assert code == 0 and ["weak"] in states.values()


def test_nothing_matches_and_nothing_could(go):
    files = {"c.info": lcov({"a.js": {1: 1}}), "m.json": stryker({"b.js": []})}
    code, _, printed = go("--coverage c.info --mutation m.json", files)
    assert code == 2 and "--path-map" not in printed and "different projects" in printed
    files = {"c.info": C_A, "m.json": stryker({"index.js": []}), "index.js": "", "src/index.js": ""}
    code, _, printed = go("--coverage c.info --mutation m.json", files)
    assert code == 2 and "--path-map" not in printed.partition("mutov: ")[2]


def test_a_file_that_was_found_is_not_the_one_to_map(go):
    files = {
        "lib/a.js": "x\n", "c.info": lcov({"lib/a.js": {1: 1}}),
        "m.json": stryker({"/x/other/a.js": [(1, "Survived")], "/x/other/b.js": []}),
    }
    pair = "--coverage c.info --mutation m.json"
    code, _, printed = go(pair, files)
    assert code == 2
    code, states, _ = go(f"{pair} {options(printed, MAP)}")
    assert code == 0 and states["lib/a.js"] == ["weak"]


def test_several_files_match_equally_well(go):
    files = {
        "c.info": lcov({"/x/src/index.js": {1: 1}, "/y/src/index.js": {1: 0}}), "m.json": M_A,
        "c1.info": lcov({"/x/src/index.js": {1: 1}}),
    }
    pair = "--coverage c.info --mutation m.json"
    code, _, printed = go(pair, files)
    assert code == 2 and "equally well" in printed
    code, states, _ = go(f"{pair} {options(printed, MAP)}")
    assert code == 0 and states == {"/x/src/index.js": ["weak"], "/y/src/index.js": ["uncovered"]}
    code, _, _ = go("--coverage c1.info --mutation m.json")  # Once per package.
    assert code == 0


def test_mutation_reports_with_different_source(go):
    reports = collected()
    for name, text in (("in/a", "a\n"), ("in/b", "b\n")):
        document = json.loads(reports[f"{name}/m.json"])
        document["files"]["src/index.js"]["source"] = text
        reports[f"{name}/m.json"] = json.dumps(document)
    _, _, printed = go(both("in/a", "in/b"), reports)
    assert "different source code" in printed and "--path-map" not in printed
    _, states, printed = go("--coverage in/a/c.info --mutation in/a/m.json")
    assert states == {"src/index.js": ["weak"]} and "different source" not in printed


def test_cobertura_with_several_source_folders(go):
    def report(*folders):
        sources = "".join(f"<source>{folder}</source>" for folder in folders)
        return (
            f"<coverage line-rate='1'><sources>{sources}</sources><packages><package name='p'><classes>"
            "<class filename='a.py'><lines><line number='1' hits='1'/></lines></class></classes>"
            "</package></packages></coverage>"
        )

    files = {"one/a.py": "1\n", "two/a.py": "2\n", "m.json": stryker({"one/a.py": [(1, "Survived")]})}
    code, _, printed = go("--coverage c.xml --mutation m.json", files | {"c.xml": report("one", "two")})
    assert code == 0 and "one report per source folder" in printed and "--root" not in printed
    assert go("--coverage c.xml --mutation m.json --min-coverage 1")[0] == 2
    code, states, _ = go(
        "--coverage 1.xml --coverage 2.xml --mutation m.json",
        {"1.xml": report("one"), "2.xml": report("two")},
    )
    assert code == 0 and states == {"one/a.py": ["weak"], "two/a.py": ["unjudged"]}


def test_a_root_with_too_many_files(go, monkeypatch):
    monkeypatch.setattr(locate, "MOST_FILES", 3)
    pair = "--coverage in/a/c.info --mutation in/a/m.json"
    _, _, printed = go(pair, SOURCES | collected())
    assert "did not search" in printed
    for extra in ("--root packages/a", "--path-map src=packages/a/src"):
        _, states, printed = go(f"{pair} {extra}")
        assert ["weak"] in states.values() and "did not search" not in printed
        assert "None of the files" not in printed


def test_a_wrong_root(go):
    pair = "--coverage in/a/c.info --mutation in/a/m.json"
    _, _, printed = go(f"{pair} --root packages", {"packages/x": ""} | {"p/src/index.js": ""} | collected())
    assert "None of the files" in printed and "Set --root" in printed
    assert "None of the files" not in go(f"{pair} --root p")[2]


def test_more_than_one_report_in_the_usual_places(go):
    code, _, printed = go("", {
        "a.js": "", "coverage/lcov.info": lcov({"a.js": {1: 1}}), "clover.xml": "",
        "infection.html": "", "reports/mutation/mutation.json": stryker({"a.js": []}),
    })
    first = options(printed, r"--coverage \S+")
    assert code == 2
    code, _, printed = go(first)
    assert code == 2 and go(f"{first} {options(printed, MUTATION)}")[0] == 0


def test_a_report_with_the_wrong_option_or_form(go, tmp_path):
    files = {"a.js": "", "c.info": lcov({"a.js": {1: 1}}), "m.json": stryker({"a.js": []})}
    _, _, printed = go("--coverage m.json --mutation c.info", files)
    assert "use it with --mutation" in printed
    assert "use it with --coverage" in go("--coverage c.info --mutation c.info")[2]
    Path("c.gz").write_bytes(gzip.compress(files["c.info"].encode()))
    assert "Unpack it first" in go("--coverage c.gz --mutation m.json")[2]
    Path("c.gz").write_bytes(gzip.decompress(Path("c.gz").read_bytes()))
    assert go("--coverage c.gz --mutation m.json")[0] == 0
    assert "Name the report file inside it" in go("--coverage . --mutation m.json")[2]
    assert "Name the report file inside it" in go("--coverage c.info --mutation .")[2]


def test_mutmut_without_the_source(go, tmp_path):
    shutil.copytree(REAL / "python", "project")
    folder = "project/mutants-3.5.0"
    pair = f"--coverage project/coverage.lcov --mutation {folder}"
    write({"other/x": ""})
    assert "have no known line" in go(f"{pair} --root other")[2]
    assert "have no known line" not in go(f"{pair} --root project")[2]


def test_an_output_folder_that_is_a_link(go, tmp_path):
    files = {"p/a.js": "", "c.info": lcov({"a.js": {1: 1}}), "m.json": stryker({"a.js": []}), "real/x": ""}
    write(files)
    Path("p/out").symlink_to(tmp_path / "real")
    pair = "--coverage c.info --mutation m.json --root p"
    code, _, printed = go(f"{pair} --out-dir p/out")
    assert code == 2 and "name the real folder" in printed
    assert go(f"{pair} --out-dir real")[0] == 0


@pytest.fixture
def remote(tmp_path, monkeypatch):
    for key, value in {
        "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "GIT_AUTHOR_NAME": "a",
        "GIT_AUTHOR_EMAIL": "a@example.com", "GIT_COMMITTER_NAME": "a",
        "GIT_COMMITTER_EMAIL": "a@example.com", "GIT_ALLOW_PROTOCOL": "file",
    }.items():
        monkeypatch.setenv(key, value)
    folder = tmp_path / "remote"
    folder.mkdir()
    git("init -q -b main", folder)
    (folder / "a.js").write_text("1\n")
    git("add -A", folder)
    git("commit -qm 1", folder)
    git("checkout -qb work", folder)
    (folder / "a.js").write_text("1\n2\n")
    git("commit -qam 2", folder)
    git("checkout -q main", folder)
    (folder / "b.js").write_text("1\n")
    git("add -A", folder)
    git("commit -qm 3", folder)
    return folder


def git(command, folder):
    subprocess.run(["git", *shlex.split(command)], cwd=folder, check=True, capture_output=True)


PAIR = "--coverage c.info --mutation m.json --root copy"
REPORTS = {"c.info": lcov({"a.js": {1: 1, 2: 1}}), "m.json": stryker({"a.js": [(2, "Survived")]})}


@pytest.mark.parametrize("ref", ["origin/main", "main"])
def test_a_branch_that_a_shallow_clone_does_not_have(go, remote, tmp_path, ref):
    git(f"clone -q --depth 1 --branch work file://{remote} copy", tmp_path)
    code, _, printed = go(f"{PAIR} --diff-base {ref}", REPORTS)
    assert code == 2 and "git does not know" in printed
    git(options(printed, r"git fetch origin \S+").removeprefix("git "), tmp_path / "copy")
    base = options(printed, r"--diff-base \S+")
    code, states, printed = go(f"{PAIR} {base}")
    if code:
        assert "git finds no common commit" in printed
        git(options(printed, r"git fetch --unshallow").removeprefix("git "), tmp_path / "copy")
        code, states, printed = go(f"{PAIR} {base}")
    assert code == 0 and states == {"a.js": ["weak"]}


def test_a_commit_that_a_shallow_clone_does_not_have(go, remote, tmp_path):
    git(f"clone -q --depth 1 --branch work file://{remote} copy", tmp_path)
    code, _, printed = go(f"{PAIR} --diff-base HEAD~1", REPORTS)
    assert code == 2 and "git does not know" in printed
    git(options(printed, r"git fetch --unshallow").removeprefix("git "), tmp_path / "copy")
    assert go(f"{PAIR} --diff-base HEAD~1")[1] == {"a.js": ["weak"]}


def test_reports_that_are_only_about_files_unknown_to_git(go, remote, tmp_path):
    git(f"clone -q file://{remote} copy", tmp_path)
    git("checkout -q work", tmp_path / "copy")
    write({"copy/.gitignore": "gen/\n", "copy/gen/a.js": "1\n2\n", "other/x": ""})
    base = "--diff-base origin/main"
    reports = {name: text.replace("a.js", "gen/a.js") for name, text in REPORTS.items()}
    code, _, printed = go(f"{PAIR} {base}", reports)
    assert code == 2 and "without --diff-base" in printed and "--path-map" not in printed
    assert go(PAIR)[1] == {"gen/a.js": ["unjudged", "weak"]}
    pair = PAIR.replace("copy", "other")
    git("init -q -b main", tmp_path / "other")
    git("add -A", tmp_path / "other")
    git("commit -qm 1", tmp_path / "other")
    code, _, printed = go(f"{pair} --diff-base main", REPORTS)
    assert code == 2 and "Set --root" in printed
    shutil.rmtree("copy/gen")
    assert go(f"{PAIR} {base}")[1] == {"a.js": ["weak"]}


def test_the_folder_of_a_submodule_as_root(go, remote, tmp_path):
    (tmp_path / "copy").mkdir()
    git("init -q -b main", tmp_path / "copy")
    git(f"submodule add -q -b work file://{remote} lib", tmp_path / "copy")
    git("commit -qm 1", tmp_path / "copy")
    reports = {name: text.replace("a.js", "lib/a.js") for name, text in REPORTS.items()}
    code, _, printed = go(f"{PAIR} --diff-base main", reports)
    assert code == 2 and "--root to the folder of the submodule" in printed
    code, states, printed = go(f"{PAIR}/lib --diff-base origin/main", REPORTS)
    assert code == 0 and states == {"a.js": ["weak"]}
