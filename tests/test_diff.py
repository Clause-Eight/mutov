import json
import os
import shutil
import subprocess

import pytest

from conftest import lcov, stryker
from mutov.diff import changed_lines, parse
from mutov.merge import merge
from mutov.model import FileCoverage, InputError
from mutov.paths import match

LINES = [f"line {number}" for number in range(1, 11)]


SETTINGS = {
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
    "GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@example.com",
    "GIT_COMMITTER_NAME": "a", "GIT_COMMITTER_EMAIL": "a@example.com",
}


@pytest.fixture(scope="module")
def first_commit(tmp_path_factory):
    """Copying this folder is much faster than starting git five times for each test."""
    root = tmp_path_factory.mktemp("first")
    for name in ("modified.js", "renamed.js", "deleted.js", "same.js", "sub/deep.js"):
        (root / name).parent.mkdir(exist_ok=True)
        (root / name).write_text("".join(f"{name} {line}\n" for line in LINES))
    for command in ("init -q -b main", "add -A", "commit -qm x", "checkout -qb work"):
        subprocess.run(
            ["git", *command.split()], cwd=root, check=True, capture_output=True,
            env=os.environ | SETTINGS,
        )
    return root


@pytest.fixture
def repo(tmp_path, monkeypatch, first_commit):
    """A repository whose branch "work" leaves "main" after the first commit."""
    root = tmp_path / "root"
    shutil.copytree(first_commit, root)
    for key, value in SETTINGS.items():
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

    return Repo()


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
    assert result.code == 0 and "'gone.js', so their changed lines are unknown" in result.err
    result = run(lcov({"gone.js": {1: 1}}), stryker({"gone.js": []}), "--diff-base", "main")
    assert result.code == 2 and "are unknown" in result.err


def test_the_result_names_the_base_and_the_changed_lines():
    coverage = {"a": FileCoverage({1: 1, 2: 0}, {(1, "", "0"): 1, (2, "", "0"): 0})}
    result = merge(coverage, {}, match(coverage, {}), base="main", changed={"a": {2}, "b": {1}})
    assert (result.base, result.changed) == ("main", {"a": {2}, "b": {1}})
    assert (result.totals.coverable_lines, result.totals.branches) == (1, 1)


def survivor(repo, run, path, *lines, base="main"):
    """Runs mutov on one survivor per line, and allows no weak lines."""
    return run(
        lcov({path: {line: 1 for line in range(1, 11)}}),
        stryker({path: [(line, "Survived") for line in lines]}),
        "--diff-base", base, "--max-weak-lines", "0",
    )


def test_source_that_git_takes_for_binary(repo, run):
    names = {"modified.js": "-diff", "renamed.js": "binary", "same.js": "diff=other", "sub/deep.js": "text"}
    repo.write(".gitattributes", [f"{name} {kind}" for name, kind in names.items()])
    for name in names:
        repo.write(name, [f"{name} line 1", "new\0" if name == "sub/deep.js" else "new"])
    found = changed_lines(repo.path, "main")
    assert [found[name] for name in names] == [{2}] * 4
    assert survivor(repo, run, "modified.js", 2).code == 1


def test_files_that_git_does_not_track_get_a_warning(repo, run):
    repo.write(".gitignore", ["gen/"])
    repo.write("gen/a.js", ["a"])
    repo.commit()
    result = run(
        lcov({"same.js": {1: 1}, "gen/a.js": {1: 1}}), stryker({"same.js": []}), "--diff-base", "main"
    )
    assert result.code == 0 and "'gen/a.js'" in result.err and "unknown" in result.err
    assert survivor(repo, run, "gen/a.js", 1).code == 2


def test_changes_in_a_submodule_are_unknown(repo, run, tmp_path):
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", str(repo.path), str(other)], check=True, capture_output=True)
    repo.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(other), "lib")
    repo.commit()
    result = run(
        lcov({"lib/same.js": {1: 1}, "same.js": {1: 1}}), stryker({"same.js": []}),
        "--diff-base", "main",
    )
    assert "'lib/same.js'" in result.err and "unknown" in result.err


def test_changes_that_git_was_told_to_overlook(repo, run):
    repo.git("update-index", "--assume-unchanged", "same.js")
    repo.write("same.js", ["changed"])
    assert survivor(repo, run, "same.js", 1).code == 2


def test_a_link_to_a_changed_file(repo, run):
    (repo.path / "link.js").symlink_to("modified.js")
    repo.commit()
    repo.git("branch", "-f", "main")
    repo.write("modified.js", ["changed"])
    result = survivor(repo, run, "link.js", 1)
    assert result.code == 1


def test_git_settings_of_a_hook_do_not_matter(repo, monkeypatch):
    repo.write("sub/deep.js", ["changed", *[f"sub/deep.js {line}" for line in LINES[1:]]])
    monkeypatch.setenv("GIT_DIR", str(repo.path / ".git"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(repo.path / "none"))
    assert changed_lines(repo.path / "sub", "main") == {"deep.js": {1}}


def test_missed_changes_that_start_on_an_unchanged_line(repo, run):
    text = [f"same.js {line}" for line in LINES]
    repo.write("same.js", [*text[:2], "changed", *text[3:]])
    document = json.loads(stryker({"same.js": [(1, "Survived"), (2, "Survived"), (1, "Killed")]}))
    for mutant in document["files"]["same.js"]["mutants"]:
        mutant["location"]["end"]["line"] = 4
    result = run(lcov({"same.js": {1: 1, 2: 1, 3: 1}}), json.dumps(document), "--diff-base", "main")
    assert result.report["totals"]["survived"] == 0
    assert result.report["diff"] == {
        "base": "main", "changed_files": 1, "changed_files_in_reports": 1,
        "missed_changes_starting_on_unchanged_lines": 2,
    }
    assert "2 missed changes" in result.out and "unchanged line" in result.out


def test_json_without_a_base(run):
    assert run(lcov({"a": {1: 1}}), stryker({"a": []})).report["diff"] is None
