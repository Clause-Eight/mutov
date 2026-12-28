"""Every output of one run has to tell the same story. Random projects are compared with a
calculation of its own, made from how the project was built, not from code of mutov."""

import html
import json
import os
import random
import re
import subprocess
from urllib.parse import unquote

import pytest

from mutov.cli import main

FORMATS = "html,json,md,sarif,gitlab,sonar,tasks,github,text"
STATUSES = ["Killed", "Killed", "Survived", "Survived", "Survived", "Timeout", "NoCoverage",
            "CompileError", "RuntimeError", "Ignored", "Pending"]
NAMES = ["a.js", "src/b.js", "src/c d.js", "src/lib/ü.js", "z/index.js"]
NOISE = "log("


class Project:
    """Each mutant has a mutator name of its own, so that it can be found in every output."""

    def __init__(self, folder, seed, with_base):
        self.folder, self.choose = folder, random.Random(seed)
        choose = self.choose
        self.changed = None
        self.is_ignoring = choose.random() < 0.4
        self.files = {}
        number = 0
        for name in choose.sample(NAMES, choose.randint(1, len(NAMES))):
            length = choose.randint(1, 40)
            text = [f"{choose.choice(['x', NOISE])} {name} {line} < y" for line in range(1, length + 1)]
            hits = {line: choose.choice([0, 1, 7]) for line in range(1, length + 1) if choose.random() < 0.7}
            mutants = []
            for _ in range(choose.randint(0, 45)):
                start = choose.randint(1, length)
                end = min(length, start + choose.choice([0, 0, 0, 1, 3]))
                mutants.append((f"M{number}x", start, end, choose.choice(STATUSES)))
                number += 1
            self.files[name] = text, hits, mutants
        self._write(with_base)

    def _write(self, with_base):
        if with_base:
            self.changed = {}
            for name, (text, _, _) in self.files.items():
                lines = {n for n in range(1, len(text) + 1) if self.choose.random() < 0.4}
                self.changed[name] = lines
                self._save(name, [f"old {n}" if n in lines else line for n, line in enumerate(text, 1)])
            (self.folder / ".gitignore").write_text("*.info\n*.json\nout*\n")
            self._git("init", "-q", "-b", "main")
            self._git("add", "-A")
            self._git("commit", "-qm", "x")
        for name, (text, _, _) in self.files.items():
            self._save(name, text)
        (self.folder / "c.info").write_text("".join(
            f"SF:{name}\n" + "".join(f"DA:{n},{times}\n" for n, times in hits.items()) + "end_of_record\n"
            for name, (_, hits, _) in self.files.items()
        ), encoding="utf-8")
        (self.folder / "m.json").write_text(json.dumps({"schemaVersion": "2", "files": {
            name: {"language": "js", "source": "\n".join(text) + "\n", "mutants": [
                {"id": mutator, "mutatorName": mutator, "status": status, "replacement": ">",
                 "location": {"start": {"line": start, "column": 1}, "end": {"line": end, "column": 2}}}
                for mutator, start, end, status in mutants
            ]} for name, (text, _, mutants) in self.files.items()
        }}))

    def _save(self, name, lines):
        (self.folder / name).parent.mkdir(parents=True, exist_ok=True)
        (self.folder / name).write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _git(self, *arguments):
        subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.com", *arguments],
                       cwd=self.folder, check=True, capture_output=True)

    def expected(self):
        """The totals, and the entries as (path, line, [mutators]) in the documented order. A weak
        line without a survivor has one entry, between the other weak lines and those without
        coverage data. The last value has the mutators that no test reached on such a line."""
        totals = dict.fromkeys(["uncovered", "weak", "verified", "unjudged", "covered", "lines",
                                "detected", "undetected", "survived", "ignored"], 0)
        weak, unreached, unlisted = [], {}, []
        for name, (text, hits, mutants) in self.files.items():
            seen = set(range(1, len(text) + 1)) if self.changed is None else self.changed[name]
            on_line = {}
            for mutator, start, _, status in mutants:
                if start in seen and status in ("Killed", "Timeout", "Survived", "NoCoverage"):
                    is_missed = status in ("Survived", "NoCoverage")
                    totals["undetected" if is_missed else "detected"] += 1
                    totals["survived"] += status == "Survived"
                    if is_missed and self.is_ignoring and text[start - 1].startswith(NOISE):
                        totals["ignored"] += 1
                    else:
                        on_line.setdefault(start, []).append((mutator, status))
            for line in seen & hits.keys():
                totals["lines"] += 1
                totals["covered"] += hits[line] > 0
                statuses = {status for _, status in on_line.get(line, [])}
                totals["uncovered" if not hits[line] else "weak" if statuses & {"Survived", "NoCoverage"}
                       else "verified" if statuses else "unjudged"] += 1
            for line, found in on_line.items():
                survivors = sorted(mutator for mutator, status in found if status == "Survived")
                if survivors and hits.get(line) != 0:
                    (weak if line in hits else unlisted).append((name, line, survivors))
                missed = [mutator for _, mutator in sorted(
                    (end, mutator) for mutator, start, end, status in mutants
                    if start == line and (mutator, "NoCoverage") in found
                )]
                if missed and not survivors and hits.get(line):
                    unreached[name, line] = missed
        for group in (weak, unlisted):
            group.sort(key=lambda one: (-len(one[2]), one[0], one[1]))
        single = [(*place, unreached[place][:1]) for place in sorted(unreached)]
        return totals, weak + single + unlisted, unreached


