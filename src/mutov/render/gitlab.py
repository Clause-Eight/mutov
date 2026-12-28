"""GitLab Code Quality report.

https://docs.gitlab.com/ci/testing/code_quality/#code-quality-report-format
"""

import json

from mutov.findings import Finding
from mutov.merge import Result
from mutov.paths import Matches
from mutov.render.listed import listed
from mutov.render.plain import sentence


def render(
    result: Result, matches: Matches, found: list[Finding], folder: str = ""
) -> str:
    """folder: goes in front of the paths, and ends with "/"."""
    found = listed(result, found, folder)
    return json.dumps([_violation(finding) for finding in found], indent=2) + "\n"


def _violation(finding: Finding) -> dict[str, object]:
    return {
        "description": sentence(finding),
        "check_name": "mutov",
        "fingerprint": finding.id,
        "severity": "minor",
        "location": {
            "path": finding.path.removeprefix("./"),
            "lines": {"begin": finding.line},
        },
    }
