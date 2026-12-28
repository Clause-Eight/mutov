"""The same results in every format have to give the same numbers."""

import json
import random

import pytest

from conftest import lcov, stryker
from mutov.cli import main

PIT = {"KILLED": "Killed", "SURVIVED": "Survived", "TIMED_OUT": "Timeout", "MEMORY_ERROR": "Timeout",
       "NO_COVERAGE": "NoCoverage", "NON_VIABLE": "CompileError", "RUN_ERROR": "RuntimeError"}


def cobertura(files):
    return '<coverage line-rate="1"><packages><package><classes>' + "".join(
        f'<class filename="{path}"><methods/><lines>'
        + "".join(f'<line number="{line}" hits="{hits}"/>' for line, hits in lines.items())
        + "</lines></class>" for path, lines in files.items()
    ) + "</classes></package></packages></coverage>"


def clover(files):
    return "<coverage><project><package>" + "".join(
        f'<file path="{path}">'
        + "".join(f'<line num="{line}" type="stmt" count="{hits}"/>' for line, hits in lines.items())
        + "</file>" for path, lines in files.items()
    ) + "</package></project></coverage>"


def jacoco(files):
    return '<report name="x">' + "".join(
        f'<package name="{path.rpartition("/")[0]}"><sourcefile name="{path.rpartition("/")[2]}">'
        + "".join(f'<line nr="{line}" mi="1" ci="{hits}" mb="0" cb="0"/>' for line, hits in lines.items())
        + "</sourcefile></package>" for path, lines in files.items()
    ) + "</report>"


def pit(files):
    return "<mutations>" + "".join(
        f"<mutation status='{status}'><sourceFile>{path.rpartition('/')[2]}</sourceFile>"
        f"<mutatedClass>{path.removesuffix('.java').replace('/', '.')}</mutatedClass>"
        f"<lineNumber>{line}</lineNumber><mutator>M</mutator><index>{index}</index></mutation>"
        for path, mutants in files.items() for index, (line, status) in enumerate(mutants)
    ) + "</mutations>"


@pytest.mark.parametrize("seed", range(12))
def test_formats_agree(tmp_path, seed):
    choose = random.Random(seed)
    paths = choose.sample(["shop/Cart.java", "shop/tax/Rate.java", "shop/tax/Cart.java"], choose.randint(1, 3))
    lines, mutants = {}, {}
    for path in paths:
        place = tmp_path / "src/main/java" / path
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_text("line\n" * 20)
        lines[path] = {line: choose.choice([0, 1, 3]) for line in range(1, 21) if choose.random() < 0.7}
        mutants[path] = [(choose.randint(1, 20), choose.choice(list(PIT))) for _ in range(choose.randint(1, 25))]
    mutation = {"p.xml": pit(mutants), "s.json": stryker(
        {path: [(line, PIT[status]) for line, status in found] for path, found in mutants.items()}
    )}
    counts = {"covered": 0, "weak": 0, "verified": 0, "detected": 0, "undetected": 0}
    for path in paths:
        for line, status in mutants[path]:
            counts["detected"] += PIT[status] in ("Killed", "Timeout")
            counts["undetected"] += PIT[status] in ("Survived", "NoCoverage")
        for line, hits in lines[path].items():
            found = {PIT[status] for at, status in mutants[path] if at == line}
            is_weak = bool(found & {"Survived", "NoCoverage"})
            counts["covered"] += hits > 0
            counts["weak"] += hits > 0 and is_weak
            counts["verified"] += hits > 0 and not is_weak and bool(found & {"Killed", "Timeout"})
    for write in (lcov, cobertura, clover, jacoco):
        (tmp_path / "c").write_text(write(lines))
        for name, text in mutation.items():
            (tmp_path / name).write_text(text)
            assert main([f"--root={tmp_path}", f"--coverage={tmp_path / 'c'}", f"--mutation={tmp_path / name}",
                         f"--out-dir={tmp_path / 'out'}", "--format=json"]) == 0
            report = json.loads((tmp_path / "out/mutov.json").read_text())
            assert [file["path"] for file in report["files"]] == sorted(f"src/main/java/{path}" for path in paths)
            totals = report["totals"]
            assert {
                "covered": totals["covered_lines"], "weak": totals["line_states"]["weak"],
                "verified": totals["line_states"]["verified"], "detected": totals["detected"],
                "undetected": totals["undetected"],
            } == counts, (write.__name__, name)
            assert totals["coverable_lines"] == sum(map(len, lines.values()))
