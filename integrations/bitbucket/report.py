"""Shows the mutov results on a Bitbucket Cloud pull request, as a Code Insights report.

Run it in Bitbucket Pipelines, after: mutov --format json,gitlab
    python -I report.py mutov-report

It needs no password: the proxy of Pipelines signs the requests.
https://support.atlassian.com/bitbucket-cloud/docs/code-insights/
"""

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

PROXY = os.environ.get("MUTOV_BITBUCKET_PROXY", "http://localhost:29418")
MOST = 1000  # annotations in one report
PER_REQUEST = 100


def main(folder: Path) -> int:
    totals = json.loads((folder / "mutov.json").read_text(encoding="utf-8"))["totals"]
    violations = json.loads((folder / "mutov-codequality.json").read_text(encoding="utf-8"))
    url = "http://api.bitbucket.org/2.0/repositories/{}/commit/{}/reports/mutov".format(
        os.environ["BITBUCKET_REPO_FULL_NAME"], os.environ["BITBUCKET_COMMIT"]
    )
    try:
        # A second run on one commit must not keep the annotations of the first.
        _send("DELETE", url)
        _send("PUT", url, _report(totals, len(violations)))
        for start in range(0, min(len(violations), MOST), PER_REQUEST):
            batch = violations[start : min(start + PER_REQUEST, MOST)]
            _send("POST", f"{url}/annotations", [_annotation(one) for one in batch])
    except OSError as error:
        print(f"Bitbucket did not take the report: {error}", file=sys.stderr)
        return 1
    return 0


def _report(totals: dict, findings: int) -> dict:
    shown = min(findings, MOST)
    left_out = f" Only the first {shown} of {findings} are shown." if findings > shown else ""
    return {
        "title": "mutov",
        "details": f"Changes that the tests did not notice, on lines that they run.{left_out}",
        "report_type": "TEST",
        "reporter": "mutov",
        "data": [
            {"title": "Weak lines", "type": "NUMBER", "value": totals["line_states"]["weak"]},
            _percent("Line coverage", totals["line_coverage"]),
            _percent("Mutation score", totals["mutation_score"]),
            _percent("Covered mutation score", totals["covered_mutation_score"]),
        ],
    }


def _percent(title: str, ratio: float | None) -> dict:
    if ratio is None:
        return {"title": title, "type": "TEXT", "value": "n/a"}
    return {"title": title, "type": "PERCENTAGE", "value": round(ratio * 100, 2)}


def _annotation(violation: dict) -> dict:
    return {
        "external_id": violation["fingerprint"],
        "annotation_type": "CODE_SMELL",
        "severity": "LOW",
        "summary": violation["description"],
        "path": violation["location"]["path"],
        "line": violation["location"]["lines"]["begin"],
    }


def _send(method: str, url: str, body: dict | list | None = None) -> None:
    request = urllib.request.Request(
        url, method=method, data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": PROXY}))
    try:
        opener.open(request, timeout=30).close()
    except urllib.error.HTTPError as error:
        if method != "DELETE" or error.code != 404:
            raise


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1] if len(sys.argv) > 1 else "mutov-report")))
