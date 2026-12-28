from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"


def golden(run):
    return run((FIXTURES / "golden.lcov").read_text(), (FIXTURES / "golden.json").read_text())


def test_golden_totals(run):
    result = golden(run)
    assert result.code == 0
    totals = result.report["totals"]
    assert (totals["covered_lines"], totals["coverable_lines"]) == (9, 10)
    assert totals["line_coverage"] == 0.9
    assert (totals["detected"], totals["undetected"], totals["survived"]) == (3, 2, 1)
    assert totals["mutation_score"] == 0.6
    assert totals["covered_mutation_score"] == 0.75
    assert totals["line_states"] == {"uncovered": 1, "weak": 1, "verified": 2, "unjudged": 6}
    assert totals["unmapped_mutants"] == 0


def test_golden_lines(run):
    price, util = golden(run).report["files"]
    assert {line["line"]: line["state"] for line in price["lines"]} == {
        1: "unjudged", 2: "weak", 3: "verified", 4: "verified", 5: "unjudged", 6: "uncovered",
    }
    assert util["path"] == "src/util.js"
    assert util["status"] == "not mutated"
    assert util["metrics"]["mutation_score"] is None
    assert {line["state"] for line in util["lines"]} == {"unjudged"}


def test_output_is_deterministic(run):
    assert golden(run).text == golden(run).text
