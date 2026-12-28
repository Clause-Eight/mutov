"""Random projects, compared with a simple calculation that knows which file each path means.

A run may refuse, or warn that a path is unclear. Without that, every number has to be right."""

import json
import os
import random
import subprocess

import pytest

from conftest import lcov, stryker
from mutov.cli import main
from mutov.diff import changed_lines

FOLDERS = ["", "src/", "lib/", "a/", "b/", "a/src/", "b/src/", "packages/a/src/", "packages/b/src/"]
NAMES = ["index.js", "util.js", "x.js"]
WORDS = ("could be", "could mean", "only assumes", "exist below --root", "None of the files")


def run(folder, reports, *extra):
    arguments = [part for option, path in reports for part in (option, str(path))]
    code = main(["--root", str(folder), "--out-dir", str(folder / "out"), "--format", "json",
                 *arguments, *extra])
    return code, folder / "out/mutov.json"


# The last ones found faults.
@pytest.mark.parametrize("seed", [*range(60), 1167, 1379, 2582, 1896, 2958])
def test_paths(tmp_path, capsys, seed):
    choose = random.Random(seed)
    files = choose.sample([f + n for f in FOLDERS for n in NAMES], choose.randint(1, 12))
    for name in files:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(name)
    # Files that the tools report but that are gone, such as generated ones.
    listed = files + choose.sample([f + "made.js" for f in FOLDERS], choose.randint(0, 2))

    truth = {}  # The file behind each entry of a report. Its hits are a power of 2 of its own.
    reports = []
    for number in range(choose.randint(2, 5)):
        # A tool runs in one folder, and lists some files below it, in one style.
        home = choose.choice(["", "", "a/", "b/", "packages/a/", "packages/b/", "src/"])
        inside = [name for name in listed if name.startswith(home)]
        chosen = choose.sample(inside, choose.randint(0, len(inside)))
        style = choose.choice(["", "", "/app/", f"{tmp_path}/{home}"])
        entries = {}
        for name in chosen:
            entries[style + name.removeprefix(home)] = len(truth)
            truth[len(truth)] = name
        place = tmp_path / choose.choice([home, home, "reports/"]) / f"report-{number}"
        place.parent.mkdir(parents=True, exist_ok=True)
        if number % 2:
            document = json.loads(stryker({path: [(1, "Killed")] for path in entries}))
            for path, entry in entries.items():
                document["files"][path]["mutants"][0]["mutatorName"] = str(entry)
            place.write_text(json.dumps(document))
            reports.append(("--mutation", place))
        else:
            place.write_text(lcov({path: {1: 1 << entry} for path, entry in entries.items()}))
            reports.append(("--coverage", place))

    if len(truth) > 49:
        return  # mutov cuts off hits above 10**15.
    code, output = run(tmp_path, reports)
    errors = capsys.readouterr().err
    assert "bug in mutov" not in errors
    if code == 2 or any(word in errors for word in WORDS):
        return
    seen = []
    for file in json.loads(output.read_text())["files"]:
        hits = sum(line["hits"] for line in file["lines"])
        entries = [entry for entry in truth if hits >> entry & 1]
        entries += [int(mutant["mutator"]) for mutant in file["mutants"]]
        seen += entries
        meant = {truth[entry] for entry in entries}
        assert len(meant) <= 1, "two files became one"
        if file["path"] in files:
            assert meant <= {file["path"]}, "a result has the name of another file"
    assert sorted(seen) == sorted(truth), "a result is missing"


def test_changed_lines(tmp_path, monkeypatch):
    """Every line has a text of its own, so a line is new if the old file does not have it."""
    choose = random.Random(1)
    for name in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM"):
        monkeypatch.setenv(name, os.devnull)

    def git(*arguments):
        command = ["git", "-c", "user.name=a", "-c", "user.email=a@example.com", *arguments]
        subprocess.run(command, cwd=tmp_path, check=True, capture_output=True)

    wanted = {}
    new = {}
    texts = (f"{kind}{number}" for number in range(10**6) for kind in ("x", "++ b/", "@@ -1 +1 @@ ", "-- ", "\0"))
    for number in range(150):
        name = choose.choice(["", "a b/", "ü/", 'q"/', "a\\b/"]) + f"{number}.js"
        end = choose.choice(["\n", "\r\n"])
        old = [next(texts) for _ in range(choose.randint(1, 30))]
        lines = [line for line in old if choose.random() < 0.8]
        for _ in range(choose.randint(0, 6)):
            lines.insert(choose.randint(0, len(lines)), next(texts))
        last = choose.choice(["", end])
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_bytes((end.join(old) + last).encode())
        new[name] = (end.join(lines) + last).encode()
        wanted[name] = {at for at, line in enumerate(lines, 1) if line not in old}
        if not last and lines and lines[-1] != old[-1] or not last and not lines:
            del new[name], wanted[name]  # Only the end of the line changed: git shows it, rightly.
    (tmp_path / ".gitattributes").write_text("1*.js -diff\n2*.js binary\n")
    git("init", "-q", "-b", "main")
    git("add", "-A")
    git("commit", "-qm", "x")
    for name, text in new.items():
        (tmp_path / name).write_bytes(text)
    found = changed_lines(tmp_path, "main")
    assert {name: lines for name, lines in found.items() if lines} == {
        name: lines for name, lines in wanted.items() if lines
    }


@pytest.mark.parametrize("seed", range(15))
def test_joined_mutants(tmp_path, seed):
    choose = random.Random(seed)
    best = {}
    reports = []
    for number in range(3):
        runs = {index: choose.choice(["KILLED", "SURVIVED"]) for index in choose.sample(range(8), 5)}
        for index, status in runs.items():
            best[index] = "KILLED" if "KILLED" in (status, best.get(index)) else "SURVIVED"
        (tmp_path / f"{number}.xml").write_text("<mutations>" + "".join(
            f"<mutation status='{status}'><sourceFile>F.java</sourceFile><mutatedClass>F</mutatedClass>"
            f"<lineNumber>1</lineNumber><mutator>M</mutator><index>{index}</index></mutation>"
            for index, status in runs.items()
        ) + "</mutations>")
        reports.append(("--mutation", tmp_path / f"{number}.xml"))
    (tmp_path / "c").write_text(lcov({"F.java": {1: 1}}))
    _, output = run(tmp_path, [("--coverage", tmp_path / "c"), *reports])
    totals = json.loads(output.read_text())["totals"]
    killed = sum(1 for status in best.values() if status == "KILLED")
    assert (totals["detected"], totals["undetected"]) == (killed, len(best) - killed)
