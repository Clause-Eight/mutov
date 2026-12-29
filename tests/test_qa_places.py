"""Two holes that mutation testing showed: names that lead to one file, and reports added together."""

import json

from conftest import lcov, stryker
from mutov.cli import main


def write(folder, files):
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)


def split(files, letter):
    report = json.loads(stryker(files))
    for file in report["files"].values():
        file["source"] = f"{letter}\n" * 9
    return json.dumps(report)


def run(folder, capsys, *arguments):
    code = main([f"--root={folder}", f"--out-dir={folder / 'out'}", "--format=json", *arguments])
    path = folder / "out/mutov.json"
    return code, json.loads(path.read_text()) if path.exists() else None, capsys.readouterr().err


def test_two_names_for_one_file_are_not_added_up(tmp_path, capsys):
    write(tmp_path, {
        "web/src/lib/a.js": "x\n" * 9, "c.info": lcov({"lib/a.js": {1: 1}, "src/lib/a.js": {2: 1}}),
        "m.json": stryker({"web/src/lib/a.js": [(1, "Survived"), (2, "Killed")]}),
    })
    reports = [f"--coverage={tmp_path / 'c.info'}", f"--mutation={tmp_path / 'm.json'}"]
    code, _, said = run(tmp_path, capsys, *reports, "--max-weak-lines=9")
    assert code == 2 and "web/src/lib/a.js" in said


def test_mutation_reports_of_one_file_are_added_up(tmp_path, capsys):
    """The parts of a run that was split, each with the source of the file."""
    write(tmp_path, {
        "a.js": "x\n" * 9, "c.info": lcov({"a.js": {1: 1, 2: 1, 3: 1}}),
        "one.json": split({"a.js": [(1, "Survived"), (2, "Killed")]}, "x"),
        "two.json": split({"a.js": [(3, "Survived")]}, "x"),
        "old.json": split({"a.js": [(3, "Survived")]}, "y"),
    })
    one, two, old = (f"--mutation={tmp_path / name}.json" for name in ("one", "two", "old"))
    coverage = f"--coverage={tmp_path / 'c.info'}"
    code, report, said = run(tmp_path, capsys, coverage, one, two, "--max-weak-lines=2")
    assert code == 0 and "different source" not in said and "out of date" not in said
    assert report["totals"]["line_states"]["weak"] == 2 and report["totals"]["line_states"]["verified"] == 1
    for order in ((one, old), (old, one)):
        code, _, said = run(tmp_path, capsys, coverage, *order, "--max-weak-lines=2")
        assert code == 1 and "different source code for" in said and "for example 'a.js'" in said
