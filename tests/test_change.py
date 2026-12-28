import json
import sys
import time

import pytest

from mutov.model import Mutant, Status
from mutov.parsers import stryker
from mutov.render.change import Change, describe, in_words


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


def test_a_lone_operator_is_shown_with_its_line():
    text = ["  if (a && b && c) {"]
    second = Mutant("1", "a", 1, 1, "Any", "||", Status.SURVIVED, None, 14, 16)
    shown = [("same", "if (a && b "), ("del", "&&"), ("ins", "||"), ("same", " c) {")]
    assert [part for part in describe(second, text).parts if part[1]] == shown


@pytest.mark.parametrize("before, after, expected", [
    ("{ go(); }", "{}", "go();"),  # StrykerJS, BlockStatement
    ("{\n  go();\n}", "{ }", "go();"),
    ("throw new E();", ";", "throw new E();"),  # Stryker.NET, Statement mutation
])
def test_emptied_code_reads_as_removed(before, after, expected):
    result = change(before, after)
    assert result.is_removal and result.parts == [("del", expected)]


@pytest.mark.parametrize("before, after, expected", [
    # mutmut
    ('raise E("Invalid data")', 'raise E("XXInvalid dataXX")', 'raise E("[+XX+]Invalid data[+XX+]")'),
    ('d.setdefault("s", (",", ":"))', 'd.setdefault("s", )', 'd.setdefault("s", [-(",", ":")-])'),
    ("if (price < 0)", "if (!(price < 0))", "if [+(!+](price < 0)[+)+]"),  # Stryker.NET
    # A longer number is another number, not an addition to it.
    ("wait(1, a)", "wait(10, a)", "wait([-1-][+10+], a)"),
])
def test_marks_are_as_small_as_they_can_be(before, after, expected):
    assert marked(before, after) == expected


@pytest.mark.parametrize("told, words", [
    ("negated conditional", "with the condition negated"),
    ("changed conditional boundary", "with the condition's boundary moved, as in < to <="),
    ("removed conditional - replaced equality check with false",
     "with the equality check always false"),
    ("removed call to java/io/PrintStream::println", "without the call to PrintStream::println"),
    ("removed call to java/lang/Object::<init>", "without creating Object"),
    ("Changed increment from 1 to -1", "with an increment by -1 instead of 1"),
    ("replaced int return with 0 for org/a/B::size", "with 0 as the return value"),
    ('replaced return value with "" for org/a/B::name', 'with "" as the return value'),
    ("replaced Boolean return with True for org/a/B::is", "with True as the return value"),
    ("Replaced integer addition with subtraction", "with subtraction instead of integer addition"),
    ("Replaced BigDecimal#add with BigDecimal#subtract.",
     "with BigDecimal#subtract instead of BigDecimal#add"),
    # Texts that it does not know stay as they are: PIT's switch mutator, and Infection.
    ("RemoveSwitch 3 mutation", "with this change: RemoveSwitch 3 mutation"),
    ("Replaces a less-than operator (`<`). For example:\n```php\n-a\n```",
     "with this change: Replaces a less-than operator (`<`)"),
    ("", "with this change"),
])
def test_the_tools_own_words(told, words):
    assert in_words(told) == words


def busy(function, *arguments):
    """How many lines of Python run: a measure of work that does not depend on the machine."""
    count = 0

    def step(frame, event, argument):
        nonlocal count
        count += 1
        return step

    old = sys.gettrace()
    sys.settrace(step)
    try:
        function(*arguments)
    finally:
        sys.settrace(old)
    return count


@pytest.mark.parametrize("before, after", [
    ("\n".join(["a"] * 220), " ".join(["a"] * 219 + ["b"])),
    ("\n".join(["a", "b"] * 110), " ".join(["a", "c", "b"] * 70)),
    ("\n".join("ab"[n % 3 == 0] for n in range(400)), " ".join("ab"[n % 2] for n in range(300))),
])
@pytest.mark.parametrize("whole_lines", [True, False])
def test_repetitive_code_does_not_keep_it_busy(before, after, whole_lines):
    assert busy(change, before, after, "Any", whole_lines) < 1_000_000


def test_a_long_description_does_not_keep_it_busy():
    start = time.process_time()
    words = in_words("removed call to " + "a/" * 40_000 + "!")
    assert time.process_time() - start < 1
    assert words.startswith("without the call to a/") and len(words) < 600 and words.endswith("…")


def test_the_same_mutant_is_described_once():
    text = ["  go(first, second, third);"]
    mutant = Mutant("1", "a", 1, 1, "Any", "go(first, third)", Status.SURVIVED, None, 3, 27)
    assert describe(mutant, text) is describe(mutant, list(text))


@pytest.mark.parametrize("count", [100, 500, 5000])
def test_the_difference_at_the_end_of_long_code_is_shown(count):
    start = ", ".join(f"q{n}" for n in range(count))
    parts = change(f"f({start}, old)", f"f({start}, new)").parts
    assert [part for part in parts if part[0] != "same"] == [("del", "old"), ("ins", "new")]


