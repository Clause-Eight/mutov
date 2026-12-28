"""End to end, on the real reports in examples/. Each example has one weak line, on purpose."""

import json
from pathlib import Path

import pytest

from mutov.cli import main

EXAMPLES = Path(__file__).parent.parent / "examples"
WEAK = {
    "javascript": "src/booking.js",
    "php": "src/Show.php",
    "java": "src/main/java/booking/Show.java",
    "python": "src/booking.py",
}
PLUS = {"java": "addition instead of integer subtraction"}


@pytest.mark.parametrize("example", WEAK)
def test_example_has_its_one_weak_line(example, tmp_path):
    root = EXAMPLES / example
    formats = "--format=json,html,md,sarif,gitlab,sonar,tasks"
    assert main([f"--root={root}", f"--out-dir={tmp_path}", formats]) == 0
    source = (root / WEAK[example]).read_text().splitlines()
    line = 1 + next(n for n, code in enumerate(source) if "seats >" in code)
    violations = json.loads((tmp_path / "mutov-codequality.json").read_text())
    assert len(violations) == 2
    for violation in violations:
        assert violation["location"]["path"].endswith(WEAK[example])
        assert violation["location"]["lines"] == {"begin": line}
    assert any(PLUS.get(example, " + ") in violation["description"] for violation in violations)
    assert f":{line}" in (root / "README.md").read_text()
    assert json.loads((tmp_path / "mutov.json").read_text())["totals"]["line_states"]["weak"] == 1
    assert (tmp_path / "mutov-tasks.md").read_text().count("\n## Task ") == 1


@pytest.mark.parametrize("example", WEAK)
def test_example_fails_a_limit(example, tmp_path):
    arguments = [f"--root={EXAMPLES / example}", f"--out-dir={tmp_path}", "--max-weak-lines=0"]
    assert main(arguments) == 1
