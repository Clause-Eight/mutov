"""The GitHub Action, the Bitbucket script and the editor settings, against local stand-ins."""

import json
import os
import re
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from conftest import lcov, stryker

REPO = Path(__file__).parent.parent
FIXTURES = REPO / "tests" / "fixtures"
ACTION = REPO / "integrations" / "github" / "action.py"
BITBUCKET = REPO / "integrations" / "bitbucket" / "report.py"


@pytest.fixture
def server():
    """Records requests, and answers from server.answers: {(method, path): (status, body)}."""

    class Handler(BaseHTTPRequestHandler):
        def answer(self):
            size = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(size)) if size else None
            self.server.requests.append((self.command, self.path, body, self.headers))
            status, answer = self.server.answers.get((self.command, self.path), (200, []))
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps(answer).encode())

        do_GET = do_POST = do_PATCH = do_PUT = do_DELETE = answer

        def log_message(self, *_):
            pass

    local = HTTPServer(("127.0.0.1", 0), Handler)
    local.requests, local.answers = [], {}
    local.url = f"http://127.0.0.1:{local.server_port}"
    threading.Thread(target=local.serve_forever, args=(0.01,), daemon=True).start()
    yield local
    local.shutdown()
    local.server_close()


def python(script, *arguments, cwd, env):
    return subprocess.run(
        [sys.executable, "-I", str(script), *arguments], cwd=cwd, capture_output=True, text=True,
        env={"PATH": os.environ["PATH"], **env}, timeout=60,
    )


@pytest.fixture
def action(tmp_path, server):
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"pull_request": {"number": 7, "base": {"sha": "0" * 40}}}))

    def run(**inputs):
        env = {
            "GITHUB_API_URL": server.url,
            "GITHUB_REPOSITORY": "o/r",
            "GITHUB_EVENT_PATH": str(event),
            "GITHUB_OUTPUT": str(tmp_path / "output"),
            "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"),
            "MUTOV_COVERAGE": str(FIXTURES / "golden.lcov"),
            "MUTOV_MUTATION": str(FIXTURES / "golden.json"),
            "MUTOV_OUT_DIR": "mutov-report",
            "MUTOV_ANNOTATIONS": "true",
            "MUTOV_COMMENT": "true",
            "MUTOV_TOKEN": "t0ken",
            "GITHUB_EVENT_NAME": inputs.pop("_EVENT", "pull_request"),
        } | {f"MUTOV_{name}": value for name, value in inputs.items()}
        done = python(ACTION, cwd=tmp_path, env=env)
        done.summary = _read(tmp_path / "summary")
        done.outputs = dict(row.split("=", 1) for row in _read(tmp_path / "output").splitlines())
        return done

    return run


def _read(path):
    return path.read_text() if path.exists() else ""


def git(folder, *arguments):
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
         *arguments], cwd=folder, capture_output=True, text=True, check=True,
    )
    return done.stdout.strip()


COMMENTS = "/repos/o/r/issues/7/comments"
PAGE = COMMENTS + "?per_page=100&page={}"


def test_action_gives_annotations_summary_outputs_and_a_comment(action, server):
    done = action()
    assert done.returncode == 0, done.stderr
    assert "::warning file=src/price.js,line=2," in done.stdout
    assert "60.00%" in done.summary
    assert done.outputs == {
        "report-dir": "mutov-report", "sarif": "mutov-report/mutov.sarif", "weak-lines": "1",
        "line-coverage": "90.00", "mutation-score": "60.00", "covered-mutation-score": "75.00",
    }
    method, path, body, headers = server.requests[-1]
    assert (method, path) == ("POST", COMMENTS)
    assert body["body"].startswith("<!-- mutov  -->\n") and "60.00%" in body["body"]
    assert headers["Authorization"] == "Bearer t0ken"


def test_action_replaces_its_own_comment_only(action, server):
    mark = "<!-- mutov api -->\nold"
    server.answers[("GET", PAGE.format(1))] = (200, [
        {"id": 1, "user": {"type": "User"}, "body": mark},
        {"id": 2, "user": {"type": "Bot"}, "body": "<!-- mutov web -->\nold"},
    ])
    server.answers[("GET", PAGE.format(2))] = (200, [
        {"id": 3, "user": {"type": "Bot"}, "body": mark}
    ])
    action(NAME="api")
    assert server.requests[-1][:2] == ("PATCH", "/repos/o/r/issues/comments/3")


@pytest.mark.parametrize("status", [401, 403, 404])
def test_action_on_a_fork_goes_on_without_a_comment(action, server, status):
    server.answers[("POST", COMMENTS)] = (status, {})
    done = action()
    assert done.returncode == 0
    assert "normal for a pull request from a fork" in done.stdout and "60.00%" in done.summary


