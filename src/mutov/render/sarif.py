"""SARIF 2.1.0, for GitHub code scanning and editors.

https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html
https://docs.github.com/en/code-security/code-scanning/integrating-with-code-scanning/sarif-support-for-code-scanning
"""

import json
import re
from typing import Any
from urllib.parse import quote

from mutov.findings import Finding
from mutov.merge import Result
from mutov.paths import Matches
from mutov.render.listed import listed
from mutov.render.plain import plain, sentence
from mutov.render.verdict import verdict

SCHEMA = "https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/schemas/sarif-schema-2.1.0.json"
RULE = "surviving-mutant"
HELP = (
    "A mutation testing tool changed this line and every test still passed. "
    "The cure can be a new input, a stronger check, or nothing if the change makes no difference."
)


def render(
    result: Result, matches: Matches, found: list[Finding], folder: str = ""
) -> str:
    """folder: goes in front of the paths, and ends with "/"."""
    found = listed(result, found, folder)
    run = {
        "tool": {"driver": {
            "name": "mutov",
            "informationUri": "https://github.com/Clause-Eight/mutov",
            "rules": [{
                "id": RULE,
                "name": "SurvivingMutant",
                "shortDescription": {"text": "Tests still pass when this line changes"},
                "fullDescription": {"text": HELP},
                "help": {"text": HELP},
                "defaultConfiguration": {"level": "warning"},
                "properties": {"tags": ["testing"]},
            }],
        }},
        "invocations": [{
            "executionSuccessful": True,
            "toolExecutionNotifications": [
                {"level": "warning", "message": {"text": _message(warning)}}
                for warning in result.warnings
            ] + ([] if found else [{"level": "note", "message": {"text": _message(verdict(result))}}]),
        }],
        "results": [_result(finding) for finding in found],
    }
    return json.dumps({"$schema": SCHEMA, "version": "2.1.0", "runs": [run]}, indent=2) + "\n"


def _result(finding: Finding) -> dict[str, Any]:
    return {
        "ruleId": RULE,
        "ruleIndex": 0,
        "level": "warning",
        "message": {"text": _message(sentence(finding))},
        "locations": [{"physicalLocation": {
            "artifactLocation": _location(finding.path),
            # Only the first line: GitHub shows an alert in a pull request only when all of its
            # lines are in the diff, and editors would underline whole functions.
            "region": {"startLine": finding.line},
        }}],
        # GitHub reads only this name. Its own hash is per line, and would join two mutants.
        "partialFingerprints": {"primaryLocationLineHash": finding.id},
        "properties": {"mutator": plain(finding.mutator)},
    }


def _location(path: str) -> dict[str, str]:
    location = {"uri": quote(path, safe="/", errors="replace")}
    if not path.startswith("/"):
        location["uriBaseId"] = "%SRCROOT%"
    return location


def _message(text: str) -> str:
    """Security: "[text](target)" is a link and "{0}" a placeholder, also in plain messages."""
    return re.sub(r"\{(\d+)\}", r"{{\1}}", plain(text).replace("](", "] ("))