def run(project, out, *extra):
    arguments = ["--root", project.folder, "--coverage", project.folder / "c.info",
                 "--mutation", project.folder / "m.json", "--out-dir", out, "--format", FORMATS, *extra]
    if project.is_ignoring:
        arguments += ["--ignore", re.escape(NOISE)]
    if project.changed is not None:
        arguments += ["--diff-base", "main"]
    return main([str(one) for one in arguments])


def percent(part, whole):
    """The documented reading: two digits, and never 100 or 0 unless it is exactly that."""
    if not whole:
        return "n/a"
    shown = f"{100 * part / whole:.2f}"
    if part < whole and shown == "100.00":
        shown = "99.99"
    return ("0.01" if part and shown == "0.00" else shown) + "%"


def grouped(rows):
    """(path, line, mutator) rows as (path, line, [mutators])."""
    lines = {}
    for path, line, mutator in rows:
        lines.setdefault((path, line), []).append(mutator)
    return [(path, line, sorted(found)) for (path, line), found in lines.items()]


@pytest.mark.parametrize("seed", range(12))
def test_every_output_tells_the_same(tmp_path, capfd, monkeypatch, seed):
    for name in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM"):
        monkeypatch.setenv(name, os.devnull)
    project = Project(tmp_path, seed, with_base=seed % 4 == 0)
    monkeypatch.chdir(tmp_path)  # the paths on the screen start at the working folder
    out = tmp_path / "out"
    totals, found, unreached = project.expected()
    without_data = sum(line not in project.files[path][1] for path, line, _ in found)
    assert len(found) == totals["weak"] + without_data
    assert run(project, out) == 0
    printed = capfd.readouterr()
    text = {file.name: file.read_text(encoding="utf-8") for file in out.iterdir()}
    places = [(path, line) for path, line, _ in found]
    all_places = [(path, line) for path, line, mutators in found for _ in mutators]
    scores = [percent(totals["covered"], totals["lines"]),
              percent(totals["detected"], totals["detected"] + totals["undetected"]),
              percent(totals["detected"], totals["detected"] + totals["survived"])]
    states = {name: totals[name] for name in ("uncovered", "weak", "verified", "unjudged")}

    data = json.loads(text["mutov.json"])
    assert data["totals"]["line_states"] == states
    for name, wanted in (("covered_lines", "covered"), ("coverable_lines", "lines"),
                         ("detected", "detected"), ("undetected", "undetected"),
                         ("survived", "survived"), ("ignored_mutants", "ignored")):
        assert data["totals"][name] == totals[wanted], name
    listed = {}
    for file in data["files"]:
        for line in file["lines"]:
            listed[line["state"]] = listed.get(line["state"], 0) + 1
    assert listed == {name: number for name, number in states.items() if number}

    sentence = "Lines: {verified} verified, {weak} weak, {unjudged} unjudged, {uncovered} uncovered"
    assert sentence.format(**totals) in printed.err
    assert re.findall(r"(?:coverage|score): +(\S+)", printed.err) == scores
    assert sentence.format(**totals | {"weak": f"**{totals['weak']} weak**"}).replace(" weak,", ",") in text["mutov.md"]
    assert f"| {' | '.join(scores)} |" in text["mutov.md"]

    sarif = json.loads(text["mutov.sarif"])["runs"][0]["results"]
    rows = []
    for one in sarif:
        place = one["locations"][0]["physicalLocation"]
        path = unquote(place["artifactLocation"]["uri"])
        rows.append((path, place["region"]["startLine"],
                     one["properties"]["mutator"]))
    assert grouped(rows) == found and [row[:2] for row in rows] == all_places
    unreached_text = "Tests still pass, because none of them reaches {} on this line"
    told = {row[:2]: one["message"]["text"] for row, one in zip(rows, sarif, strict=True) if row[:2] in unreached}
    assert told == {
        place: unreached_text.format("1 change" if len(missed) == 1 else f"{len(missed)} changes")
        for place, missed in unreached.items()
    }
    gitlab = json.loads(text["mutov-codequality.json"])
    assert [(one["location"]["path"], one["location"]["lines"]["begin"]) for one in gitlab] == all_places
    ids = [one["fingerprint"] for one in gitlab]
    assert ids == [one["partialFingerprints"]["primaryLocationLineHash"] for one in sarif]
    assert len(set(ids)) == len(ids)
    sonar = [one["primaryLocation"] for one in json.loads(text["mutov-sonar.json"])["issues"]]
    assert [(one["filePath"], one["textRange"]["startLine"]) for one in sonar] == all_places

    on_screen = printed.out.split("\n")
    rows = [re.fullmatch(r"(.+?):(\d+): .* \[(M\d+x)\]", row) for row in on_screen if not row.startswith(("::", "mutov:"))]
    assert grouped((row[1], int(row[2]), row[3]) for row in rows if row) == found
    marks = re.findall(r"^::warning file=(.+?),line=(\d+),", printed.out, re.M)
    assert [(path, int(line)) for path, line in marks] == places[:10]
    assert (f"{len(places) - 10} more lines have no annotation" in printed.out) == (len(places) > 10)

    bullets = re.findall(r"^- \*\*(.+?):(\d+)\*\* ", text["mutov.md"], re.M)
    assert [(html.unescape(path), int(line)) for path, line in bullets] == places[:10]
    assert (f"- and {len(places) - 10} more lines" in text["mutov.md"]) == (len(places) > 10)
    tasks = re.findall(r"file: (.+)\nline: (\d+)\n((?:not noticed: .*\n)+)(?:and (\d+) more)?", text["mutov-tasks.md"])
    assert [(path, int(line)) for path, line, _, _ in tasks] == places[:50]
    assert [rows.count("\n") + int(more or 0) for _, _, rows, more in tasks] == [
        len(mutators) for _, _, mutators in found[:50]
    ]

    page = text["mutov.html"]
    total = re.search(r'data-v="Total">.*?</thead>', page)[0]
    assert re.findall(r">(\d+\.\d+%|n/a)<", total) == scores
    assert re.findall(r">(\d+)</td>", total) == [str(totals["weak"]), str(totals["unjudged"])]
    view = page[page.index('id="missed"'):].split("</section>")[0]
    rows = re.findall(r'<tr><td data-v="(.+?)"><a href="#f\d+-(\d+)">(.*?)</tr>', view, re.S)
    assert [(html.unescape(path), int(line), sorted(re.findall(r">(M\d+x)<", row)))
            for path, line, row in rows] == found
    if project.is_ignoring:
        assert f"left out by --ignore: {totals['ignored']}" in printed.err
        assert not totals["ignored"] or f"{totals['ignored']} missed change" in page

    assert run(project, tmp_path / "out2") == 0
    again = capfd.readouterr()
    assert {file.name: file.read_text(encoding="utf-8") for file in (tmp_path / "out2").iterdir()} == text
    # Only the last line, with the place of the report, is different.
    assert again.out.replace("out2", "out") == printed.out
    assert again.err.replace("out2", "out") == printed.err
    # The gate counts weak lines, and lines with survivors that the coverage report says nothing about.
    missed = totals["weak"] + without_data
    if totals["detected"] + totals["undetected"] and totals["lines"]:
        for most, code in ((missed, 0), (missed - 1, 1)):
            if most >= 0:
                assert run(project, tmp_path / "out2", "--max-weak-lines", most) == code
                capfd.readouterr()
