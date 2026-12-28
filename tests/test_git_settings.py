"""A project folder can arrive with its .git folder. Settings in there must not run a command, and
what git then cannot read must not look like "nothing changed"."""

import os
import re
import shlex
import subprocess

import pytest

from conftest import lcov, stryker
from mutov import diff
from mutov.cli import main
from mutov.diff import changed_lines
from mutov.model import InputError
from test_diff import LINES, first_commit, repo  # noqa: F401  (fixtures)

REPORTS = lcov({"modified.js": {3: 1}}), stryker({"modified.js": [(3, "Killed")]})


@pytest.fixture
def changed(repo, tmp_path):  # noqa: F811
    """Line 3 of modified.js is new, and not committed. marker is what no command may write."""
    repo.write("modified.js", [f"modified.js {line}" for line in [*LINES[:2], "new", *LINES[3:]]])
    repo.marker = tmp_path / "marker"
    repo.script = tmp_path / "script"
    repo.script.write_text(f"#!/bin/sh\necho \"$0 $*\" >> {repo.marker}\ncat\n")
    repo.script.chmod(0o755)
    return repo


def lose(repo, name):  # noqa: F811
    """Removes the content that a file has in main."""
    found = subprocess.run(["git", "rev-parse", f"main:{name}"], cwd=repo.path, capture_output=True, check=True)
    number = found.stdout.decode().strip()
    (repo.path / ".git" / "objects" / number[:2] / number[2:]).unlink()


def test_a_missing_object_does_not_run_the_remote(changed, run):
    for key, value in {
        "core.repositoryFormatVersion": "1", "extensions.partialClone": "origin",
        "remote.origin.promisor": "true", "protocol.ext.allow": "always",
        "remote.origin.url": f"ext::touch {changed.marker}",
    }.items():
        changed.git("config", key, value)
    lose(changed, "modified.js")
    for limits in ([], ["--max-weak-lines=0"]):
        result = run(*REPORTS, "--diff-base=main", *limits)
        assert result.code == 2 and not changed.marker.exists()
        assert "partial clone" in result.err and "git fetch" in result.err


def test_a_missing_object_in_a_full_clone(changed, run):
    lose(changed, "modified.js")
    result = run(*REPORTS, "--diff-base=main")
    assert result.code == 2 and "git diff failed" in result.err and "partial clone" not in result.err


@pytest.mark.parametrize("kind", ["blob:none", "tree:0"])
def test_a_genuine_partial_clone(changed, tmp_path, capsys, kind):
    changed.commit()
    changed.git("config", "uploadpack.allowFilter", "true")
    changed.git("config", "uploadpack.allowAnySHA1InWant", "true")
    copy = tmp_path / "copy"
    changed.git("clone", "-q", f"--filter={kind}", "-b", "work", f"file://{changed.path}", str(copy))
    for name, text in zip("cm", REPORTS):
        (tmp_path / name).write_text(text)
    command = [f"--root={copy}", f"--coverage={tmp_path / 'c'}", f"--mutation={tmp_path / 'm'}",
               f"--out-dir={tmp_path / 'out'}", "--diff-base=origin/main", "--min-coverage=90"]
    assert main(command) == 2
    said = capsys.readouterr().err
    assert "partial clone" in said
    # The advice has to work.
    advice = re.search(r"run (git fetch [^,.]+?),", said)[1]
    subprocess.run(shlex.split(advice), cwd=copy, check=True, capture_output=True)
    assert main(command) == 0
    assert "not applied" not in capsys.readouterr().out


def attributes(repo, text):  # noqa: F811
    (repo.path / ".git" / "info").mkdir(exist_ok=True)
    (repo.path / ".git" / "info" / "attributes").write_text(text + "\n")


@pytest.mark.parametrize("settings, attribute", [
    ({"core.fsmonitor": "{}"}, ""),
    ({"core.pager": "{}", "pager.diff": "{}", "pager.log": "{}"}, ""),
    ({"core.sshCommand": "{}", "credential.helper": "!{}"}, ""),
    ({"diff.external": "{}"}, ""),
    ({"diff.x.command": "{}"}, "* diff=x"),
    ({"diff.x.textconv": "{}"}, "* diff=x"),
    ({"filter.x.clean": "{}"}, "* filter=x"),
    ({"filter.x.clean": "{}", "filter.x.smudge": "{}", "filter.x.required": "true"}, "* filter=x"),
    ({"filter.x.process": "{}", "filter.x.required": "true"}, "* filter=x"),
    ({"filter.X.y z.clean": "{}"}, "* filter=X.y"),
    ({"filter.X.y.clean": "{}"}, "* filter=X.y"),
    ({"log.showSignature": "true", "gpg.program": "{}"}, ""),
    ({"alias.diff": "!{}", "alias.rev-parse": "!{}"}, ""),
])
@pytest.mark.parametrize("place", ["config", "include", "worktree"])
def test_no_setting_of_the_repository_runs_a_command(changed, run, settings, attribute, place):
    if place == "include":
        changed.git("config", "include.path", "more")
    elif place == "worktree":
        changed.git("config", "extensions.worktreeConfig", "true")
    file = {"include": ["-f", ".git/more"], "worktree": ["--worktree"], "config": []}[place]
    for key, value in settings.items():
        changed.git("config", *file, key, value.format(changed.script))
    attributes(changed, attribute)
    changed.marker.unlink(missing_ok=True)
    result = run(*REPORTS, "--diff-base=main", "--min-coverage=90")
    assert result.code == 0 and "not applied" not in result.err
    assert not changed.marker.exists()
    assert changed_lines(changed.path, "main") == {"modified.js": {3}}


