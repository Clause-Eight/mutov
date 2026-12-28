"""SonarQube generic issue import, in the format of version 10.3 and later.

https://docs.sonarsource.com/sonarqube-server/analyzing-source-code/importing-external-issues/generic-issue-import-format
"""

import json

from mutov.findings import Finding
from mutov.merge import Result
from mutov.paths import Matches
from mutov.render.plain import plain

RULE = {
    "id": "surviving-mutant",
    "name": "Tests run this line but do not notice when it changes",
    "description": (
        "A mutation testing tool changed this line and every test still passed. "
        "The cure can be a new input, a stronger check, or nothing if the change makes no difference."
    ),
    "engineId": "mutov",
    "cleanCodeAttribute": "TESTED",
    "type": "CODE_SMELL",
    "severity": "MINOR",
    "impacts": [{"softwareQuality": "MAINTAINABILITY", "severity": "LOW"}],
}


def render(result: Result, matches: Matches, found: list[Finding]) -> str:
    issues = [_issue(finding) for finding in found]
    return json.dumps({"rules": [RULE], "issues": issues}, indent=2) + "\n"


def _issue(finding: Finding) -> dict[str, object]:
    return {
        "ruleId": RULE["id"],
        "primaryLocation": {
            "message": plain(finding.sentence),
            "filePath": finding.path,
            "textRange": {"startLine": finding.line},
        },
    }