def test_long_code_without_much_in_common_still_shows_two_different_things():
    same = "x" * 300
    parts = change(f"{same}1 " + "a b " * 400, f"{same}2 " + "c d " * 400).parts
    removed, added = (code for kind, code in parts if kind != "same")
    assert removed != added


def in_utf16(line, code):
    """The columns of code as JavaScript counts them."""
    start = len(line[: line.index(code)].encode("utf-16-le")) // 2 + 1
    return start, start + len(code.encode("utf-16-le")) // 2


def test_columns_that_count_utf16_units():
    line = 'f("\U0001f600\U0001f600", a < b);'
    start, end = in_utf16(line, "a < b")
    for utf16, columns in ((True, (start, end)), (False, (start - 2, end - 2))):
        mutant = Mutant("1", "a", 1, 1, "Any", "a <= b", Status.SURVIVED, None, *columns,
                        has_utf16_columns=utf16)
        parts = describe(mutant, [line]).parts
        assert "".join(code for kind, code in parts if kind != "ins") == "a < b"
        assert "".join(code for kind, code in parts if kind != "del") == "a <= b"


@pytest.mark.parametrize("columns, utf16", [
    ((5, 9), True),  # starts inside the first emoji
    ((1, 5), True),  # ends inside it
    ((1, 99), True), ((99, 100), True), ((1, 99), False), ((9, 5), True),
])
def test_impossible_columns_quote_nothing(columns, utf16):
    mutant = Mutant("1", "a", 1, 1, "Any", "b", Status.SURVIVED, None, *columns,
                    has_utf16_columns=utf16)
    assert describe(mutant, ['f("\U0001f600", a);']) is None


def in_file(path, before, after, whole_lines=False):
    lines = before.split("\n")
    return describe(Mutant("1", path, 1, len(lines), "Any", after, Status.SURVIVED, None, 1,
                           len(lines[-1]) + 1, whole_lines), lines)


def side(change, kind):
    return "".join(code for mark, code in change.parts if mark in ("same", kind))


@pytest.mark.parametrize("path, comment", [
    ("a.ts", "// Stryker disable next-line Any: a long reason\n// and more\n"),
    ("a.ts", "/* one\n two */ "), ("a.php", "# why\n"), ("a.py", "# why\n"),
])
def test_a_comment_at_the_start_is_not_the_change(path, comment):
    for before, after in (("a && b", comment + "a || b"), (comment + "a && b", "a || b"),
                          (comment + "a && b", comment + "a || b")):
        found = in_file(path, before, after)
        assert (side(found, "del"), side(found, "ins")) == ("a && b", "a || b")


@pytest.mark.parametrize("path, before, after", [
    ("a.js", '"// a" + b', '"// a" - b'), ("a.js", "'# a' + b", "'# a' - b"),
    ("a.js", "'http://a' + b", "'http://a' - b"),
    ("a.js", "#x + b", "#x - b"),  # a private field
    ("a.php", "#[A(1)] f()", "#[A(2)] f()"),  # an attribute
    ("a.py", "/ b", "// b"),  # a division
    ("a.js", "// a\nb", "// c\nb"),  # perhaps inside a string of several lines
])
def test_what_only_looks_like_a_comment_stays(path, before, after):
    found = in_file(path, before, after)
    flat = " ".join
    assert side(found, "del") == flat(before.split())
    assert side(found, "ins") == flat(after.split())


def test_a_call_removed_from_in_front_of_a_comment():
    for path, comment in (("a.php", "// @ignore x"), ("a.py", "# noqa"), ("a.js", "/* c */")):
        found = in_file(path, f"guard($a); {comment}", comment, whole_lines=True)
        assert found == Change(True, [("del", "guard($a);")])


@pytest.mark.parametrize("before, after", [
    ("!f(y) || y < MIN || y > MAX", "(!f(y) || y < MIN) && y > MAX"),
    ("if (! $a->b($c)) {", "if ($a->b($c)) {"),
    ("if ($a->b($c)) {", "if (! $a->b($c)) {"),
    ("new E('a ' . $b, 1);", "new E($b, 1);"),
    ("is_array($e) ? ($e['m'] ?? null) : null", "is_array($e) ? (null ?? $e['m']) : null"),
    ("f(a, b, c)", "f(a, c)"), ("f(a, b)", "f(a)"), ("return a + b", "return a"),
    ("sign($h . '.' . $c, $k);", "sign('.' . $h . $c, $k);"),
    ("return a", "return a + b"), ("x = a", "x = -a"), ("not a and b", "a and b"),
])
def test_the_spaces_beside_the_change_are_those_of_the_code(before, after):
    found = change(before, after)
    assert (side(found, "del"), side(found, "ins")) == (before, after)