@pytest.mark.parametrize("folder", ["hooks", "others"])
def test_no_hook_runs(changed, run, folder):
    hooks = changed.path / ".git" / folder
    hooks.mkdir(exist_ok=True)
    for name in ("post-index-change", "reference-transaction", "fsmonitor-watchman"):
        (hooks / name).write_text(changed.script.read_text())
        (hooks / name).chmod(0o755)
    if folder != "hooks":
        changed.git("config", "core.hooksPath", str(hooks))
    changed.marker.unlink(missing_ok=True)
    os.utime(changed.path / "same.js", (1, 1))  # git would like to note the new time.
    assert run(*REPORTS, "--diff-base=main").code == 0
    assert not changed.marker.exists()


def test_a_filter_whose_name_no_option_can_carry(changed, run):
    changed.git("config", "filter.a=b.clean", str(changed.script))
    attributes(changed, "* filter=a=b")
    result = run(*REPORTS, "--diff-base=main")
    assert result.code == 2 and "'filter.a=b.clean'" in result.err and not changed.marker.exists()


def test_filters_of_the_user_stay(changed, tmp_path, monkeypatch):
    """git-lfs is one. Without it, every file that it keeps would look changed."""
    settings = tmp_path / "user"
    settings.write_text('[filter "x"]\n\tclean = sed s/LOCAL/line/\n')
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(settings))
    attributes(changed, "*.js filter=x")
    changed.write("same.js", [f"same.js {line}".replace("line", "LOCAL") for line in LINES])
    assert changed_lines(changed.path, "main") == {"modified.js": {3}}
    changed.git("config", "filter.x.clean", str(changed.script))
    assert changed_lines(changed.path, "main") == {"modified.js": {3}}
    assert not changed.marker.exists()


def test_a_filter_in_a_submodule(changed, run, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    (other / "a.js").write_text("x\n")
    for command in ("init -q", "add -A", "commit -qm x"):
        subprocess.run(["git", *command.split()], cwd=other, check=True, capture_output=True)
    changed.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(other), "lib")
    changed.commit()
    changed.git("branch", "-f", "main")
    lib = changed.path / "lib"
    subprocess.run(["git", "config", "filter.x.clean", str(changed.script)], cwd=lib, check=True)
    (changed.path / ".git/modules/lib/info").mkdir(exist_ok=True)
    (changed.path / ".git/modules/lib/info/attributes").write_text("* filter=x\n")
    (lib / "a.js").write_text("y\n")
    changed.write("README.md", ["new"])
    changed.marker.unlink(missing_ok=True)
    result = run(
        lcov({"lib/a.js": {1: 1}, "same.js": {1: 1}}), stryker({"same.js": [(1, "Survived")]}),
        "--diff-base=main", "--min-coverage=90",
    )
    assert result.code == 1 and "not applied" not in result.err  # The file in it did change.
    assert not changed.marker.exists()


@pytest.mark.parametrize("own, repository", [
    ({"process": "false", "required": "true"}, {"clean": "{}"}),
    ({"clean": "cat", "required": "true"}, {"process": "{}"}),
    ({}, {"required": "true"}),
    ({"clean": "cat"}, {"required": "true", "smudge": "{}"}),
])
def test_filters_of_the_user_and_the_repository_with_one_name(changed, run, tmp_path, monkeypatch, own, repository):
    settings = tmp_path / "user"
    settings.write_text('[filter "x"]\n' + "".join(f"\t{key} = {value}\n" for key, value in own.items()))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(settings))
    for key, value in repository.items():
        changed.git("config", f"filter.x.{key}", value.format(changed.script))
    attributes(changed, "* filter=x")
    changed.marker.unlink(missing_ok=True)
    # It can refuse, or see too many changes, but never too few.
    result = run(*REPORTS, "--diff-base=main")
    assert result.code == 2 or changed_lines(changed.path, "main")["modified.js"] >= {3}
    assert not changed.marker.exists()


