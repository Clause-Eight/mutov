import re

from mutov.findings import findings
from mutov.merge import merge
from mutov.model import FileCoverage, FileMutation, Mutant, Status
from mutov.paths import match

SOURCE = "if (a < b) {\n  log(x);\n}\nif (a < b) {\n"


def mutant(line, replacement, start=1, end=99, status=Status.SURVIVED, mutator="Any", text=None):
    return Mutant("1", "a", line, line, mutator, replacement, status, text, start, end)


def found(mutants, hits=None, source=SOURCE, **options):
    coverage = {"a": FileCoverage(hits or {1: 1, 2: 1, 4: 1})}
    mutation = {"a": FileMutation(mutants)}
    result = merge(coverage, mutation, match(coverage, mutation))
    return findings(result, {"a": source} if source else {}, **options)


def test_sentences():
    unknown, bare, swap, removal = found([
        mutant(1, "a <= b", 5, 10), mutant(2, "", 3, 9),
        mutant(4, None, text="negated\n conditional"), mutant(4, None),
    ])
    # How much of the line is shown around the change is up to render/change.py.
    assert re.fullmatch(r"Tests still pass with `.*a <= b.*` instead of `.*a < b.*`", swap.sentence)
    assert removal.sentence == "Tests still pass without `log(x)`"
    assert unknown.sentence == "Tests still pass with the condition negated"
    assert bare.sentence == "Tests still pass with this change: Any"


def test_only_survivors_and_not_on_lines_that_never_ran():
    others = [s for s in Status if s is not Status.SURVIVED]
    mutants = [mutant(1, "x", status=status) for status in others]
    listed = found([*mutants, mutant(3, "x"), mutant(4, "x")], hits={1: 1, 4: 0})
    assert [(finding.line, finding.has_coverage_data) for finding in listed] == [(3, False)]


def test_most_missed_changes_first_then_line():
    order = found([mutant(1, "x"), mutant(4, "x"), mutant(4, "y"), mutant(2, "x")])
    assert [finding.line for finding in order] == [4, 4, 1, 2]


def test_ids_are_unique_and_do_not_depend_on_the_line_number():
    first, second = found([mutant(1, "a <= b", 5, 10), mutant(4, "a <= b", 5, 10)])
    assert first.id != second.id
    moved = found([mutant(2, "a <= b", 5, 10)], source="new\n" + SOURCE)
    assert moved[0].id == first.id
    assert found([mutant(1, "a > b", 5, 10)])[0].id != first.id


def test_without_code():
    only = found([mutant(1, "secret", text="Removes secret")], with_code=False)[0]
    assert "secret" not in only.sentence + only.description
    assert only.id == found([mutant(1, "secret", text="Removes secret")])[0].id


def test_a_file_without_source():
    assert found([mutant(1, "a <= b")], source="")[0].sentence == "Tests still pass with `a <= b`"
