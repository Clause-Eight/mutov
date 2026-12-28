"""Reports from the real tools, compared with the totals that each tool gives itself. See
fixtures/real/README.md for the versions."""

import json
from collections import Counter
from pathlib import Path

import pytest

from mutov.cli import main
from mutov.formats import COVERAGE, MUTATION, choose
from mutov.parsers import stryker

REAL = Path(__file__).parent / "fixtures" / "real"


def coverage(name):
    data = (REAL / name).read_bytes()
    form, parse = choose("coverage", data, None, COVERAGE)
    report = parse(data)
    hits = [n for file in report.files.values() for n in file.lines.values()]
    taken = [n for file in report.files.values() for n in file.branches.values()]
    return form, report, (sum(map(bool, hits)), len(hits)), (sum(map(bool, taken)), len(taken))


def report(tmp_path, capsys, root, coverage, mutation, *extra):
    code = main([
        "--root", str(REAL / root), "--coverage", str(REAL / root / coverage),
        "--mutation", str(REAL / root / mutation), "--out-dir", str(tmp_path), *extra,
    ])
    assert code == 0
    return json.loads((tmp_path / "mutov.json").read_text()), capsys.readouterr()


@pytest.mark.parametrize("name, form, lines, branches", [
    ("php/clover.xml", "clover", (20, 24), (0, 0)),
    ("php/openclover.xml", "clover", (20, 24), (0, 0)),
    ("php/cobertura.xml", "cobertura", (20, 24), (0, 0)),
    ("python/coverage.lcov", "lcov", (28, 29), (4, 4)),
    ("python/cobertura.xml", "cobertura", (28, 29), (4, 4)),
    ("dotnet/coverage.cobertura.xml", "cobertura", (9, 12), (5, 6)),
    ("js/lcov.info", "lcov", (62, 62), (48, 48)),
    ("js/cobertura-coverage.xml", "cobertura", (62, 62), (48, 48)),
    ("js/clover.xml", "clover", (62, 62), (48, 48)),
    ("java/openclover.xml", "clover", (4, 6), (3, 4)),
])
def test_totals_of_the_coverage_tools(name, form, lines, branches):
    found, parsed, found_lines, found_branches = coverage(name)
    assert (found, found_lines, found_branches) == (form, lines, branches)
    assert parsed.warnings == []


def test_jacoco_totals_match_its_counters():
    import xml.etree.ElementTree as ElementTree

    _, parsed, _, _ = coverage("java/jacoco.xml")
    for package in ElementTree.parse(REAL / "java/jacoco.xml").iter("package"):
        for source in package.iter("sourcefile"):
            counters = {c.get("type"): c for c in source.findall("counter")}
            file = parsed.files[f"{package.get('name')}/{source.get('name')}"]
            for kind, values in (("LINE", file.lines), ("BRANCH", file.branches)):
                if kind in counters:
                    covered, missed = (int(counters[kind].get(k)) for k in ("covered", "missed"))
                    assert sum(map(bool, values.values())) == covered
                    assert len(values) == covered + missed


def test_lines_that_phpunit_leaves_out_are_reported():
    _, clover, lines, _ = coverage("php/more-clover.xml")
    assert lines == (20, 33) and "counts 3 more lines" in clover.warnings[0]
    _, cobertura, lines, _ = coverage("php/more-cobertura.xml")
    assert lines == (20, 30) and "counts 36 lines but lists only 30" in cobertura.warnings[0]


def test_equivalent_coverage_reports_give_the_same_json(tmp_path, capsys):
    for root, reports, mutation in (
        ("php", ("clover.xml", "openclover.xml", "cobertura.xml"), "infection.html"),
        ("python", ("coverage.lcov", "cobertura.xml"), "mutants-3.10.0"),
        ("js", ("lcov.info", "cobertura-coverage.xml", "clover.xml"), "mutation.html"),
    ):
        texts = {
            json.dumps(report(tmp_path, capsys, root, name, mutation)[0]) for name in reports
        }
        assert len(texts) == 1


def test_infection(tmp_path, capsys):
    """Infection printed: 21 mutations, 18 killed, 3 not detected, covered code MSI 85%."""
    found, printed = report(tmp_path, capsys, "php", "cobertura.xml", "infection.html")
    totals = found["totals"]
    assert (totals["detected"], totals["undetected"], totals["survived"]) == (18, 3, 3)
    assert [file["path"] for file in found["files"]] == ["src/Cart.php", "src/Money.php"]
    assert found["matching"]["matched"] == 2 and printed.err == ""


def test_stryker_net_html_and_json_are_the_same(tmp_path, capsys):
    """Stryker.NET printed: score 71.43%, 2 NoCoverage, 3 Ignored, 17 mutants created."""
    texts = [
        report(tmp_path, capsys, "dotnet", "coverage.cobertura.xml", name)[0]
        for name in ("mutation-report.html", "mutation-report.json")
    ]
    assert texts[0] == texts[1]
    assert round(texts[0]["totals"]["mutation_score"], 4) == 0.7143
    assert [file["path"] for file in texts[0]["files"]] == ["Shop/Cart.cs"]


