import json

import pytest

from covmut.model import Mutant, Status
from covmut.parsers import stryker
from covmut.render.change import describe


def change(before, after, mutator="Any", whole_lines=False):
    lines = before.split("\n")
    return describe(
        Mutant("1", "a", 1, len(lines), mutator, after, Status.SURVIVED, None, 1, len(lines[-1]) + 1,
               whole_lines),
        lines,
    )


def marked(before, after, whole_lines=False):
    marks = {"same": "{}", "del": "[-{}-]", "ins": "[+{}+]"}
    return "".join(marks[kind].format(code) for kind, code in change(before, after, "Any", whole_lines).parts)


@pytest.mark.parametrize("before, after, expected", [
    ("if ($a === null) {", "if ($a !== null) {", "if ($a [-===-][+!==+] null) {"),
    ("if (!$a || !$b) {", "if ($a || !$b) {", "if ([-!-]$a || !$b) {"),
    ("$a?->b", "$a->b", "$a[-?->-][+->+]b"),
    ("f(0)", "f(-1)", "f([-0-][+-1+])"),
    ("f(trim($a), 1)", "f($a, 1)", "f([-trim(-]$a[-)-], 1)"),
    ("a", "completely(different)", "[-a-][+completely(different)+]"),
])
def test_only_the_changed_part_is_marked(before, after, expected):
    assert marked(before, after) == expected


def test_spacing_is_not_a_change():
    assert marked("f(\n  $a,\n  $b\n)", "f($a, $c)") == "f($a, [-$b-][+$c+])"


def test_replacement_for_one_line_of_a_statement():
    before = "if ($a === 1) {\n  first($a, $b, $c);\n  second($a, $b, $c);\n  third();\n}"
    assert marked(before, "if ($a !== 1) {", True) == "if ($a [-===-][+!==+] 1) { …"


def test_part_that_the_report_does_not_name():
    result = change("[\n  1,\n  2,\n]", "", "ArrayItemRemoval", True)
    assert result.parts == [] and result.unknown_part == "one array item"
    assert change("go(\n  1\n);", "", "MethodCallRemoval").parts == [("del", "go( 1 );")]


def test_a_neighbour_is_not_shown_as_the_change():
    match = "return match ($a) {\n  A_75 => One::X,\n  A_76 => One::Y,\n  A_81 => One::Z,\n};"
    assert change(match, "A_76 => One::Y, default => One::Z,", "MatchArmRemoval", True).unknown_part
    assert change("try {\n  go();\n} catch (E) {\n}", "go();", "CatchBlockRemoval", True).unknown_part


def test_untouched_lines_are_not_marked_as_removed():
    before = "#[Override]\npublic function path(array $a): string"
    assert marked(before, "protected function path(array $a): string", True) == (
        "… [-public-][+protected+] function path(array $a): string"
    )


def test_expression_is_replaced_completely():
    text = ["if (x &&", "  y) {"]
    mutant = Mutant("1", "a", 1, 2, "Any", "x", Status.SURVIVED, None, 5, 4)
    assert describe(mutant, text).parts == [("del", "x && y"), ("ins", "x")]


def test_only_infection_locations_are_whole_lines():
    def first(framework):
        document = {"framework": framework, "files": {"a": {"mutants": [{
            "id": "1", "mutatorName": "Any", "status": "Survived", "replacement": "",
            "location": {"start": {"line": 1, "column": 1}, "end": {"line": 2, "column": 3}},
        }]}}}
        return stryker.parse(json.dumps(document)).files["a"].mutants[0]

    assert describe(first({"name": "Infection"}), ["go(", "  $abc);"]).parts == [("del", "go( $abc);")]
    assert not first({"name": "StrykerJS"}).is_whole_lines and not first("x").is_whole_lines


def test_lines_that_fit_nowhere_are_not_shown():
    before = "go('first part ' .\n  'second part'\n);"
    assert change(before, "'first part ',", "Concat", True) is None
    assert change(before, "other($x, $y);", "Any", True) is None


def test_nothing_to_say():
    assert change("a", None) is None
    assert describe(Mutant("1", "a", 9, 9, "Any", "", Status.SURVIVED, None), ["a"]) is None
