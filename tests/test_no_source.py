"""--no-source promises that no code reaches any report, the output or the messages."""

import json

from conftest import lcov, stryker
from mutov.outputs import FILES, SCREEN

SOURCE = "if (SOURCEMARK < 1) {\n  ORIGINALMARK();\n}\nother(SOURCEMARK);\n"
MARKS = ("SOURCEMARK", "ORIGINALMARK", "REPLACEMENTMARK", "DESCRIPTIONMARK")


def marked_report():
    document = json.loads(stryker({"a.js": [(1, "Survived"), (2, "Survived"), (4, "NoCoverage")]}))
    file = document["files"]["a.js"]
    file["source"] = SOURCE
    for mutant in file["mutants"]:
        mutant["replacement"] = "REPLACEMENTMARK"
        mutant["description"] = "DESCRIPTIONMARK `ORIGINALMARK()`"
        mutant["location"]["end"]["column"] = 18
    return lcov({"a.js": {1: 1, 2: 1, 4: 1}}), json.dumps(document)


def everything(run, tmp_path, *extra):
    # Another version of the file under the root also makes the warning about reports that are out of date.
    (tmp_path / "root").mkdir()
    (tmp_path / "root" / "a.js").write_text(SOURCE + "// SOURCEMARK\n")
    result = run(*marked_report(), "--format", ",".join([*FILES, *SCREEN]), *extra)
    assert result.code == 1 and "out of date" in result.err
    texts = {file.name: file.read_text() for file in (tmp_path / "out").iterdir()}
    assert texts.keys() == {name for _, name in FILES.values()}
    return texts | {"stdout": result.out, "stderr": result.err}


def test_no_code_anywhere(run, tmp_path):
    texts = everything(run, tmp_path, "--no-source", "--max-weak-lines", "0", "--ignore", "x")
    shown = [(name, mark) for name, text in texts.items() for mark in MARKS if mark in text]
    assert shown == []
    mutant = json.loads(texts["mutov.json"])["files"][0]["mutants"][0]
    assert mutant["replacement"] is None and mutant["description"] is None


def test_the_marks_do_show_without_the_option(run, tmp_path):
    texts = everything(run, tmp_path, "--max-weak-lines", "0")
    for name in texts.keys() - {"stderr"}:
        assert any(mark in texts[name] for mark in MARKS), name
