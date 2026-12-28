"""Reports without source: only the time of a file can show an edit that moves no line. Checkouts
and downloads change times too, and must not cause a warning."""

import os
import shutil

import pytest

from conftest import lcov, stryker
from mutov.cli import main
from test_added_files import pit
from test_diff import SETTINGS
from test_out_of_date import git

PLUS = "class A {\n  int f(int x) {\n    return x + 1;\n  }\n}\n"
MINUS = PLUS.replace("+", "-")
SAID = "modified after the reports were written"
BEFORE, CHECKOUT, REPORTS, LATER = 1_700_000_000, 1_700_001_000, 1_700_002_000, 1_700_003_000


@pytest.fixture
def java(tmp_path, monkeypatch, capsys):
    """A repository with a commit, and reports that were made from it."""
    for key, value in SETTINGS.items():
        monkeypatch.setenv(key, value)

    class Java:
        root = tmp_path / "root"
        source = root / "p" / "A.java"
        reports = [tmp_path / "c.info", tmp_path / "m.xml"]

        def write(self, text, when, name="p/A.java"):
            file = self.root / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text)
            os.utime(file, (when, when))

        def commit(self, when):
            monkeypatch.setenv("GIT_COMMITTER_DATE", f"@{when} +0000")
            git(self.root, "add", "-A")
            git(self.root, "commit", "-qm", "x")

        def report(self, coverage, mutation, when=REPORTS):
            for file, text in zip(self.reports, (coverage, mutation)):
                file.write_text(text)
                os.utime(file, (when, when))

        def run(self, *arguments):
            code = main([
                f"--root={self.root}", f"--out-dir={tmp_path / 'out'}", "--format=json",
                f"--coverage={self.reports[0]}", f"--mutation={self.reports[1]}", *arguments,
            ])
            assert code == 0
            return capsys.readouterr().err + (tmp_path / "out" / "mutov.json").read_text()

    java = Java()
    java.root.mkdir()
    git(java.root, "init", "-q", "-b", "main")
    java.write(PLUS, BEFORE)
    java.write(PLUS, BEFORE, "p/B.java")
    java.commit(BEFORE)
    git(java.root, "checkout", "-qb", "work")
    java.report(
        lcov({"p/A.java": {3: 1}, "p/B.java": {3: 1}}),
        pit({"p/A.java": [(3, "Killed")], "p/B.java": [(3, "Killed")]}),
    )
    return java


@pytest.mark.parametrize("arguments", [[], ["--diff-base=main"], ["--max-weak-lines=0", "--diff-base=main"]])
@pytest.mark.parametrize("is_committed", [False, True])
def test_an_edit_that_moves_no_line(java, arguments, is_committed):
    java.write(MINUS, LATER)
    if is_committed:
        java.commit(LATER)
    said = java.run(*arguments)
    assert SAID in said and "'p/A.java'" in said and "p/B.java'" not in said
    assert "Run your tests and the mutation tool again." in said


def test_a_new_file(java):
    java.write(PLUS, CHECKOUT, "p/New.java")
    java.report(lcov({"p/New.java": {3: 1}}), pit({"p/New.java": [(3, "Killed")]}))
    assert SAID not in java.run()
    java.write(MINUS, LATER, "p/New.java")
    assert SAID in java.run()


def test_a_merge_after_the_reports(java, monkeypatch):
    git(java.root, "checkout", "-q", "main")
    java.write(MINUS, CHECKOUT)
    java.commit(CHECKOUT)
    git(java.root, "checkout", "-q", "work")
    java.write("x", CHECKOUT, "README.md")
    java.commit(CHECKOUT)
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"@{LATER} +0000")
    git(java.root, "merge", "-q", "--no-edit", "main")
    said = java.run()
    assert SAID in said and "'p/A.java'" in said and "p/B.java'" not in said


def test_with_a_base_only_changed_files_count(java):
    java.write(MINUS, LATER)
    java.commit(LATER)
    git(java.root, "checkout", "-q", "main")
    git(java.root, "merge", "-q", "work")
    os.utime(java.source, (LATER, LATER))
    assert SAID in java.run() and SAID not in java.run("--diff-base=main")


@pytest.mark.parametrize("base", [[], ["--diff-base=main"]])
@pytest.mark.parametrize("checkout, reports", [
    (CHECKOUT, REPORTS),  # The tools run after the checkout, or the download sets new times.
    (LATER, REPORTS),  # GitLab, Jenkins and caches keep the times of an earlier job's reports.
    (REPORTS, REPORTS),
])
def test_ci_gives_no_false_warning(java, base, checkout, reports):
    java.write(MINUS, CHECKOUT)
    java.commit(BEFORE + 500)
    java.report(*(file.read_text() for file in java.reports), when=reports)
    # The runner can keep its folder, so that a checkout writes only what changed.
    for files in ([java.source], [java.source, java.root / "p" / "B.java"]):
        for file in files:
            os.utime(file, (checkout, checkout))
        assert SAID not in java.run(*base)


def test_a_shallow_clone_gives_no_false_warning(java, tmp_path):
    java.write(MINUS, CHECKOUT)
    java.commit(BEFORE + 500)
    git(tmp_path, "clone", "-q", "--depth=1", f"file://{java.root}", "clone")
    java.root = tmp_path / "clone"
    assert SAID not in java.run()


def test_files_that_git_ignores_are_left_out(java):
    """A build makes them again in each job."""
    java.write("p/Made.java\n", BEFORE, ".gitignore")
    java.write(PLUS, LATER, "p/Made.java")
    java.report(lcov({"p/Made.java": {3: 1}}), pit({"p/Made.java": [(3, "Killed")]}))
    assert SAID not in java.run()


def test_without_a_repository_the_time_decides(java):
    java.write(MINUS, LATER)
    shutil.rmtree(java.root / ".git")
    said = java.run()
    assert SAID in said and "'p/A.java'" in said and "p/B.java'" not in said


def test_a_repository_that_git_cannot_read_proves_nothing(java, monkeypatch, tmp_path):
    java.write(MINUS, LATER)
    monkeypatch.setenv("PATH", str(tmp_path))  # Such as a container without git.
    assert SAID not in java.run()


def test_only_the_reports_without_source_need_the_time(java):
    java.write(MINUS, LATER)
    document = stryker({"p/A.java": [(3, "Killed")]})
    for source, is_said in ((MINUS, False), ("", True)):
        java.report(
            lcov({"p/A.java": {3: 1}}),
            document.replace('"source": ""', '"source": ' + repr(source).replace("'", '"')),
        )
        assert (SAID in java.run()) == is_said


def test_a_file_that_only_coverage_has(java):
    java.write(MINUS, LATER)
    java.report(lcov({"p/A.java": {3: 1}, "p/B.java": {3: 1}}), pit({"p/B.java": [(3, "Killed")]}))
    assert SAID in java.run()


def test_the_oldest_report_of_a_file_counts(java, tmp_path):
    java.write(MINUS, LATER)
    java.commit(LATER)
    new = tmp_path / "new.xml"
    new.write_text(java.reports[1].read_text())
    java.report(*(file.read_text() for file in java.reports))
    assert SAID in java.run(f"--mutation={new}", f"--coverage={java.reports[0]}")
