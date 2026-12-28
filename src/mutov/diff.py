"""The lines that changed since the merge base with another branch.

Security: git gets a list of arguments, never a shell command. A ref cannot be an option. The
folder can come from anybody, with its .git folder, so nothing in there may make git run another
program: settings, hooks, filters, or a remote from which git would fetch a missing object. Without
that object git fails, and so does mutov. The settings of the user stay in force, also filters: git
checks each file of a new clone again, and without its filter each file in Git LFS would look changed.
So a repository is refused if its settings give the filter of Git LFS a command.
"""

import os
import re
import subprocess
from collections.abc import Collection, Mapping
from pathlib import Path

from mutov.model import InputError
from mutov.paths import is_too_long, on_disk, one_form

GIT = "git.exe" if os.name == "nt" else "git"
# A git hook has these. They would make git look at another folder than the root.
FROM_HOOK = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX", "GIT_COMMON_DIR", "GIT_DIFF_OPTS")
# A setting of the repository for one protocol would win over "-c protocol.allow=never".
ALONE = {
    "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "none", "GIT_TERMINAL_PROMPT": "0",
    "GIT_OPTIONAL_LOCKS": "0",
}
OFF = {
    "core.fsmonitor": "false", "core.hooksPath": os.devnull, "core.pager": "cat",
    "core.sshCommand": "false", "credential.helper": "", "diff.external": "",
    "log.showSignature": "false", "core.quotePath": "false",
}
LFS_COMMAND = re.compile(r"lfs\.extension\..*", re.S | re.I)
FILTER = re.compile(r"filter\.(.*)\.(clean|smudge|process|required)", re.S)
COMMANDS = ("diff", "log", "ls-files", "merge-base", "status")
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
    diff = _diff(
        # --text: a line in .gitattributes must not hide changes by calling source code binary.
        root, "--text", "--unified=0", "--no-color",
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
    listed = _diff(
        root, "--name-only", "-z", "--no-renames", "--relative", "--ignore-submodules", base, "--", ".",
    )
    return _names(listed)


def added_files(root: Path, ref: str) -> set[str]:
    """Files that the merge base does not have, also untracked ones."""
    base = _checked(root, "merge-base", f"{ref}^{{commit}}", "HEAD").decode().strip()
    listed = _diff(
        root, "--name-only", "-z", "--no-renames", "--diff-filter=A", "--relative",
        "--ignore-submodules", base, "--", ".",
    ) + _checked(root, "ls-files", "--others", "--exclude-standard", "-z", "--", ".")
    return _names(listed)


def hidden_changes(root: Path, ref: str, paths: Collection[str]) -> bool:
    """Whether a file of these can have changes since the merge base that git does not show line
    by line: it is in a submodule that changed, or marked as unchanged."""
    modules = _moved_submodules(root, ref) | {
        _text(module) for module in _submodules(root)
        if any(path.startswith(f"{_text(module)}/") for path in paths)
        and _is_dirty(root / os.fsdecode(module))
    }
    listed = _checked(root, "ls-files", "-v", "-z", "--cached", "--", ".")
    marked = {
        _text(entry[2:]) for entry in listed.split(b"\0")
        if entry[:1] == b"S" or entry[:1].islower()
    }
    return any(
        path in marked or any(path.startswith(f"{module}/") for module in modules)
        for path in paths
    )


def changed_submodules(root: Path, ref: str) -> set[str]:
    """Submodules that the change adds, removes, moves to another commit or edits, and repositories
    in the root that git does not know yet."""
    untracked = _checked(root, "ls-files", "--others", "--exclude-standard", "-z", "--", ".")
    return _moved_submodules(root, ref) | {
        _text(module) for module in _submodules(root) if _is_dirty(root / os.fsdecode(module))
    } | {name.rstrip("/") for name in _names(untracked) if name.endswith("/")}


def _moved_submodules(root: Path, ref: str) -> set[str]:
    base = _checked(root, "merge-base", f"{ref}^{{commit}}", "HEAD").decode().strip()
    raw = _diff(
        # dirty: git would start another git in each submodule, where other filters are set.
        root, "--raw", "-z", "--no-renames", "--relative", "--ignore-submodules=dirty", base, "--", ".",
    ).split(b"\0")
    # Each change is two entries: ":old-mode new-mode ..." and the path.
    return {
        _text(name) for about, name in zip(raw[::2], raw[1::2])
        if b"160000" in about.lstrip(b":").split()[:2]
    }


def _is_dirty(module: Path) -> bool:
    """Whether a submodule has changes that are not committed, also in submodules of its own."""
    if not (module / ".git").exists():
        return False
    changed = _checked(
        module, *_without_filters(module), "status", "--porcelain", "-z", "--untracked-files=normal",
        "--ignore-submodules=dirty",
    )
    return bool(changed) or any(_is_dirty(module / os.fsdecode(m)) for m in _submodules(module))


def _submodules(root: Path) -> list[bytes]:
    staged = _checked(root, "ls-files", "--stage", "-z", "--", ".").split(b"\0")
    return [entry.split(b"\t", 1)[1] for entry in staged if entry.startswith(b"160000 ")]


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
        if is_too_long(path):
            continue
        try:
            name = one_form(on_disk(root, path).resolve().relative_to(top).as_posix())
        except (OSError, ValueError, RuntimeError):
            continue
        if name in known:
            names[path] = name
    return names


def names_edited_since(root: Path, times: Mapping[str, float]) -> set[str]:
    """Those of the files that have changes that are not committed, or that came with a commit after
    the time given for them. None if git cannot tell."""
    try:
        names = names_in_git(root, times)
        edited = _names(_diff(
            root, "--name-only", "-z", "--no-renames", "--relative", "--ignore-submodules", "HEAD",
            "--", ".",
        )) | _names(_checked(root, "ls-files", "--others", "--exclude-standard", "-z", "--", "."))
        since = {
            time: _names(_checked(
                # The first parent, so that a merge shows what it brought into this branch.
                root, "log", "--first-parent", "-m", f"--since={int(time) + 1}", "--format=",
                "--name-only", "-z", "--no-renames", "--no-ext-diff", "--no-textconv",
                "--no-show-signature", "--relative", "HEAD", "--", ".",
            )) for time in set(times.values())
        }
    except InputError:
        return set()
    return {path for path, name in names.items() if name in edited or name in since[times[path]]}


def _names(listed: bytes) -> set[str]:
    return {_text(name) for name in listed.split(b"\0") if name}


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


def _diff(root: Path, *arguments: str) -> bytes:
    return _checked(
        root, *_without_filters(root), "diff", "--no-ext-diff", "--no-textconv", *arguments
    )


def _without_filters(root: Path) -> list[str]:
    """git runs the clean filter of each file that it compares. Those that the repository sets are
    off, so its files can look changed. A filter of the user, such as git-lfs, stays."""
    scopes = _git(root, "config", "--show-scope", "-z", "--get-regexp", r"^(filter|lfs)\.")
    if scopes.returncode not in (0, 1):  # 1: there is none. Others: before git 2.26.
        raise InputError(f"git config failed: {scopes.stderr.decode('utf-8', 'replace').strip()}")
    parts = [os.fsdecode(part) for part in scopes.stdout.split(b"\0")]
    own: dict[str, dict[str, str]] = {}
    foreign: dict[str, set[str]] = {}
    for scope, entry in zip(parts[::2], parts[1::2]):
        key, _, value = entry.partition("\n")
        is_own = scope in ("system", "global", "command")
        if LFS_COMMAND.fullmatch(key) and not is_own:
            raise InputError(
                f"This repository sets {key!r}, a command that Git LFS would run. mutov does not run "
                "commands from a repository. If you trust it, move the setting to your own with "
                "git config --global."
            )
        if not (found := FILTER.fullmatch(key)):
            continue
        if is_own:
            own.setdefault(found[1], {})[found[2]] = value
            continue
        if "=" in key:
            raise InputError(
                f"This repository sets {key!r}. mutov cannot turn off a command with such a name."
            )
        foreign.setdefault(found[1], set()).add(found[2])
    settings = []
    for name, keys in foreign.items():
        users = own.get(name, {})
        # Only these, as git looks at an empty process before a clean.
        for key in keys - {"required"}:
            settings.append(f"filter.{name}.{key}={users.get(key, '')}")
        is_whole = keys - {"required"} <= users.keys()
        settings.append(f"filter.{name}.required={users.get('required', 'false') if is_whole else 'false'}")
    return [part for setting in settings for part in ("-c", setting)]


def _checked(root: Path, *arguments: str) -> bytes:
    done = _git(root, *arguments)
    if done.returncode:
        reason = done.stderr.decode("utf-8", "replace").strip()
        name = next(one for one in arguments if one in COMMANDS)
        raise InputError(f"git {name} failed: {reason}{_about_partial_clone(root)}")
    return done.stdout


def _about_partial_clone(root: Path) -> str:
    keys = r"^(extensions\.partialclone|remote\..*\.(promisor|partialclonefilter))$"
    if _git(root, "config", "--get-regexp", keys).returncode:
        return ""
    return (
        "\nThis is a partial clone, so git may lack objects that the comparison needs. mutov does not "
        "fetch them, because the settings of a repository can make git run a command for that. If you "
        "trust this repository, run git fetch --refetch --no-filter, or clone it again without "
        "--filter."
    )


def program(root: Path) -> str:
    """The full path of git. Windows looks for a bare name in the current folder first, and PATH can
    name folders relative to it. A program from the scanned folder must not run."""
    top, here = root.resolve(), Path.cwd().resolve()
    for name in os.environ.get("PATH", "").split(os.pathsep):
        if not os.path.isabs(name):
            continue
        folder = Path(name).resolve()
        # All folders are below "/", so that root says nothing.
        if folder == here or top != top.parent and folder.is_relative_to(top):
            continue
        if (file := Path(name) / GIT).is_file() and os.access(file, os.X_OK):
            return str(file)
    raise InputError(
        "--diff-base needs git, which is in no folder of PATH. The current folder and folders below "
        "--root do not count."
    )


def _git(root: Path, *arguments: str) -> subprocess.CompletedProcess[bytes]:
    off = [part for key, value in OFF.items() for part in ("-c", f"{key}={value}")]
    command = [program(root), "--no-pager", *off]
    settings = {key: value for key, value in os.environ.items() if key not in FROM_HOOK} | ALONE
    try:
        return subprocess.run(
            [*command, *arguments], cwd=root, env=settings, capture_output=True, check=False
        )
    except OSError as error:
        raise InputError(f"--diff-base needs git, which did not start: {error}") from error