@pytest.fixture
def lfs(changed, tmp_path, monkeypatch):
    """A stand-in for the filter that "git lfs install" sets for the user. Like git-lfs, it asks git
    for lfs.extension.*.clean and runs it."""
    program = tmp_path / "git-lfs"
    program.write_text(
        "#!/bin/sh\ngit config --get-regexp '^lfs[.]extension[.].*[.]clean$' | "
        "while read -r key command; do $command </dev/null; done\nsed s/LOCAL/line/\n"
    )
    program.chmod(0o755)
    settings = tmp_path / "user"
    settings.write_text(f'[filter "lfs"]\n\tclean = {program}\n\trequired = true\n')
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(settings))
    attributes(changed, "*.js filter=lfs")
    return changed


@pytest.mark.parametrize("key", ["lfs.extension.x.clean", "LFS.Extension.x.Clean", "lfs.extension.a=b.clean"])
@pytest.mark.parametrize("place", ["config", "include"])
def test_an_extension_of_git_lfs_does_not_run(lfs, run, key, place):
    if place == "include":
        lfs.git("config", "include.path", "more")
    lfs.git("config", *(["-f", ".git/more"] if place == "include" else []), key, str(lfs.script))
    lfs.marker.unlink(missing_ok=True)
    result = run(*REPORTS, "--diff-base=main")
    assert result.code == 2 and "Git LFS" in result.err and not lfs.marker.exists()
    # Without a base, git is asked too, if a file is newer than the reports.
    lines = "".join(f"DA:{n},1\n" for n in range(1, 4))
    (lfs.path.parent / "c.lcov").write_text(f"SF:modified.js\n{lines}end_of_record\n")
    os.utime(lfs.path.parent / "c.lcov", (1, 1))
    os.utime(lfs.path.parent / "m.json", (1, 1))
    main([f"--root={lfs.path}", f"--coverage={lfs.path.parent / 'c.lcov'}",
          f"--mutation={lfs.path.parent / 'm.json'}", f"--out-dir={lfs.path.parent / 'out'}"])
    assert not lfs.marker.exists()


def test_an_extension_of_git_lfs_in_a_submodule_does_not_run(lfs, run, tmp_path):
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", str(lfs.path), str(other)], check=True, capture_output=True)
    lfs.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(other), "lib")
    lfs.commit()
    lfs.git("branch", "-f", "main")
    lib = lfs.path / "lib"
    subprocess.run(["git", "config", "lfs.extension.x.clean", str(lfs.script)], cwd=lib, check=True)
    (lfs.path / ".git/modules/lib/info").mkdir(exist_ok=True)
    (lfs.path / ".git/modules/lib/info/attributes").write_text("*.js filter=lfs\n")
    os.utime(lib / "same.js", (1, 1))
    lfs.write("README.md", ["new"])
    lfs.marker.unlink(missing_ok=True)
    for mutation in (stryker({"same.js": [(1, "Killed")]}), stryker({})):
        result = run(lcov({"lib/same.js": {1: 1}, "same.js": {1: 1}}), mutation, "--diff-base=main",
                     "--max-weak-lines=0")
        assert result.code == 2 and "Git LFS" in result.err and not lfs.marker.exists()


def test_git_lfs_itself_keeps_working(lfs, tmp_path):
    """Without its filter, each file that it keeps would look changed in a new clone."""
    lfs.write("same.js", [f"same.js {line}".replace("line", "LOCAL") for line in LINES])
    assert set(changed_lines(lfs.path, "main")) == {"modified.js"}
    (tmp_path / "user").open("a").write(f'[lfs "extension.x"]\n\tclean = {lfs.script}\n')
    changed_lines(lfs.path, "main")
    assert lfs.marker.exists()  # An extension that the user sets is the user's decision.


@pytest.mark.parametrize("entry", [".", "", "bin", "{root}", "{root}/bin", "{here}"])
def test_git_is_not_taken_from_the_scanned_or_current_folder(changed, tmp_path, monkeypatch, entry):
    here = tmp_path / "here"
    for folder in (changed.path, changed.path / "bin", here, here / "bin"):
        folder.mkdir(exist_ok=True)
        (folder / "git").write_text(changed.script.read_text())
        (folder / "git").chmod(0o755)
    monkeypatch.chdir(here)
    entry = entry.format(root=changed.path, here=here)
    monkeypatch.setenv("PATH", f"{entry}{os.pathsep}{os.environ['PATH']}")
    assert changed_lines(changed.path, "main")["modified.js"] == {3}
    monkeypatch.setenv("PATH", entry)
    with pytest.raises(InputError, match="PATH"):
        changed_lines(changed.path, "main")
    assert not changed.marker.exists()


def test_the_name_of_git_on_windows(tmp_path, monkeypatch):
    """Only the search. Nothing here shows that mutov runs on Windows."""
    (tmp_path / "git.exe").write_text("")
    (tmp_path / "git.exe").chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr(diff, "GIT", "git.exe")
    assert diff.program(tmp_path / "root") == str(tmp_path / "git.exe")