def test_stryker_js_html_and_json_are_the_same(tmp_path, capsys):
    """StrykerJS printed: 85.46 total, 86.22 covered, 194 killed, 31 survived, 2 no coverage."""
    texts = [
        report(tmp_path, capsys, "js", "lcov.info", name)[0]
        for name in ("mutation.html", "mutation.json")
    ]
    assert texts[0] == texts[1]
    totals = texts[0]["totals"]
    assert (totals["detected"], totals["survived"], totals["undetected"]) == (194, 31, 33)
    assert round(totals["mutation_score"], 4) == 0.8546
    assert round(totals["covered_mutation_score"], 4) == 0.8622


def test_pit_and_jacoco(tmp_path, capsys):
    """The two reports name files without the source folder, and match each other."""
    found, _ = report(tmp_path, capsys, "java", "jacoco.xml", "mutations.xml")
    totals = found["totals"]
    # PIT has "detected" on each mutation; a memory error is detected too.
    text = (REAL / "java/mutations.xml").read_text()
    assert totals["detected"] == text.count("detected='true'") == 53
    assert totals["undetected"] == text.count("detected='false'") == 8
    assert found["matching"]["matched"] == 3
    assert found["files"][0]["path"].startswith("org/apache/commons/cli/")


@pytest.mark.parametrize("version, killed, survived", [("3.10.0", 13, 16), ("3.5.0", 12, 16)])
def test_mutmut(tmp_path, capsys, version, killed, survived):
    """The numbers come from mutmut export-cicd-stats, which also says 2 without tests."""
    found, printed = report(
        tmp_path, capsys, "python", "coverage.lcov", f"mutants-{version}", "--format", "json,text"
    )
    totals = found["totals"]
    assert (totals["detected"], totals["survived"], totals["undetected"]) == (
        killed, survived, survived + 2
    )
    assert printed.err.count("warning") == 0
    source = (REAL / "python/src/shop/cart.py").read_text().split("\n")
    assert source[37] == "    if is_member and total >= 100:"
    assert "src/shop/cart.py:38: Tests still pass" in printed.out
    assert "src/shop/cart.py:27: Tests still pass" in printed.out and "log.info(" in source[26]


def test_mutmut_places_every_mutant_where_its_code_is():
    """The two versions find the lines in different ways, so they must agree."""
    from mutov.parsers import mutmut

    def lines(version, source):
        folder = REAL / f"python/mutants-{version}"
        parsed = mutmut.parse(folder, lambda name: (folder / name).read_text(), lambda _: source)
        return {m.id: (m.start_line, m.replacement) for m in parsed.files["src/shop/cart.py"].mutants}

    source = (REAL / "python/src/shop/cart.py").read_text()
    new, old, alone = lines("3.10.0", source), lines("3.5.0", source), lines("3.10.0", None)
    assert all(line and text is not None for line, text in [*new.values(), *old.values()])
    assert {key: new[key][0] for key in old if "discount" not in key} == {
        key: old[key][0] for key in old if "discount" not in key
    }
    # Without the source file the lines are still known, and only some replacements are not.
    assert {key: line for key, (line, _) in alone.items()} == {
        key: line for key, (line, _) in new.items()
    }
    assert all(line == 0 for line, _ in lines("3.5.0", None).values())
    assert all(line == 0 for line, _ in lines("3.5.0", "changed = 1\n").values())


def test_mutation_formats_are_detected():
    for name, form in (
        ("php/infection.html", "stryker"), ("dotnet/mutation-report.json", "stryker"),
        ("java/mutations.xml", "pit"),
    ):
        assert choose("mutation", (REAL / name).read_bytes(), None, MUTATION)[0] == form


def test_older_names_of_statuses():
    """Counted in the file: 11 Survived, 2 Killed, 2 BuildError, and one each of Timeout, Pending
    and Skipped."""
    parsed = MUTATION["stryker"]((REAL / "dotnet/old-statuses.json").read_bytes())
    found = Counter(m.status.value for file in parsed.files.values() for m in file.mutants)
    assert found == {
        "Survived": 11, "Killed": 2, "CompileError": 2, "Timeout": 1, "Pending": 1, "Ignored": 1,
    }
    assert parsed.warnings == []


@pytest.mark.parametrize("name, tool, expected", [
    ("js/mutation.json", None, True), ("dotnet/mutation-report.json", None, True),
    ("js/mutation.json", "Infection", False), ("js/mutation.json", "cargo-mutants", False),
])
def test_unit_of_the_columns(name, tool, expected):
    document = json.loads((REAL / name).read_text(encoding="utf-8-sig"))
    if tool:
        document["framework"] = {"name": tool}
    mutants = [m for f in stryker.parse(json.dumps(document)).files.values() for m in f.mutants]
    assert mutants and all(mutant.has_utf16_columns is expected for mutant in mutants)