def test_action_without_a_token_or_a_working_api(action, server):
    done = action(TOKEN="")
    assert done.returncode == 0 and server.requests == [] and "there is no token" in done.stdout
    server.answers[("GET", PAGE.format(1))] = (500, {})
    done = action()
    assert done.returncode == 0 and "HTTP status 500" in done.stdout


def test_action_threshold_and_bad_input(action, server):
    done = action(MAX_WEAK_LINES="0")
    assert done.returncode == 1 and "::error title=mutov threshold failed" in done.stdout
    assert done.outputs["weak-lines"] == "1" and "60.00%" in done.summary
    assert server.requests[-1][0] == "POST"  # a failed limit is worth a comment


def test_action_bad_input_makes_no_old_report_look_new(action, server):
    done = action(COVERAGE="nope.lcov")
    assert done.returncode == 2 and "could not make a report" in done.stdout
    assert done.summary == "" and server.requests == []
    assert action(MIN_COVERAGE="many").returncode == 2


def test_action_inputs_are_values_and_never_options(action):
    assert action(COVERAGE="--version").returncode == 2
    done = action(IGNORE="b = a\n--no-source", PATH_MAP="/app=.\n\n")
    assert done.returncode == 0 and "left out by --ignore" in done.summary


def test_action_does_not_load_code_from_the_checked_out_repository(action, tmp_path):
    (tmp_path / "json.py").write_text("raise SystemExit('hijacked')")
    assert action().returncode == 0


def test_action_file_passes_each_input_through_env():
    text = (REPO / "action.yml").read_text()
    inputs = re.search(r"^inputs:\n(.*?)^outputs:", text, re.S | re.M)[1]
    names = re.findall(r"^  ([a-z-]+):", inputs, re.M)
    passed = re.findall(r"^        (MUTOV_[A-Z_]+): \$\{\{ inputs\.([a-z-]+) \}\}$", text, re.M)
    assert [name for _, name in passed] == names
    assert all(variable == "MUTOV_" + name.upper().replace("-", "_") for variable, name in passed)
    assert "${{" not in "".join(re.findall(r"^ +run: .*$", text, re.M))


def test_actions_are_pinned():
    for file in (REPO / ".github" / "workflows").glob("*.yml"):
        for used in re.findall(r"uses: (\S+)", file.read_text()):
            assert used == "./" or re.search(r"@[0-9a-f]{40}$", used), used


BASE = "http://api.bitbucket.org/2.0/repositories/o/r/commit/abc/reports/mutov"


@pytest.fixture
def bitbucket(tmp_path, server):
    def run(findings, totals):
        (tmp_path / "mutov.json").write_text(json.dumps({"totals": totals}))
        (tmp_path / "mutov-codequality.json").write_text(json.dumps([
            {"fingerprint": str(n), "description": "Tests still pass", "check_name": "mutov",
             "severity": "minor", "location": {"path": "a.js", "lines": {"begin": n + 1}}}
            for n in range(findings)
        ]))
        return python(BITBUCKET, str(tmp_path), cwd=tmp_path, env={
            "MUTOV_BITBUCKET_PROXY": server.url, "BITBUCKET_REPO_FULL_NAME": "o/r",
            "BITBUCKET_COMMIT": "abc",
        })
    return run


TOTALS = {
    "line_states": {"weak": 2}, "line_coverage": 0.9, "mutation_score": None,
    "covered_mutation_score": 0.75,
}


def test_bitbucket_report(bitbucket, server):
    server.answers[("DELETE", BASE)] = (404, {})
    done = bitbucket(1001, TOTALS)
    assert done.returncode == 0, done.stderr
    assert [request[:2] for request in server.requests] == [
        ("DELETE", BASE), ("PUT", BASE), *[("POST", f"{BASE}/annotations")] * 10
    ]
    report = server.requests[1][2]
    assert report["report_type"] == "TEST" and "first 1000 of 1001" in report["details"]
    assert [entry["value"] for entry in report["data"]] == [2, 90.0, "n/a", 75.0]
    assert server.requests[2][2][0] == {
        "external_id": "0", "annotation_type": "CODE_SMELL", "severity": "LOW",
        "summary": "Tests still pass", "path": "a.js", "line": 1,
    }


def test_bitbucket_failure_is_reported(bitbucket, server):
    server.answers[("PUT", BASE)] = (400, {})
    done = bitbucket(1, TOTALS)
    assert done.returncode == 1 and "did not take the report" in done.stderr


