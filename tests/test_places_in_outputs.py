"""End to end: where the paths start, with --root on a package of a repository."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from mutov.cli import main

EXAMPLE = Path(__file__).parent.parent / "examples" / "javascript"
FORMATS = "--format=github,sarif,gitlab,md,sonar,text"


@pytest.fixture
def package(tmp_path, monkeypatch):
    shutil.copytree(EXAMPLE, tmp_path / "packages" / "web")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def paths(folder, capsys):
    rows = capsys.readouterr().out.splitlines()
    run = json.loads((folder / "mutov.sarif").read_text())["runs"][0]
    return {
        "github": rows[0].split("file=")[1].split(",")[0],
        "text": rows[-1].split(":")[0],
        "sarif": run["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"],
        "gitlab": json.loads((folder / "mutov-codequality.json").read_text())[0]["location"]["path"],
        "sonar": json.loads((folder / "mutov-sonar.json").read_text())["issues"][0]["primaryLocation"]["filePath"],
    }


FULL, SHORT = "packages/web/src/booking.js", "src/booking.js"


def test_root_is_a_package(package, capsys):
    subprocess.run(["git", "init", "-q"], check=True)
    assert main(["--root=packages/web", FORMATS]) == 0
    folder = package / "mutov-report"
    assert paths(folder, capsys) == dict.fromkeys(("github", "text", "sarif", "gitlab"), FULL) | {"sonar": SHORT}
    assert f"**{FULL}:2**" in (folder / "mutov.md").read_text()


def test_started_inside_the_package(package, capsys, monkeypatch):
    subprocess.run(["git", "init", "-q"], check=True)
    monkeypatch.chdir(package / "packages" / "web")
    assert main([FORMATS]) == 0
    found = paths(Path("mutov-report"), capsys)
    assert found["text"] == SHORT and found["github"] == found["gitlab"] == found["sarif"] == FULL


def test_outside_a_repository(package, capsys):
    assert main(["--root=packages/web", FORMATS]) == 0
    found = paths(package / "mutov-report", capsys)
    assert found["text"] == FULL and Path(found["text"]).exists()
    assert found["github"] == found["gitlab"] == found["sarif"] == found["sonar"] == SHORT


def test_the_table_of_files_in_the_comment_has_the_same_paths(tmp_path, monkeypatch):
    web = tmp_path / "web"
    (web / "src").mkdir(parents=True)
    survivor = {"id": "1", "mutatorName": "M", "status": "Survived",
                "location": {"start": {"line": 1, "column": 1}, "end": {"line": 1, "column": 2}}}
    names = ("src/a.js", "src/b.js")
    for name in names:
        (web / name).write_text("a = 1\n")
    (web / "lcov.info").write_text("".join(f"SF:{name}\nDA:1,1\nend_of_record\n" for name in names))
    files = {name: {"language": "js", "source": "a = 1\n", "mutants": [survivor]} for name in names}
    (web / "mutation.json").write_text(json.dumps({"schemaVersion": "1", "thresholds": {}, "files": files}))
    monkeypatch.chdir(tmp_path)
    subprocess.run(["git", "init", "-q"], check=True)
    assert main(["--root=web", "--coverage=web/lcov.info", "--mutation=web/mutation.json", "--format=md"]) == 0
    text = (tmp_path / "mutov-report" / "mutov.md").read_text()
    assert "**web/src/a.js:1**" in text and "| web/src/a.js |" in text and "| src/a.js |" not in text
