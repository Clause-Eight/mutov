"""The lines that changed since the merge base with another branch.

Security: git gets a list of arguments, never a shell command. A ref cannot be an option. Settings
of the repository that would make git run other programs are off.
"""

import os
import re
import subprocess
from collections.abc import Collection
from pathlib import Path

from mutov.model import InputError
from mutov.paths import on_disk, one_form

# A git hook has these. They would make git look at another folder than the root.
FROM_HOOK = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX", "GIT_COMMON_DIR", "GIT_DIFF_OPTS")
BRANCH = re.compile(r"[\w./-]+")
COMMIT = re.compile(r"[0-9a-f]{7,64}|HEAD")
HUNK = re.compile(rb"@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
ESCAPED = re.compile(rb'\\([0-7]{3}|.)', re.S)
LETTERS = {b"n": b"\n", b"t": b"\t", b"r": b"\r", b"a": b"\a", b"b": b"\b", b"f": b"\f", b"v": b"\v"}


def changed_lines(root: Path, ref: str) -> dict[str, set[int]]:
    """Added and modified lines by path below the root, with uncommitted and untracked files."""
    if not ref or ref.startswith("-") or "\0" in ref:
        raise InputError(f"--diff-base {ref!r} is not a branch, tag or commit.")
    if _git(root, "rev-parse", "--is-inside-work-tree").returncode:
        raise InputError(f"--diff-base needs a git repository, and {str(root)!r} is not in one.")
    known = _git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}")
    if known.returncode:
        raise InputError(
            f"git does not know {ref!r}. {_how_to_fetch(ref)} In GitHub Actions, set "
            "fetch-depth: 0 in actions/checkout."
        )
    base = _git(root, "merge-base", known.stdout.decode().strip(), "HEAD")
    if base.returncode:
        raise InputError(
            f"git finds no common commit of {ref!r} and HEAD. If this is a shallow clone, fetch "
            "the full history: git fetch --unshallow, or fetch-depth: 0 in actions/checkout."
        )
    diff = _checked(
        # --text: a line in .gitattributes must not hide changes by calling source code binary.
        root, "diff", "--text", "--unified=0", "--no-color", "--no-ext-diff", "--no-textconv",
        "--find-renames", "--ignore-submodules", "--relative", "--src-prefix=a/", "--dst-prefix=b/",
        "--output-indicator-new=+", "--output-indicator-old=-", "--inter-hunk-context=0",
        base.stdout.decode().strip(), "--", ".",
    )
    changed = parse(diff)
    untracked = _checked(root, "ls-files", "--others", "--exclude-standard", "-z", "--", ".")
    for name in untracked.split(b"\0"):
        file = root / name.decode("utf-8", "replace")
        if name and file.is_file() and not file.is_symlink():
            changed[_text(name)] = set(range(1, file.read_bytes().count(b"\n") + 2))
    return changed


def names_of_changed(root: Path, ref: str) -> set[str]:
    """All files that changed since the merge base, also those without a new line: deleted,
    renamed and mode changes."""
    base = _checked(root, "merge-base", f"{ref}^{{commit}}", "HEAD").decode().strip()
    listed = _checked(
        root, "diff", "--name-only", "-z", "--no-renames", "--no-ext-diff", "--relative",
        "--ignore-submodules", base, "--", ".",
    )
    return {_text(name) for name in listed.split(b"\0") if name}


def added_files(root: Path, ref: str) -> set[str]:
    """Files that the merge base does not have, also untracked ones."""
    base = _checked(root, "merge-base", f"{ref}^{{commit}}", "HEAD").decode().strip()
    listed = _checked(
        root, "diff", "--name-only", "-z", "--no-renames", "--diff-filter=A", "--no-ext-diff",
        "--relative", "--ignore-submodules", base, "--", ".",
    ) + _checked(root, "ls-files", "--others", "--exclude-standard", "-z", "--", ".")
    return {_text(name) for name in listed.split(b"\0") if name}


