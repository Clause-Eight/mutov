import os
import subprocess

import pytest

from conftest import lcov, stryker
from mutov.diff import changed_lines, parse
from mutov.merge import merge
from mutov.model import FileCoverage, InputError
from mutov.paths import match

LINES = [f"line {number}" for number in range(1, 11)]


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A repository whose branch "work" leaves "main" after the first commit."""
    root = tmp_path / "root"
    root.mkdir()
    for key, value in {
        "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
        "GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@example.com",
        "GIT_COMMITTER_NAME": "a", "GIT_COMMITTER_EMAIL": "a@example.com",
    }.items():
        monkeypatch.setenv(key, value)

    class Repo:
        path = root

        def git(self, *arguments):
            subprocess.run(["git", *arguments], cwd=root, check=True, capture_output=True)

        def write(self, name, lines):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text("\n".join(lines) + "\n")

        def commit(self):
            self.git("add", "-A")
            self.git("commit", "-qm", "x")

    repo = Repo()
    repo.git("init", "-q", "-b", "main")
    for name in ("modified.js", "renamed.js", "deleted.js", "same.js", "sub/deep.js"):
        repo.write(name, [f"{name} {line}" for line in LINES])
    repo.commit()
    repo.git("checkout", "-qb", "work")
    return repo


def test_added_modified_renamed_and_deleted(repo):
    text = [f"modified.js {line}" for line in LINES]
    repo.write("modified.js", [*text[:2], "new", *text[2:7], "++ b/evil.js", "@@ -1 +1 @@"])
    repo.git("mv", "renamed.js", "moved.js")
    text = [f"renamed.js {line}" for line in LINES]
    repo.write("moved.js", [text[0], "changed", *text[2:]])
    (repo.path / "deleted.js").unlink()
    repo.write("added ă \"x\".js", ["a", "b"])
    repo.commit()
    assert changed_lines(repo.path, "main") == {
        "modified.js": {3, 9, 10}, "moved.js": {2}, "added ă \"x\".js": {1, 2},
    }


def test_since_the_merge_base_and_with_uncommitted_work(repo):
    repo.write("same.js", ["work", *LINES])
    repo.commit()
    repo.git("checkout", "-q", "main")
    repo.write("sub/deep.js", ["main"])
    repo.commit()
    repo.git("checkout", "-q", "work")
    repo.write("untracked.js", ["a"])
    repo.write("modified.js", ["not committed"])
    assert set(changed_lines(repo.path, "main")) == {"same.js", "modified.js", "untracked.js"}


def test_paths_start_at_the_root(repo):
    repo.write("sub/deep.js", ["x"])
    repo.write("same.js", ["x"])
    repo.commit()
    assert changed_lines(repo.path / "sub", "main") == {"deep.js": {1}}


def test_personal_git_settings_do_not_matter(repo):
    for key, value in (("diff.noprefix", "true"), ("diff.mnemonicPrefix", "true"),
                       ("diff.external", "false"), ("color.ui", "always"), ("diff.context", "5"),
                       ("diff.interHunkContext", "9")):
        repo.git("config", key, value)
    repo.write("same.js", ["x"])
    assert changed_lines(repo.path, "main") == {"same.js": {1}}


@pytest.mark.parametrize("ref", ["--output=x", "-x", "", "nowhere", "main^{tree}", "a\0b"])
def test_bad_refs(repo, ref):
    with pytest.raises(InputError):
        changed_lines(repo.path, ref)
    assert not (repo.path / "x").exists()


def test_no_repository_and_no_common_commit(repo, tmp_path):
    (tmp_path / "plain").mkdir()
    with pytest.raises(InputError, match="needs a git repository"):
        changed_lines(tmp_path / "plain", "main")
    repo.git("checkout", "-q", "--orphan", "other")
    repo.write("other.js", ["x"])
    repo.commit()
    with pytest.raises(InputError, match="fetch-depth: 0"):
        changed_lines(repo.path, "main")


def test_parse_reads_quoted_names():
    diff = b'+++ "b/a\\303\\251\\t\\"x\\\\.js"\n@@ -0,0 +1 @@\n+a\n+++ /dev/null\n@@ -1 +0,0 @@\n-a\n'
    assert parse(diff) == {'aé\t"x\\.js': {1}}


def test_command_looks_at_changed_lines_only(repo, run):
    text = [f"modified.js {line}" for line in LINES]
    repo.write("modified.js", ["x", *text[1:]])
    repo.commit()
    coverage = lcov({"modified.js": {1: 1, 2: 0}, "same.js": {1: 0}})
    mutation = stryker({"modified.js": [(1, "Survived"), (2, "NoCoverage")], "same.js": []})
    mutation = mutation.replace('"source": "", ', "")
    result = run(
        coverage, mutation, "--diff-base", "main", "--min-coverage", "100", "--max-weak-lines", "0"
    )
    assert result.code == 1 and "weak" in result.err and "Line coverage is" not in result.err
    assert "Changed since main: 1 files, 1 of them in the reports" in result.out
    assert [file["path"] for file in result.report["files"]] == ["modified.js"]
    assert result.report["totals"]["coverable_lines"] == 1
    assert result.report["totals"]["undetected"] == 1


def test_nothing_changed_is_not_a_score(repo, run):
    result = run(lcov({"same.js": {1: 1}}), stryker({"same.js": [(1, "Killed")]}), "--diff-base", "main")
    assert result.code == 0 and result.report["totals"]["line_coverage"] is None


def test_paths_that_git_does_not_know(repo, run):
    coverage = lcov({"/x/same.js": {1: 1}, "/x/gone.js": {1: 1}})
    result = run(coverage, stryker({"gone.js": []}), "--diff-base", "main")
    assert result.code == 0 and "1 files of the reports are not below --root" in result.err
    result = run(lcov({"gone.js": {1: 1}}), stryker({"gone.js": []}), "--diff-base", "main")
    assert result.code == 2 and "not below --root" in result.err


def test_the_result_names_the_base_and_the_changed_lines():
    coverage = {"a": FileCoverage({1: 1, 2: 0}, {(1, "", "0"): 1, (2, "", "0"): 0})}
    result = merge(coverage, {}, match(coverage, {}), base="main", changed={"a": {2}, "b": {1}})
    assert (result.base, result.changed) == ("main", {"a": {2}, "b": {1}})
    assert (result.totals.coverable_lines, result.totals.branches) == (1, 1)