def _text_rows(tmp_path):
    done = subprocess.run(
        [sys.executable, "-m", "mutov", "--coverage", FIXTURES / "golden.lcov", "--mutation",
         FIXTURES / "golden.json", "--format", "text"],
        cwd=tmp_path, capture_output=True, text=True, env={"PYTHONPATH": str(REPO / "src")},
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.splitlines()


def test_vscode_matcher_fits_the_text_output(tmp_path):
    settings = json.loads((REPO / "integrations" / "vscode" / "tasks.json").read_text())
    pattern = settings["tasks"][0]["problemMatcher"]["pattern"]
    (row,) = _text_rows(tmp_path)
    found = re.match(pattern["regexp"], row)
    assert (found[pattern["file"]], found[pattern["line"]]) == ("src/price.js", "2")


def test_jetbrains_filter_fits_the_text_output(tmp_path):
    page = (REPO / "integrations" / "jetbrains" / "README.md").read_text()
    output_filter = re.search(r"Output filters \| `(.*?)`", page)[1]
    # The two patterns are from RegexpFilter.java in github.com/JetBrains/intellij-community.
    pattern = output_filter.replace(
        "$FILE_PATH$", r"(^|[\W])(?P<file>(?:[A-Za-z]\:|/)[0-9 a-z_A-Z\-\\./]+)"
    ).replace("$LINE$", "(?P<line>[0-9]+)")
    (row,) = _text_rows(tmp_path)
    assert not re.search(pattern, row)  # this is why the setup adds the project folder
    found = re.search(pattern, f"/home/me/shop/{row}")
    assert (found["file"], found["line"]) == ("/home/me/shop/src/price.js", "2")


def test_action_comment_name_cannot_end_the_marker(action, server):
    action(NAME="a --><b>")
    assert server.requests[-1][2]["body"].startswith("<!-- mutov a b -->\n")


@pytest.mark.parametrize("event_name, files", [("pull_request", 1), ("workflow_dispatch", 2)])
def test_action_auto_base_after_the_target_branch_moved(action, tmp_path, event_name, files):
    """GitHub checks out a merge of the target branch and the pull request. The base in the event can
    be older than that target branch, and then holds back what other people changed."""
    repo = tmp_path
    git(repo, "init", "-q", "-b", "main")
    for name in ("x.js", "y.js"):
        (repo / name).write_text("one\n")
    git(repo, "add", "x.js", "y.js")
    git(repo, "commit", "-qm", "base")
    old = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-qb", "topic")
    (repo / "y.js").write_text("two\n")
    git(repo, "commit", "-qam", "mine")
    head = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-q", "main")
    (repo / "x.js").write_text("two\n")
    git(repo, "commit", "-qam", "not mine")
    git(repo, "checkout", "-q", "--detach")
    git(repo, "merge", "-q", "--no-ff", "-m", "merge", "topic")
    (repo / "event.json").write_text(json.dumps(
        {"pull_request": {"number": 7, "base": {"sha": old}, "head": {"sha": head}}}
    ))
    (repo / "c.lcov").write_text(lcov({"x.js": {1: 1}, "y.js": {1: 1}}))
    (repo / "m.json").write_text(stryker({"x.js": [(1, "Survived")], "y.js": [(1, "Survived")]}))
    done = action(DIFF_BASE="auto", COVERAGE="c.lcov", MUTATION="m.json", _EVENT=event_name)
    assert done.returncode == 0, done.stderr
    assert done.outputs["weak-lines"] == str(files)


def test_action_outputs_never_round_up_to_100(action, tmp_path):
    (tmp_path / "c.lcov").write_text(lcov({"a.js": {n: int(n > 1) for n in range(1, 30_001)}}))
    (tmp_path / "m.json").write_text(stryker({"a.js": []}))
    done = action(COVERAGE="c.lcov", MUTATION="m.json")
    assert (done.outputs["line-coverage"], done.outputs["mutation-score"]) == ("99.99", "")


def test_action_folder_from_the_settings_file(action, tmp_path):
    (tmp_path / "mutov.toml").write_text('out-dir = "elsewhere"\n')
    done = action(OUT_DIR="")
    assert done.returncode == 0, done.stderr
    assert done.outputs["report-dir"] == "mutov-report"


def test_action_unexpected_error_is_not_a_failed_threshold(action, tmp_path):
    (tmp_path / "event.json").write_text("not json")
    done = action()
    assert done.returncode == 2 and "::error" in done.stdout


def test_action_shows_lines_without_coverage_data_everywhere(action, server, tmp_path):
    (tmp_path / "c.lcov").write_text(lcov({"a.js": {9: 0}}))
    (tmp_path / "m.json").write_text(stryker({"a.js": [(2, "Survived")]}))
    done = action(COVERAGE="c.lcov", MUTATION="m.json", MAX_WEAK_LINES="0")
    comment = server.requests[-1][2]["body"]
    assert "::warning file=a.js,line=2," in done.stdout and done.outputs["weak-lines"] == "0"
    for text in (done.stdout, done.summary, comment):
        assert "no coverage data for this line" in re.sub(r"&#(\d+);", lambda c: chr(int(c[1])), text)
        assert "No weak lines" not in text and "tests noticed" not in text


def test_bitbucket_does_not_say_that_tests_run_every_line(bitbucket, server):
    bitbucket(1, TOTALS)
    assert "that they run" not in server.requests[1][2]["details"]