def hidden_changes(root: Path, ref: str, paths: Collection[str]) -> bool:
    """Whether a file of these can have changes since the merge base that git does not show line
    by line: it is in a submodule that changed, or marked as unchanged."""
    base = _checked(root, "merge-base", f"{ref}^{{commit}}", "HEAD").decode().strip()
    raw = _checked(
        root, "diff", "--raw", "-z", "--no-renames", "--no-ext-diff", "--relative",
        "--ignore-submodules=none", base, "--", ".",
    ).split(b"\0")
    # Each change is two entries: ":old-mode new-mode ..." and the path.
    modules = [
        _text(name) for about, name in zip(raw[::2], raw[1::2])
        if b"160000" in about.lstrip(b":").split()[:2]
    ]
    listed = _checked(root, "ls-files", "-v", "-z", "--cached", "--", ".")
    marked = {
        _text(entry[2:]) for entry in listed.split(b"\0")
        if entry[:1] == b"S" or entry[:1].islower()
    }
    return any(
        path in marked or any(path.startswith(f"{module}/") for module in modules)
        for path in paths
    )


def _how_to_fetch(ref: str) -> str:
    name = ref.removeprefix("origin/")
    if not BRANCH.fullmatch(name) or COMMIT.fullmatch(name):
        return "If this is a shallow clone, fetch the full history: git fetch --unshallow."
    # A clone of one branch does not keep others under origin/ without the second name.
    return (
        f"If it is a branch, run git fetch origin {name}:refs/remotes/origin/{name} and use "
        f"--diff-base origin/{name}."
    )


def folder_in_git(root: Path) -> str:
    """The path from the top of the git repository to the root: empty, or with a slash at the end.
    Also empty outside of a repository, or without git."""
    try:
        done = _git(root, "rev-parse", "--show-prefix")
    except InputError:
        return ""
    return _text(done.stdout.rstrip(b"\n")) if not done.returncode else ""


def names_in_git(root: Path, paths: Collection[str]) -> dict[str, str]:
    """For each path whose changes git can show, the path that git uses: another one if the path
    is a link. Files that are ignored, in a submodule or marked as unchanged are left out."""
    listed = _checked(
        root, "ls-files", "-v", "-z", "--cached", "--others", "--exclude-standard", "--", "."
    )
    known = {_text(entry[2:]) for entry in listed.split(b"\0") if entry[:1] in (b"H", b"M", b"?")}
    top = root.resolve()
    names = {}
    for path in paths:
        try:
            name = one_form(on_disk(root, path).resolve().relative_to(top).as_posix())
        except (OSError, ValueError, RuntimeError):
            continue
        if name in known:
            names[path] = name
    return names


def parse(diff: bytes) -> dict[str, set[int]]:
    """Reads the output of git diff --unified=0. It counts the lines of each hunk, because a line
    of code can look like a header."""
    changed: dict[str, set[int]] = {}
    path = b""
    code_lines = 0
    for line in diff.split(b"\n"):
        if code_lines and line[:1] in (b"+", b"-"):
            code_lines -= 1
        elif line.startswith(b"+++ "):
            path = _path(line[4:])
        elif path and (hunk := HUNK.match(line)):
            old, start, new = int(hunk[1] or 1), int(hunk[2]), int(hunk[3] or 1)
            code_lines = old + new
            changed.setdefault(_text(path), set()).update(range(start, start + new))
    return changed


def _path(name: bytes) -> bytes:
    """Empty for a deleted file. git quotes names with special characters, and ends names that
    have a space with a tab."""
    name = name.removesuffix(b"\t")
    if name.startswith(b'"'):
        name = ESCAPED.sub(_unescape, name[1:-1])
    return name.removeprefix(b"b/") if name != b"/dev/null" else b""


def _unescape(found: re.Match[bytes]) -> bytes:
    code = found[1]
    return bytes([int(code, 8) & 0xFF]) if len(code) == 3 else LETTERS.get(code, code)


def _text(name: bytes) -> str:
    return one_form(name.decode("utf-8", "replace"))


def _checked(root: Path, *arguments: str) -> bytes:
    done = _git(root, *arguments)
    if done.returncode:
        reason = done.stderr.decode("utf-8", "replace").strip()
        raise InputError(f"git {arguments[0]} failed: {reason}")
    return done.stdout


def _git(root: Path, *arguments: str) -> subprocess.CompletedProcess[bytes]:
    command = ["git", "--no-pager", "-c", "core.fsmonitor=false", "-c", "core.quotePath=false"]
    settings = {key: value for key, value in os.environ.items() if key not in FROM_HOOK}
    try:
        return subprocess.run(
            [*command, *arguments], cwd=root, env=settings, capture_output=True, check=False
        )
    except OSError as error:
        raise InputError(f"--diff-base needs git, which did not start: {error}") from error
