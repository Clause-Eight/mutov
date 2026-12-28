"""Runs mutov inside the GitHub Action: annotations, job summary, pull request comment, outputs.

action.yml passes every input as an environment variable, so no input is ever part of a shell
command. Only this script talks to the network, and only to comment on the pull request.
"""

import json
import os
import re
import subprocess
import sys
import traceback
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

HOME = Path(__file__).resolve().parents[2]
FORMATS = "html,json,md,sarif,tasks"
# (input, may be given several times on separate lines)
VALUES = [
    ("coverage", True), ("mutation", True), ("coverage-format", False), ("mutation-format", False),
    ("root", False), ("path-map", True), ("ignore", True),
    ("min-coverage", False), ("min-mutation", False), ("min-covered-mutation", False),
    ("max-weak-lines", False),
]


def main() -> int:
    if sys.version_info < (3, 11):
        found = ".".join(map(str, sys.version_info[:2]))
        print(
            f"::error title=mutov needs Python 3.11 or newer::This runner has Python {found}. "
            "Add actions/setup-python before this step."
        )
        return 2
    sys.path.insert(0, str(HOME / "src"))
    from mutov.cli import main as mutov
    from mutov.render import percent

    try:
        code = mutov(_arguments())
    except SystemExit as stop:  # argparse, on a wrong option
        code = stop.code if isinstance(stop.code, int) else 2
    sys.stdout.flush()
    if code not in (0, 1):
        print("::error title=mutov could not make a report::The log of this step says why.")
        return code
    folder = _folder()
    summary = (folder / "mutov.md").read_text(encoding="utf-8")
    _append("GITHUB_STEP_SUMMARY", summary)
    _outputs(folder, percent)
    if _input("comment") == "true":
        _comment(summary)
    if code == 1:
        print("::error title=mutov threshold failed::The log and the job summary say which one.")
    return code


def _input(name: str) -> str:
    return os.environ.get("MUTOV_" + name.upper().replace("-", "_"), "").strip()


def _folder() -> Path:
    return Path(_input("out-dir") or "mutov-report")


def _arguments() -> list[str]:
    """--name=value, so that a value starting with a dash cannot become an option."""
    formats = FORMATS + (",github" if _input("annotations") == "true" else "")
    # Always with the folder, or a setting in mutov.toml would put the reports elsewhere.
    arguments = [f"--format={formats}", f"--out-dir={_folder()}"]
    for name, is_list in VALUES:
        text = _input(name)
        values = [row.strip() for row in text.splitlines()] if is_list else [text]
        arguments += [f"--{name}={value}" for value in values if value]
    if _input("no-source") == "true":
        arguments.append("--no-source")
    base = _diff_base()
    if base:
        arguments.append(f"--diff-base={base}")
    return arguments


def _diff_base() -> str:
    base = _input("diff-base")
    if base != "auto":
        return base
    pull = _event().get("pull_request", {})
    return _target_of_merge(pull) or str(pull.get("base", {}).get("sha", ""))


def _target_of_merge(pull: dict) -> str:
    """GitHub checks out a merge of the target branch and the pull request. Its first parent is the
    target branch as it was merged. The base in the event can be older, and would then blame the
    pull request for what others changed."""
    if os.environ.get("GITHUB_EVENT_NAME") != "pull_request":
        return ""
    try:
        done = subprocess.run(
            ["git", "rev-list", "--parents", "--max-count=1", "HEAD"],
            capture_output=True, text=True, timeout=30, check=False,
        )
    except OSError:
        return ""
    parents = done.stdout.split()[1:]
    is_merge = len(parents) == 2 and parents[1] == pull.get("head", {}).get("sha")
    return parents[0] if is_merge else ""


def _event() -> dict:
    path = os.environ.get("GITHUB_EVENT_PATH")
    return json.loads(Path(path).read_text(encoding="utf-8")) if path else {}


def _append(variable: str, text: str) -> None:
    if path := os.environ.get(variable):
        with open(path, "a", encoding="utf-8") as file:
            file.write(text)


def _outputs(folder: Path, percent: Callable[[float | None], str]) -> None:
    totals = json.loads((folder / "mutov.json").read_text(encoding="utf-8"))["totals"]

    def number(name: str) -> str:
        return "" if totals[name] is None else percent(totals[name]).removesuffix("%")

    values = {
        "report-dir": folder,
        "sarif": folder / "mutov.sarif",
        "weak-lines": totals["line_states"]["weak"],
        "line-coverage": number("line_coverage"),
        "mutation-score": number("mutation_score"),
        "covered-mutation-score": number("covered_mutation_score"),
    }
    # Only the folder name is free text, and a line break in it would add an output.
    _append("GITHUB_OUTPUT", "".join(
        f"{name}={' '.join(str(value).splitlines())}\n" for name, value in values.items()
    ))


def _comment(summary: str) -> None:
    """A missing right to comment is normal for forks, so it never fails the job."""
    number = _event().get("pull_request", {}).get("number")
    token = _input("token")
    if not number:
        return
    if not token:
        print("No pull request comment: there is no token. The job summary has the same text.")
        return
    name = re.sub(r"[^A-Za-z0-9 ._]", "", _input("name"))
    marker = f"<!-- mutov {name} -->"
    issues = f"/repos/{os.environ['GITHUB_REPOSITORY']}/issues"
    try:
        old = _old_comment(f"{issues}/{number}/comments", marker, token)
        body = {"body": f"{marker}\n{summary}"}
        if old:
            _call("PATCH", f"{issues}/comments/{old}", token, body)
        else:
            _call("POST", f"{issues}/{number}/comments", token, body)
    except urllib.error.HTTPError as error:
        if error.code in (401, 403, 404):
            print(
                "No pull request comment: the token may not write one. This is normal for a pull "
                "request from a fork. Otherwise add 'permissions: pull-requests: write' to the job. "
                "The job summary has the same text."
            )
        else:
            print(f"::warning title=mutov::The comment failed with HTTP status {error.code}.")
    except (OSError, ValueError):
        print("::warning title=mutov::The comment failed. The job summary has the same text.")


def _old_comment(path: str, marker: str, token: str) -> int | None:
    page = 1
    while comments := _call("GET", f"{path}?per_page=100&page={page}", token):
        for comment in comments:
            # Anyone can write the marker in a comment, so only a bot's comment is replaced.
            if comment["user"]["type"] == "Bot" and comment["body"].startswith(marker):
                return comment["id"]
        page += 1
    return None


def _call(method: str, path: str, token: str, body: dict | None = None):
    request = urllib.request.Request(
        os.environ.get("GITHUB_API_URL", "https://api.github.com") + path,
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "mutov-action",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        # Python would exit with 1, which means here that a threshold failed.
        traceback.print_exc()
        print("::error title=mutov::The action failed. The log of this step says why.")
        sys.exit(2)
